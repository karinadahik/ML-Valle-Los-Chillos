"""Prepara el candidato de casas y el protocolo V2 sin congelar particiones."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold, GroupShuffleSplit

from .construir_dataset_maestro_v2 import DATASET, DEFAULT_OUTPUT_DIR as MASTER_DIR
from .detectar_duplicados import compare, potential_groups

ROOT = DATASET.parents[2]
MASTER = MASTER_DIR / "dataset_maestro_v2.csv"
OUTPUT_DIR = ROOT / "data" / "interim" / "fase_4a"
KEY = ["source", "listing_id"]
SUSPECT_PRICES = {
    ("iCasas", "3ddd-85fb-e508c5f0-556a994bce88-415a"): 350.0,
    ("iCasas", "2e19-bedd-f9c987d6-7cb11414950-1273"): 580.0,
}
E0 = [
    "construction_m2", "land_m2", "total_m2", "bedrooms", "bathrooms",
    "half_bathrooms", "parking", "age_years", "hoa_fee_usd", "floors",
    "property_type", "parish", "sector", "property_condition",
    "private_community", "security", "garden",
]


def _key(row):
    return str(row["source"]), str(row["listing_id"])


def partition_digest(frame, indices, group_column="grupo_preventivo_v2"):
    rows = frame.iloc[list(indices)][KEY + [group_column]].astype(str).values.tolist()
    packet = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode()
    return hashlib.sha256(packet).hexdigest()


def propose_partition(frame, *, group_column="grupo_preventivo_v2", seed=42, test_size=.20):
    """Propone una partición; el módulo no la ejecuta durante la preparación."""
    splitter = GroupShuffleSplit(n_splits=1, test_size=test_size, random_state=seed)
    train, test = next(splitter.split(frame, groups=frame[group_column]))
    if set(frame.iloc[train][group_column]) & set(frame.iloc[test][group_column]):
        raise ValueError("La propuesta comparte grupos entre Training y Test.")
    return {
        "training_indices": train.tolist(), "test_indices": test.tolist(),
        "training_keys": frame.iloc[train][KEY].to_dict("records"),
        "test_keys": frame.iloc[test][KEY].to_dict("records"),
        "training_digest": partition_digest(frame, train, group_column),
        "test_digest": partition_digest(frame, test, group_column),
        "seed": seed, "test_size": test_size, "aprobada": False,
    }


def validate_cv(frame, *, group_column="grupo_preventivo_v2", n_splits=5):
    if frame[group_column].nunique() < n_splits:
        raise ValueError("No hay grupos suficientes para GroupKFold.")
    splitter = GroupKFold(n_splits=n_splits)
    return [{"fit_size": len(fit), "valid_size": len(valid),
             "groups_fit": int(frame.iloc[fit][group_column].nunique()),
             "groups_valid": int(frame.iloc[valid][group_column].nunique())}
            for fit, valid in splitter.split(frame, groups=frame[group_column])]


def clean_numeric(frame):
    result = frame.copy()
    exclusions = []
    for index, row in result.iterrows():
        key = _key(row)
        price = row["price_usd"]
        if pd.isna(price) or not np.isfinite(price) or price <= 1:
            exclusions.append({**dict(zip(KEY, key)), "motivo": "precio_no_verificado_o_no_positivo",
                               "valor": None if pd.isna(price) else float(price)})
        elif key in SUSPECT_PRICES and float(price) == SUSPECT_PRICES[key]:
            exclusions.append({**dict(zip(KEY, key)), "motivo": "precio_de_venta_no_verificado",
                               "valor": float(price)})
    invalid_type = ~result["property_type"].isin(["casa", "departamento"])
    for index in result.index[invalid_type.fillna(True)]:
        exclusions.append({**dict(zip(KEY, _key(result.loc[index]))), "motivo": "tipo_de_vivienda_fuera_esquema",
                           "valor": str(result.loc[index, "property_type"])})
    # Estas correcciones no alteran el maestro. Solo se aplican a la copia
    # candidata y quedan registradas como cambios reversibles a nulo.
    construction_bad = result["construction_m2"].notna() & result["total_m2"].notna() & (
        result["construction_m2"] > result["total_m2"])
    result.loc[construction_bad, "construction_m2"] = np.nan
    fee_bad = result["hoa_fee_usd"].notna() & result["price_usd"].notna() & (
        result["hoa_fee_usd"] >= result["price_usd"])
    result.loc[fee_bad, "hoa_fee_usd"] = np.nan
    result.loc[result["hoa_fee_usd"].eq(0), "hoa_fee_usd"] = np.nan
    changes = {
        "construction_m2_a_nulo": int(construction_bad.sum()),
        "hoa_fee_mayor_o_igual_precio_a_nulo": int(fee_bad.sum()),
        "hoa_fee_cero_a_nulo": int((frame["hoa_fee_usd"] == 0).sum()),
    }
    excluded_keys = {(x["source"], x["listing_id"]) for x in exclusions}
    kept = result[[key not in excluded_keys for key in map(_key, result.to_dict("records"))]].copy()
    return kept, exclusions, changes


def build_preventive_groups(frame):
    left, right, levels, methods, _, _ = compare(frame)
    membership, groups = potential_groups(len(frame), left, right, levels)
    labels = {}
    records = []
    for group, members, complete in groups:
        label = f"V2-G{len(records) + 1:04d}"
        for member in members:
            labels[member] = label
        records.append({"grupo_preventivo_v2": label, "tamano": len(members),
                        "respaldo_directo_completo": bool(complete),
                        "tipo": "candidato_preventivo_no_confirmado"})
    for index, row in enumerate(frame.to_dict("records")):
        if index not in labels:
            label = "V2-S-" + hashlib.sha256(json.dumps(_key(row), ensure_ascii=False).encode()).hexdigest()[:16]
            labels[index] = label
    result = frame.copy()
    result["grupo_preventivo_v2"] = [labels[index] for index in range(len(result))]
    return result, records, {"pares_evaluados": len(levels),
                             "niveles": {str(level): int((levels == level).sum()) for level in range(4)},
                             "grupos_multianuncio": len(records),
                             "anuncios_en_grupos_multianuncio": int(sum(item["tamano"] for item in records)),
                             "duplicados_confirmados": 0}


def build_outputs(output_dir=OUTPUT_DIR):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    master = pd.read_csv(MASTER, dtype={"source": str, "listing_id": str})
    if master.duplicated(KEY).any() or len(master) != 1624:
        raise ValueError("El maestro V2 no tiene las 1.624 claves únicas esperadas.")
    cleaned, exclusions, changes = clean_numeric(master)
    grouped, group_records, group_summary = build_preventive_groups(cleaned)
    houses = grouped[grouped["property_type"].eq("casa")].copy()
    houses.to_csv(output_dir / "dataset_candidato_casas_v2.csv", index=False, encoding="utf-8")
    grouped.to_csv(output_dir / "dataset_candidato_todas_v2.csv", index=False, encoding="utf-8")
    pd.DataFrame(exclusions).to_csv(output_dir / "exclusiones_fase_4a.csv", index=False, encoding="utf-8")
    pd.DataFrame(group_records).to_csv(output_dir / "grupos_preventivos_v2.csv", index=False, encoding="utf-8")
    e1 = [column for column in E0 if column != "parish"] + ["parroquia_final"]
    e2 = [column for column in e1 if column != "sector"] + ["sector_final"]
    experiment = {
        "E0": E0,
        "E1": e1,
        "E2": e2,
        "E3": e2.copy(),
        "E4": [column for column in e2 if column != "sector_final"] + ["canton_final", "sector_final", "urbanizacion_final",
               "confianza_sector", "confianza_parroquia", "estado_asignacion",
               "nivel_granularidad", "es_sector_confiable", "es_sector_aproximado"],
        "regla_no_duplicacion": "sector_id no se usa junto con sector_final; se utiliza sector_final como representación categórica.",
        "excluidas": ["price_usd", "source", "listing_id", "url", "title", "description", "location_raw",
                      "grupo_preventivo_v2", "candidatos_espaciales", "justificacion_geografica",
                      "evidencias_rechazadas", "espacial_autorizacion", "espacial_uso_entrenamiento"],
        "fuentes_pendientes": ["cartografia derivada para NLP", "coordenadas HTML", "OSM"],
        "ajuste_estadistico": "solo Training o folds; no ejecutado",
    }
    protocol = {
        "poblacion_total_limpia": len(grouped),
        "poblacion_casas": len(houses),
        "poblacion_departamentos": int((grouped["property_type"] == "departamento").sum()),
        "exclusiones": len(exclusions), "cambios_nulos": changes,
        "grupos": group_summary, "distribucion_grupos": grouped["grupo_preventivo_v2"].value_counts().value_counts().sort_index().to_dict(),
        "particion": {"metodo": "GroupShuffleSplit", "test_size": .20, "random_state": 42, "ejecutada": False},
        "validacion_cruzada": {"metodo": "GroupKFold", "n_splits": 5, "ejecutada": False},
        "experimentos": experiment,
        "nota": "Las exploraciones geográficas previas usaron el dataset completo; la futura partición no será completamente ajena a ellas.",
    }
    (output_dir / "protocolo_fase_4a.json").write_text(json.dumps(protocol, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (output_dir / "variables_experimentos_fase_4a.json").write_text(json.dumps(experiment, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return grouped, houses, protocol


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--salida-dir", type=Path, default=OUTPUT_DIR)
    args = parser.parse_args(argv)
    grouped, houses, protocol = build_outputs(args.salida_dir)
    print(json.dumps({"total": len(grouped), "casas": len(houses), "exclusiones": protocol["exclusiones"],
                      "grupos_multianuncio": protocol["grupos"]["grupos_multianuncio"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
