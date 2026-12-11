"""Construye una base cartográfica local reproducible, sin tocar datos inmobiliarios."""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pyogrio
from shapely.ops import unary_union
from shapely.validation import make_valid


ROOT = Path(__file__).resolve().parents[2]
ORIGINALS = ROOT / "data" / "geospatial" / "originals"
EXTRACTED = ROOT / "data" / "geospatial" / "processed" / "source_extract"
DEFAULT_OUTPUT = ROOT / "data" / "geospatial" / "processed" / "valle_los_chillos_base_reproducible.gpkg"
CRS_METRIC = "EPSG:32717"
QUITO_PARISHES = {"Conocoto", "Alangasí", "Amaguaña", "Guangopolo", "La Merced", "Píntag"}
RUMI_PARISHES = {"SANGOLQUI", "SAN RAFAEL", "SAN PEDRO", "COTOGCHOA", "RUMIPAMBA", "FAJARDO"}


def prepare(frame, source, *, crs=CRS_METRIC):
    frame = frame[frame.geometry.notna() & ~frame.geometry.is_empty].copy()
    invalid = ~frame.geometry.is_valid
    if invalid.any():
        frame.loc[invalid, "geometry"] = frame.loc[invalid, "geometry"].map(make_valid)
    frame = frame.to_crs(crs)
    frame["fuente"] = source
    frame["fecha_fuente"] = date.today().isoformat()
    frame["crs_procesado"] = crs
    return frame


def write(frame, path, layer):
    frame.to_file(path, layer=layer, driver="GPKG", index=False)


def administrative_layers():
    quito = gpd.read_file(EXTRACTED / "Parroquias" / "parroquias.shp", encoding="latin1")
    quito = prepare(quito[quito["PARROQUIA"].isin(QUITO_PARISHES)], "Municipio de Quito - Parroquias")
    quito = quito[["PARROQUIA", "Admi_Zonal", "fuente", "fecha_fuente", "crs_procesado", "geometry"]]
    quito = quito.rename(columns={"PARROQUIA": "nombre", "Admi_Zonal": "identificador_original"})
    quito["jurisdiccion"] = "Quito"
    quito["parroquia"] = quito["nombre"]

    rumi = gpd.read_file(ORIGINALS / "parroquias_ruminahui.geojson")
    rumi = prepare(rumi[rumi["nombre"].str.upper().isin(RUMI_PARISHES)], "Rumiñahui - parroquias_ruminahui.geojson")
    rumi["nombre"] = rumi["nombre"].str.title().replace({"San Pedro": "San Pedro de Taboada"})
    rumi = rumi[["nombre", "id", "ur_ru", "area", "fuente", "fecha_fuente", "crs_procesado", "geometry"]]
    rumi = rumi.rename(columns={"id": "identificador_original"})
    rumi["jurisdiccion"] = "Rumiñahui"
    rumi["parroquia"] = rumi["nombre"]
    return pd.concat([quito, rumi], ignore_index=True, sort=False)


def build(output=DEFAULT_OUTPUT):
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        output.unlink()
    parroquias = administrative_layers()
    study_geometry = unary_union(parroquias.geometry)
    area = gpd.GeoDataFrame(
        {"nombre": ["Valle de los Chillos"], "fuente": ["unión administrativa Quito + Rumiñahui"],
         "fecha_fuente": [date.today().isoformat()], "crs_procesado": [CRS_METRIC]},
        geometry=[study_geometry], crs=CRS_METRIC,
    )
    write(area, output, "area_estudio")
    write(parroquias, output, "parroquias")

    quito_barrios = prepare(gpd.read_file(EXTRACTED / "Barrio_Sector" / "Barrio_Sector.shp", encoding="latin1"), "Municipio de Quito - Barrio_Sector")
    quito_barrios = quito_barrios[quito_barrios.geometry.intersects(study_geometry)]
    quito_barrios = quito_barrios[["NOMBRE", "BARRIO_ID", "fuente", "fecha_fuente", "crs_procesado", "geometry"]]
    quito_barrios = quito_barrios.rename(columns={"NOMBRE": "nombre_barrio_sector", "BARRIO_ID": "identificador_original"})
    quito_barrios["jurisdiccion"] = "Quito"

    rumi_barrios = prepare(gpd.read_file(ORIGINALS / "barrios_ruminahui.geojson"), "Rumiñahui - barrios_ruminahui.geojson")
    rumi_barrios = rumi_barrios[rumi_barrios.geometry.intersects(study_geometry)]
    rumi_barrios = rumi_barrios[["barrio_cc_", "id", "fuente", "fecha_fuente", "crs_procesado", "geometry"]]
    rumi_barrios = rumi_barrios.rename(columns={"barrio_cc_": "nombre_barrio_sector", "id": "identificador_original"})
    rumi_barrios["jurisdiccion"] = "Rumiñahui"
    barrios = pd.concat([quito_barrios, rumi_barrios], ignore_index=True, sort=False)
    write(barrios, output, "barrios_sectores")

    urban = barrios[barrios["nombre_barrio_sector"].str.contains(r"URBANIZ|CONJUNTO|RESIDENCIAL", case=False, na=False)].copy()
    urban["nombre_urbanizacion"] = urban["nombre_barrio_sector"]
    urban["tipo"] = "nombre_derivado_de_barrio"

    area_wgs = area.to_crs("EPSG:4326").geometry.iloc[0]
    bbox = area_wgs.bounds
    pbf = ORIGINALS / "ecuador-261210.osm.pbf"
    multipolygons = pyogrio.read_dataframe(pbf, layer="multipolygons", bbox=bbox, columns=["osm_id", "name", "place", "boundary", "landuse", "amenity", "other_tags"])
    multipolygons = prepare(gpd.GeoDataFrame(multipolygons, geometry="geometry", crs="EPSG:4326"), "OpenStreetMap Ecuador PBF")
    multipolygons = multipolygons[multipolygons.geometry.intersects(study_geometry) & multipolygons["name"].notna()]
    osm_urban = multipolygons[multipolygons["name"].str.contains(r"URBANIZ|CONJUNTO|RESIDENCIAL|CONDOMINIO", case=False, na=False)].copy()
    osm_urban["nombre_urbanizacion"] = osm_urban["name"]
    osm_urban["tipo"] = "candidato_nominal_osm"
    urban = pd.concat([urban[["nombre_urbanizacion", "tipo", "fuente", "fecha_fuente", "crs_procesado", "geometry"]], osm_urban[["nombre_urbanizacion", "tipo", "fuente", "fecha_fuente", "crs_procesado", "geometry"]]], ignore_index=True)
    write(urban, output, "urbanizaciones")

    censales = prepare(gpd.read_file(ORIGINALS / "sectores_censales_inec_chillos.geojson"), "INEC - sectores_censales_inec_chillos.geojson")
    censales = censales[censales.geometry.intersects(study_geometry)][["objectid", "sec", "fuente", "fecha_fuente", "crs_procesado", "geometry"]]
    censales = censales.rename(columns={"objectid": "identificador_original"})
    write(censales, output, "sectores_censales")

    roads = pyogrio.read_dataframe(pbf, layer="lines", bbox=bbox, columns=["osm_id", "name", "highway", "ref", "other_tags"])
    roads = prepare(gpd.GeoDataFrame(roads, geometry="geometry", crs="EPSG:4326"), "OpenStreetMap Ecuador PBF")
    roads = roads[roads.geometry.intersects(study_geometry) & roads["highway"].notna()].copy()
    roads["identificador_original"] = roads["osm_id"].astype("string")
    write(roads, output, "red_vial")

    localities = multipolygons.copy()
    localities["nombre_localidad"] = localities["name"]
    localities["identificador_original"] = localities["osm_id"].astype("string")
    write(localities, output, "localidades")
    return output


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--salida", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    path = build((ROOT / args.salida).resolve() if not args.salida.is_absolute() else args.salida)
    print(path.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
