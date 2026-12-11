"""Extracción y diagnóstico local de coordenadas públicas presentes en HTML.

El módulo no consulta servicios externos ni escribe el dataset inmobiliario.
Las coordenadas se conservan vinculadas a ``(source, listing_id)`` y su
clasificación expresa la incertidumbre de visibilidad y precisión.
"""

from collections import Counter, defaultdict
from pathlib import Path

import geopandas as gpd
import pandas as pd
from bs4 import BeautifulSoup
from shapely.geometry import Point

from ..scraping.inspeccionar_icasas import CARD as ICASAS_CARD, analytics, meta_content
from ..scraping.inspeccionar_plusvalia import read_state


def parse_coordinate(latitude, longitude):
    """Devuelve ``(lat, lon)`` si ambos valores son numéricos y válidos."""
    try:
        lat, lon = float(latitude), float(longitude)
    except (TypeError, ValueError):
        return None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    return lat, lon


def coordinate_status(*, in_area, repeated, visibility="desconocida"):
    """Clasifica una observación sin convertirla en una asignación territorial."""
    if not in_area:
        return "fuera_area"
    if repeated:
        return "repetida_requiere_revision"
    if visibility in {"oculta", "deliberadamente_oculta"}:
        return "no_utilizable"
    return "publica_visibilidad_pendiente"


def extract_html_coordinates(html_root):
    """Extrae coordenadas declaradas en el HTML, deduplicadas por anuncio."""
    observations = defaultdict(list)
    for path in sorted(Path(html_root).rglob("*.html")):
        soup = BeautifulSoup(path.read_bytes(), "html.parser")
        if "icasas" in path.parts:
            state = analytics([tag.string for tag in soup.select("script") if tag.string])
            cards = {card["id"]: card for card in soup.select(ICASAS_CARD)}
            for internal, listing in state.items():
                card = cards.get(internal)
                geo = card.select_one('span[itemprop="geo"]') if card else None
                pair = parse_coordinate(
                    meta_content(geo, 'meta[itemprop="latitude"]') if geo else None,
                    meta_content(geo, 'meta[itemprop="longitude"]') if geo else None,
                )
                if pair:
                    observations[("iCasas", str(listing["item_id"]))].append(
                        {"lat": pair[0], "lon": pair[1], "archivo": str(path),
                         "visibilidad": "desconocida", "metodo": "html_microdata_geo"}
                    )
        else:
            for listing in read_state(soup):
                location = listing.get("postingLocation") or {}
                geo = location.get("postingGeolocation") or {}
                pair = parse_coordinate(*(
                    (geo.get("geolocation") or {}).get(key) for key in ("latitude", "longitude")
                ))
                if pair:
                    observations[("Plusvalía", str(listing["postingId"]))].append(
                        {"lat": pair[0], "lon": pair[1], "archivo": str(path),
                         "visibilidad": geo.get("visibility", "desconocida"),
                         "metodo": "html_public_geo"}
                    )
    result = {}
    for key, values in observations.items():
        pairs = {(v["lat"], v["lon"]) for v in values}
        result[key] = {
            "source": key[0], "listing_id": key[1], "observaciones": values,
            "pares": sorted(pairs), "coordenada": next(iter(pairs)) if len(pairs) == 1 else None,
            "conflicto_coordenadas": len(pairs) > 1,
        }
    return result


def coordinate_frame(observations, dataset_keys=None):
    """Construye una tabla de anuncios únicos y no mezcla tarjetas HTML."""
    dataset_keys = set(dataset_keys or observations)
    rows = []
    for key, item in observations.items():
        if key not in dataset_keys or item["coordenada"] is None:
            continue
        lat, lon = item["coordenada"]
        rows.append({"source": key[0], "listing_id": key[1], "lat": lat, "lon": lon,
                     "n_observaciones_html": len(item["observaciones"]),
                     "visibilidad": item["observaciones"][0]["visibilidad"],
                     "conflicto_coordenadas": item["conflicto_coordenadas"]})
    frame = pd.DataFrame(rows)
    if frame.empty:
        return gpd.GeoDataFrame(frame, geometry=[], crs="EPSG:4326")
    counts = Counter(zip(frame.lat.round(6), frame.lon.round(6)))
    frame["repetida"] = [counts[(lat, lon)] > 1 for lat, lon in zip(frame.lat.round(6), frame.lon.round(6))]
    return gpd.GeoDataFrame(frame, geometry=[Point(lon, lat) for lat, lon in zip(frame.lat, frame.lon)], crs="EPSG:4326")


def spatial_matches(frame, gpkg, *, tolerance=0):
    """Cruza puntos con capas locales; ``tolerance`` se expresa en metros."""
    points = frame.to_crs(32717).copy()
    if tolerance:
        points["geometry"] = points.geometry.buffer(tolerance)
    result = points[["source", "listing_id", "geometry"]].copy()
    for layer, output in (("parroquias", "parroquia"), ("barrios_sectores", "barrio"),
                          ("urbanizaciones", "urbanizacion"), ("localidades", "localidad"),
                          ("sectores_censales", "sector_censal")):
        polygons = gpd.read_file(gpkg, layer=layer)
        name = next((column for column in ("nombre", "nombre_barrio_sector", "nombre_urbanizacion",
                                           "nombre_localidad", "identificador_original") if column in polygons), None)
        joined = gpd.sjoin(result, polygons[[name, "geometry"]], how="left", predicate="intersects")
        values = joined.groupby(["source", "listing_id"])[name].agg(
            lambda series: sorted({str(value) for value in series.dropna()})
        )
        result[output] = [values.get((source, listing), []) for source, listing in
                          zip(result.source, result.listing_id)]
    return result


def reconcile_labels(text_sector, spatial_sectors, text_parish=None, spatial_parish=None):
    """Resume la relación entre evidencia textual y espacial sin sobrescribirla."""
    spatial = set(spatial_sectors or [])
    if not spatial:
        relation = "sin_cruce_espacial"
    elif text_sector is None:
        relation = "nuevo_espacial"
    elif text_sector in spatial:
        relation = "coincidente"
    elif any(text_sector in value or value in text_sector for value in spatial):
        relation = "granularidad_o_anidamiento"
    else:
        relation = "conflicto_sectorial_revisar"
    parish_relation = "sin_comparacion"
    if text_parish and spatial_parish:
        parish_relation = "coincidente" if text_parish == spatial_parish else "conflicto_parroquial_revisar"
    return {"sector": relation, "parroquia": parish_relation}
