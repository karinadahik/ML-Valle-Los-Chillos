"""Construye un maestro V2 geográfico sin modificar los insumos históricos.

La salida completa conserva las 27 columnas originales y añade variables
geográficas separadas. Las evidencias espaciales pendientes de autorización
se conservan únicamente como diagnóstico y nunca activan una variable de
entrenamiento.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from ..geolocation.catalogo_ampliado import ROOT

DATASET = ROOT / "data" / "interim" / "dataset_consolidado.csv"
GEO_DIR = ROOT / "data" / "interim" / "geolocation_v2"
DEFAULT_OUTPUT_DIR = ROOT / "data" / "interim" / "dataset_v2"
KEY = ["source", "listing_id"]
ORIGINAL_COLUMNS = [
    "price_usd", "property_type", "construction_m2", "land_m2", "bedrooms",
    "bathrooms", "parking", "location", "age_years", "source", "url",
    "extraction_date", "total_m2", "unspecified_area_m2", "half_bathrooms",
    "sector", "parish", "location_raw", "title", "description", "listing_id",
    "hoa_fee_usd", "floors", "private_community", "security", "garden",
    "property_condition",
]

GEOGRAPHIC_COLUMNS = [
    "canton_final", "parroquia_final", "sector_final", "sector_id",
    "sector_confirmado", "sector_referencia", "urbanizacion_final",
    "confianza_sector", "confianza_parroquia", "estado_asignacion",
    "metodo_asignacion", "nivel_granularidad", "es_sector_confiable",
    "es_sector_aproximado", "estado_territorial",
]

DIAGNOSTIC_COLUMNS = [
    "candidato_nlp_id", "candidato_nlp_nombre", "candidatos_espaciales",
    "n_candidatos_espaciales", "espacial_repetida", "espacial_estado",
    "espacial_autorizacion", "espacial_uso_entrenamiento",
    "relacion_texto_espacial", "conflicto_territorial",
    "justificacion_geografica", "evidencias_rechazadas",
]

E0 = [
    "construction_m2", "land_m2", "total_m2", "bedrooms", "bathrooms",
    "half_bathrooms", "parking", "age_years", "hoa_fee_usd", "floors",
    "property_type", "parish", "sector", "property_condition",
    "private_community", "security", "garden",
]


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def load_inputs(dataset_path=DATASET, geo_dir=GEO_DIR):
    dataset = pd.read_csv(dataset_path, dtype={"source": "string", "listing_id": "string"})
    if list(dataset.columns) != ORIGINAL_COLUMNS or dataset.shape[1] != 27:
        raise ValueError("El consolidado no conserva el esquema original de 27 columnas.")
    if dataset.duplicated(KEY).any() or dataset[KEY].isna().any().any():
        raise ValueError("El consolidado contiene claves ausentes o duplicadas.")
    integration = json.loads((Path(geo_dir) / "integracion_geografica_v2.json").read_text(encoding="utf-8"))
    records = integration["anuncios"]
    by_key = {(str(row["source"]), str(row["listing_id"])): row for row in records}
    keys = list(zip(dataset.source.astype(str), dataset.listing_id.astype(str), strict=True))
    if set(keys) != set(by_key) or len(by_key) != len(dataset):
        raise ValueError("La integración geográfica no coincide uno a uno con el consolidado.")
    return dataset, by_key


def _flatten(record):
    spatial = record["candidatos_originales"].get("espacial", [])
    diagnostic = record["coordenada_diagnostica"]
    conflict = record["justificacion"].get("relacion_espacial", "")
    return {
        **{column: record.get(column) for column in GEOGRAPHIC_COLUMNS},
        "candidato_nlp_id": record["candidatos_originales"].get("nlp"),
        "candidato_nlp_nombre": record["candidatos_originales"].get("nlp_nombre"),
        "candidatos_espaciales": _json(spatial),
        "n_candidatos_espaciales": len(spatial),
        "espacial_repetida": diagnostic.get("repetida"),
        "espacial_estado": diagnostic.get("estado"),
        "espacial_autorizacion": diagnostic.get("autorizacion", "no_aplicable"),
        "espacial_uso_entrenamiento": False,
        "relacion_texto_espacial": conflict,
        "conflicto_territorial": "conflicto" in conflict or "revisar" in conflict,
        "justificacion_geografica": _json(record.get("justificacion", {})),
        "evidencias_rechazadas": _json(record.get("evidencias_rechazadas", [])),
    }


def enrich_dataset(dataset, records):
    rows = []
    for row in dataset.to_dict("records"):
        key = (str(row["source"]), str(row["listing_id"]))
        rows.append({**row, **_flatten(records[key])})
    result = pd.DataFrame(rows, columns=[*ORIGINAL_COLUMNS, *GEOGRAPHIC_COLUMNS, *DIAGNOSTIC_COLUMNS])
    if result[KEY].duplicated().any() or len(result) != len(dataset):
        raise ValueError("La unión geográfica no conserva una fila por anuncio.")
    return result


def experiment_manifest(frame):
    """Describe columnas, sin ajustar imputadores, codificadores ni escaladores."""
    return {
        "E0_originales": {"columnas": E0, "estado": "disponible_sin_nuevas_geograficas"},
        "E1_parroquia": {"columnas": [*E0, "parroquia_final"],
                         "estado": "condicional_licencia_y_validacion"},
        "E2_sector_nlp": {"columnas": [*E0, "parroquia_final", "sector_final", "sector_id",
                                       "confianza_sector", "estado_asignacion"],
                          "estado": "condicional_licencia_y_validacion"},
        "E3_sector_espacial": {"columnas": [*E0, "parroquia_final", "sector_final", "sector_id"],
                               "estado": "no_elegible_hasta_autorizacion_espacial"},
        "E4_integracion_elegible": {"columnas": [*E0, "canton_final", "parroquia_final", "sector_final",
                                                 "sector_id", "urbanizacion_final", "confianza_sector",
                                                 "confianza_parroquia", "estado_asignacion",
                                                 "nivel_granularidad", "es_sector_confiable",
                                                 "es_sector_aproximado"],
                                    "estado": "condicional_sin_calibracion_historica"},
        "excluidas_de_predictores": ["source", "listing_id", "url", "extraction_date", "title",
                                     "description", "location_raw", "candidatos_espaciales",
                                     "justificacion_geografica", "evidencias_rechazadas",
                                     "espacial_autorizacion"],
        "ajuste_estadistico": "pendiente; exclusivamente Training o dentro de cada fold",
        "filas": len(frame),
    }


def build_outputs(output_dir=DEFAULT_OUTPUT_DIR, dataset_path=DATASET, geo_dir=GEO_DIR):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    dataset, records = load_inputs(dataset_path, geo_dir)
    enriched = enrich_dataset(dataset, records)
    enriched["ml_elegibilidad"] = "pendiente_reconstruccion_historica"
    enriched["ml_fuentes_geograficas_autorizadas"] = False
    enriched.to_csv(output_dir / "dataset_maestro_v2.csv", index=False, encoding="utf-8")
    manifest = experiment_manifest(enriched)
    manifest.update({
        "filas_maestro": len(enriched), "columnas_maestro": len(enriched.columns),
        "columnas_originales": ORIGINAL_COLUMNS, "columnas_geograficas": GEOGRAPHIC_COLUMNS,
        "columnas_diagnostico": DIAGNOSTIC_COLUMNS,
        "anuncios_elegibles_ml_verificados": 0,
        "motivo_no_elegibilidad": "faltan salidas historicas de limpieza, duplicacion y grupos",
        "fuentes_geograficas_pendientes": ["cartografia barrial derivada", "coordenadas HTML", "OSM"],
    })
    (output_dir / "experimentos_geograficos_v2.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return enriched, manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--salida-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args(argv)
    frame, manifest = build_outputs(args.salida_dir)
    print(json.dumps({"filas": len(frame), "columnas": len(frame.columns),
                      "elegibles_ml_verificados": manifest["anuncios_elegibles_ml_verificados"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
