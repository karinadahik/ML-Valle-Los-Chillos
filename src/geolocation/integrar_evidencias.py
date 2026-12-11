"""Integración provisional de evidencias geográficas por anuncio.

El módulo no modifica el dataset inmobiliario. Produce un registro único por
``(source, listing_id)`` y conserva por separado evidencias textuales
utilizables y cruces espaciales cuya autorización o precisión aún está
pendiente de confirmar.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point

from .catalogo_ampliado import DEFAULT_OUTPUT, GPKG, ROOT, normalize_name
from .nlp_territorial import Index, classify_entity_name, public_texts
from .recuperar_coordenadas import coordinate_frame, extract_html_coordinates

DATASET = ROOT / "data" / "interim" / "dataset_consolidado.csv"
DEFAULT_OUTPUT_DIR = ROOT / "data" / "interim" / "geolocation_v2"
SCENARIOS = {"conservador": {"alta"}, "moderado": {"alta", "media"},
             "flexible": {"alta", "media", "baja"}}


def _value(value):
    return None if value is None or pd.isna(value) else str(value).strip() or None


def _fields(row, html_values):
    fields = []
    for name in ("sector", "location", "location_raw", "title", "description"):
        value = _value(row.get(name))
        if value:
            fields.append((name, value))
    fields.extend(("html", value) for value in html_values if value)
    return fields


def _parish_meta(gpkg):
    frame = gpd.read_file(gpkg, layer="parroquias")
    result = {}
    for row in frame.itertuples():
        name = _value(getattr(row, "nombre", None))
        if name:
            result[normalize_name(name)] = {
                "nombre": name,
                "canton": _value(getattr(row, "jurisdiccion", None)),
            }
    return result


def _urbanization_hits(text, catalog):
    key = normalize_name(text)
    hits = []
    for entity in catalog.get("entidades", []):
        if entity.get("tipo") != "urbanizacion":
            continue
        name = entity.get("nombre_normalizado")
        if name and re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", key):
            hits.append(entity.get("nombre_original"))
    return sorted({name for name in hits if name})


def _spatial_index(gpkg):
    barrios = gpd.read_file(gpkg, layer="barrios_sectores")
    keep = []
    for index, row in barrios.iterrows():
        name = _value(row.get("nombre_barrio_sector"))
        identifier = _value(row.get("identificador_original"))
        if not name or not identifier or classify_entity_name(name) != "entidad":
            continue
        keep.append((index, name, identifier, _value(row.get("parroquia"))))
    records = barrios.loc[[item[0] for item in keep]].copy()
    records["_name"] = [item[1] for item in keep]
    records["_id"] = [item[2] for item in keep]
    records["_parish"] = [item[3] for item in keep]
    return records


def _spatial_evidence(key, coordinate, repeated, visibility, barrios, parish_meta):
    if coordinate is None:
        return {"estado": "sin_coordenada", "candidatos": [], "autorizacion": "no_aplicable"}
    lat, lon = coordinate
    point = gpd.GeoSeries([Point(lon, lat)], crs="EPSG:4326").to_crs("EPSG:32717").iloc[0]
    matches = barrios[barrios.geometry.intersects(point)]
    candidates = []
    for _, row in matches.iterrows():
        candidates.append({
            "sector_id": "b:" + str(row["_id"]), "nombre": row["_name"],
            "parroquia": row["_parish"],
        })
    if visibility in {"oculta", "deliberadamente_oculta"}:
        status = "deliberadamente_oculta_no_utilizable"
    elif repeated:
        status = "repetida_requiere_revision"
    elif candidates:
        status = "candidato_espacial_autorizacion_pendiente"
    else:
        status = "sin_barrio_exactamente_contenedor"
    return {
        "estado": status, "autorizacion": "pendiente_de_confirmacion",
        "lat": lat, "lon": lon, "visibilidad": visibility,
        "repetida": bool(repeated), "candidatos": candidates,
    }


def _spatial_relation(text_uid, text_parish, spatial):
    candidates = spatial.get("candidatos", [])
    if not candidates:
        return "sin_candidato_espacial"
    ids = {item["sector_id"] for item in candidates}
    if text_uid and text_uid in ids:
        relation = "coincidente"
    elif text_uid and any(text_uid.split(":", 1)[-1].casefold() == item["nombre"].casefold() for item in candidates):
        relation = "equivalente_nominal_revisar"
    elif text_uid:
        relation = "diferencia_territorial_revisar"
    else:
        relation = "nuevo_candidato_espacial"
    parish_values = {normalize_name(item["parroquia"]) for item in candidates if item.get("parroquia")}
    if text_parish and parish_values and normalize_name(text_parish) not in parish_values:
        return relation + "+conflicto_parroquial"
    return relation


def integrate_records(dataset, *, gpkg=GPKG, catalog_path=DEFAULT_OUTPUT,
                      html_root=None, include_pending_spatial=False):
    """Integra en memoria y devuelve una fila geográfica por anuncio.

    ``include_pending_spatial`` existe solo para diagnósticos controlados; es
    falso por defecto y no convierte una fuente pendiente en evidencia elegible.
    """
    catalog = json.loads(Path(catalog_path).read_text(encoding="utf-8"))
    parish_meta = _parish_meta(gpkg)
    barrios = _spatial_index(gpkg)
    index = Index()
    html_root = html_root or ROOT / "data" / "raw_html"
    html_values_raw = public_texts()
    html_values = {(str(source), str(listing_id)): values
                   for (source, listing_id), values in html_values_raw.items()}
    observations = extract_html_coordinates(html_root)
    keys = list(zip(dataset["source"].astype(str), dataset["listing_id"].astype(str), strict=True))
    coordinate_table = coordinate_frame(observations, keys)
    coordinate_by_key = {(r.source, r.listing_id): r for r in coordinate_table.itertuples()}
    records = []
    for row in dataset.to_dict("records"):
        key = (str(row["source"]), str(row["listing_id"]))
        fields = _fields(row, html_values.get(key, []))
        nlp = index.resolve_geography(fields, _value(row.get("parish")))
        sector = nlp["sector"]
        parish = nlp["parroquia"]
        parish_name = parish.get("nombre_normalizado")
        meta = parish_meta.get(parish_name, {}) if parish_name else {}
        coordinate = coordinate_by_key.get(key)
        spatial = _spatial_evidence(
            key, (coordinate.lat, coordinate.lon) if coordinate is not None else None,
            bool(coordinate.repetida) if coordinate is not None else False,
            _value(coordinate.visibilidad) if coordinate is not None else None,
            barrios, parish_meta,
        )
        uid = sector.get("identificador")
        label = index.labels.get(uid) if uid else None
        sector_conf = sector.get("confianza", "nula")
        sector_state = sector.get("estado", "sin_evidencia")
        if sector_state == "declarado":
            assignment = "declarado"
        elif sector_state in {"inferido", "candidato_unico"}:
            assignment = "inferido"
        elif sector_state == "aproximado":
            assignment = "aproximado"
        else:
            assignment = "no_resuelto" if sector_state not in {"incompatible", "ambiguo"} else sector_state
        urban_hits = _urbanization_hits(" ".join(v for _, v in fields), catalog)
        rejected = []
        if spatial.get("autorizacion") == "pendiente_de_confirmacion":
            rejected.append({"tipo": "espacial", "motivo": "visibilidad_licencia_o_reutilizacion_pendiente",
                             "candidatos": spatial.get("candidatos", [])})
        if len(urban_hits) > 1:
            rejected.append({"tipo": "urbanizacion", "motivo": "multiples_candidatos", "candidatos": urban_hits})
        spatial_relation = _spatial_relation(uid, parish_name, spatial)
        records.append({
            "source": key[0], "listing_id": key[1],
            "canton_final": meta.get("canton"), "parroquia_final": parish_name,
            "sector_final": label, "sector_id": uid,
            "sector_confirmado": False,
            "sector_referencia": label if assignment == "aproximado" else None,
            "urbanizacion_final": urban_hits[0] if len(urban_hits) == 1 else None,
            "confianza_sector": sector_conf, "confianza_parroquia": parish.get("confianza", "nula"),
            "estado_asignacion": assignment,
            "metodo_asignacion": "nlp_territorial" if uid else "sin_asignacion",
            "nivel_granularidad": "sector_analitico" if uid else ("parroquia" if parish_name else None),
            "es_sector_confiable": bool(uid and sector_conf in {"alta", "media"}),
            "es_sector_aproximado": assignment == "aproximado",
            "estado_territorial": "elegible_textual" if uid else "sin_evidencia_elegible",
            "candidatos_originales": {
                "declarado": {"sector": _value(row.get("sector")),
                              "parroquia": _value(row.get("parish")),
                              "location": _value(row.get("location"))},
                "nlp": uid, "nlp_nombre": label,
                "espacial": spatial.get("candidatos", []),
            },
            "justificacion": {"nlp_estado": sector_state, "relacion_espacial": spatial_relation,
                              "evidencia_parroquia": parish.get("estado"),
                              "urbanizacion_candidata": urban_hits},
            "evidencias_rechazadas": rejected,
            "coordenada_diagnostica": spatial,
            "uso_coordenada": "diagnostico_pendiente" if spatial.get("candidatos") else spatial.get("estado"),
        })
    if include_pending_spatial:
        # Deliberadamente no se activa desde la CLI por defecto.
        for record in records:
            candidates = record["candidatos_originales"]["espacial"]
            if not record["sector_id"] and len(candidates) == 1:
                candidate = candidates[0]
                record["sector_final"] = candidate["nombre"]
                record["sector_id"] = candidate["sector_id"]
                record["estado_territorial"] = "diagnostico_espacial_pendiente"
                record["metodo_asignacion"] = "espacial_pendiente"
    return records


def scenario_records(records, name):
    allowed = SCENARIOS[name]
    result = []
    for record in records:
        if record["sector_id"] and record["confianza_sector"] in allowed:
            result.append(record)
    return result


def summarize(records, *, diagnostic=False, total_count=None):
    selected = [r for r in records if r["sector_id"]]
    denominator = total_count if total_count is not None else len(records)
    return {
        "anuncios": denominator, "sectorizados": len(selected),
        "cobertura_pct": round(100 * len(selected) / denominator, 2) if denominator else 0,
        "sectores_distintos": len({r["sector_id"] for r in selected}),
        "por_sector": dict(sorted(Counter(r["sector_final"] for r in selected).items())),
        "por_portal": dict(Counter(r["source"] for r in selected)),
        "por_confianza": dict(Counter(r["confianza_sector"] for r in selected)),
        "por_estado": dict(Counter(r["estado_asignacion"] for r in selected)),
        "diagnostico": diagnostic,
    }


def build_outputs(output_dir=DEFAULT_OUTPUT_DIR):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    dataset = pd.read_csv(DATASET, dtype={"source": str, "listing_id": str})
    records = integrate_records(dataset)
    key_set = list(zip(dataset.source.astype(str), dataset.listing_id.astype(str), strict=True))
    result_keys = [(r["source"], r["listing_id"]) for r in records]
    if len(records) != len(dataset) or len(set(result_keys)) != len(dataset) or set(result_keys) != set(key_set):
        raise ValueError("la integración no conserva exactamente las claves del dataset")
    scenarios = {name: summarize(scenario_records(records, name), total_count=len(records)) for name in SCENARIOS}
    diagnostic = summarize(records, diagnostic=True)
    nlp_keys = { (r["source"], r["listing_id"]) for r in records if r["candidatos_originales"]["nlp"] }
    spatial_keys = { (r["source"], r["listing_id"]) for r in records if r["candidatos_originales"]["espacial"] }
    diagnostic["candidatos_espaciales"] = len(spatial_keys)
    diagnostic["candidatos_nlp"] = len(nlp_keys)
    diagnostic["solapamiento_nlp_espacial"] = len(nlp_keys & spatial_keys)
    diagnostic["candidatos_sectoriales_union"] = len(nlp_keys | spatial_keys)
    diagnostic["cobertura_candidata_union_pct"] = round(100 * len(nlp_keys | spatial_keys) / len(records), 2)
    diagnostic["espacial_autorizacion_pendiente"] = sum(
        bool(r["candidatos_originales"]["espacial"]) and bool(r["evidencias_rechazadas"])
        for r in records)
    payload = {"version": "fase-2f-provisional", "anuncios": records,
               "metadatos": {"fuentes_espaciales": "diagnosticas_pendientes", "n_anuncios": len(records)}}
    (output_dir / "integracion_geografica_v2.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (output_dir / "escenarios_geograficos_v2.json").write_text(json.dumps({"escenarios": scenarios, "diagnostico_espacial": diagnostic}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return records, scenarios, diagnostic


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--salida-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args(argv)
    records, scenarios, diagnostic = build_outputs(args.salida_dir)
    print(json.dumps({"anuncios": len(records), "escenarios": scenarios,
                      "diagnostico_espacial": diagnostic}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
