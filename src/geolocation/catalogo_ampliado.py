"""Catálogo geográfico provisional basado en la base cartográfica local."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from unicodedata import normalize as unicode_normalize

import geopandas as gpd


ROOT = Path(__file__).resolve().parents[2]
GPKG = ROOT / "data" / "geospatial" / "processed" / "valle_los_chillos_base_reproducible.gpkg"
ORIGINAL = ROOT / "config" / "catalogo_geografico.json"
DEFAULT_OUTPUT = ROOT / "config" / "catalogo_geografico_ampliado_provisional.json"
GPKG_REF = "data/geospatial/processed/valle_los_chillos_base_reproducible.gpkg"
GENERIC = {"urbanizacion", "urb", "conjunto", "residencial", "privada", "privado", "barrio", "sector"}
ABBREVIATIONS = (("avenida", "av"), ("avda", "av"), ("urbanizacion", "urb"), ("conjunto residencial", "conj"), ("conjunto", "conj"), ("ciudadela", "cdla"))


def normalize_name(value):
    text = unicode_normalize("NFKD", str(value).casefold())
    text = "".join(c for c in text if not 0x300 <= ord(c) <= 0x36F)
    text = re.sub(r"[^\w\s]", " ", text, flags=re.UNICODE)
    return " ".join(text.split())


def aliases_for(name):
    aliases = {normalize_name(name)}
    for long, short in ABBREVIATIONS:
        key = normalize_name(name)
        if key.startswith(long + " "):
            aliases.add(short + key[len(long):])
    return sorted(aliases)


def geometry_ref(layer, row, identifier):
    return {"geopackage": GPKG_REF, "capa": layer, "identificador": str(identifier) if identifier is not None else None, "fila": int(row)}


def entity(name, kind, layer, row, identifier, *, source, parish=None, status="candidato", confidence="baja", aliases=None):
    original = str(name).strip()
    return {
        "id": f"{kind}:{layer}:{row}", "nombre_original": original, "nombre_normalizado": normalize_name(original),
        "tipo": kind, "aliases": aliases or aliases_for(original), "canton": None,
        "parroquias_candidatas": [parish] if parish else [], "barrio_sector_relacionado": [],
        "geometria": geometry_ref(layer, row, identifier), "fuente": source, "fecha_version": None,
        "licencia": "pendiente_de_confirmacion", "estado_verificacion": status, "nivel_confianza": confidence,
    }


def build_catalog(output=DEFAULT_OUTPUT):
    base = json.loads(ORIGINAL.read_text(encoding="utf-8"))
    entities = []
    for item in base["parroquias"]:
        entities.append({**item, "tipo": "parroquia", "nombre_original": item["nombre"], "nombre_normalizado": normalize_name(item["nombre"]), "aliases": sorted({normalize_name(item["nombre"]), *(normalize_name(x) for x in item.get("variantes", []))}), "estado_verificacion": "catalogado", "nivel_confianza": "alta", "geometria": None})
    for item in base["sectores"]:
        entities.append({**item, "tipo": "sector", "nombre_original": item["nombre"], "nombre_normalizado": normalize_name(item["nombre"]), "aliases": [normalize_name(item["nombre"])], "estado_verificacion": "catalogado", "nivel_confianza": "media", "geometria": None})
    parish_frame = gpd.read_file(GPKG, layer="parroquias")
    for item in entities:
        if item["tipo"] == "parroquia":
            matches = parish_frame[parish_frame["nombre"].astype(str).map(normalize_name) == item["nombre_normalizado"]]
            if len(matches) == 1:
                row = matches.iloc[0]
                item["geometria"] = geometry_ref("parroquias", matches.index[0], row.get("identificador_original"))
                item["canton"] = row.get("jurisdiccion")
                item["fecha_version"] = row.get("fecha_fuente")
                item["licencia"] = "pendiente_de_confirmacion"
    for layer, kind, name_col, id_col, source in (("barrios_sectores", "barrio", "nombre_barrio_sector", "identificador_original", "cartografia_barrial"), ("urbanizaciones", "urbanizacion", "nombre_urbanizacion", None, "cartografia_barrial_u_osm"), ("red_vial", "calle_avenida", "name", "osm_id", "OpenStreetMap"), ("localidades", "localidad", "nombre_localidad", "osm_id", "OpenStreetMap"), ("sectores_censales", "sector_censal", "sec", "sec", "INEC")):
        frame = gpd.read_file(GPKG, layer=layer)
        for row, record in frame.iterrows():
            name = record.get(name_col)
            if name is None or not str(name).strip() or str(name).casefold() == "nan":
                continue
            identifier = record.get(id_col) if id_col else row
            parish = record.get("parroquia") if "parroquia" in record else None
            status = "referencia_cartografica" if kind in {"barrio", "urbanizacion", "calle_avenida", "localidad"} else "sector_censal_no_inmobiliario" if kind == "sector_censal" else "administrativo"
            confidence = "alta" if kind == "parroquia" else "media" if kind in {"barrio", "calle_avenida", "localidad"} else "baja"
            entities.append(entity(name, kind, layer, row, identifier, source=source, parish=parish, status=status, confidence=confidence))
    result = {"version": "provisional-2b", "fuentes": {"catalogo_original": str(ORIGINAL.relative_to(ROOT)), "geopackage": GPKG_REF}, "criterios": {"normalizacion": "Unicode NFKD, minusculas, tildes removidas solo en nombre_normalizado", "sectores_censales": "categoria independiente; no son sectores inmobiliarios", "licencias": "pendientes de confirmacion por fuente"}, "entidades": entities}
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


def lookup(text, catalog, *, context=None):
    key = normalize_name(text)
    exact = [e for e in catalog["entidades"] if key == e["nombre_normalizado"] or key in e.get("aliases", [])]
    if context:
        exact = [e for e in exact if not e["parroquias_candidatas"] or context in e["parroquias_candidatas"]]
    return exact


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--salida", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    output = args.salida if args.salida.is_absolute() else ROOT / args.salida
    result = build_catalog(output)
    print(json.dumps({"salida": str(output.relative_to(ROOT)), "entidades": len(result["entidades"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
