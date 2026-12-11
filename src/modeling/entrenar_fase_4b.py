"""Congela casas, particiona y evalúa Dummy/RF solo con CV de Training."""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import (mean_absolute_error, mean_squared_error, r2_score,
                             median_absolute_error)
from sklearn.model_selection import GroupKFold, GroupShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from sklearn.dummy import DummyRegressor
from sklearn.preprocessing import FunctionTransformer

from ..cleaning.construir_dataset_maestro_v2 import ROOT
from ..cleaning.preparar_fase_4a import build_preventive_groups

MASTER = ROOT / "data" / "interim" / "dataset_v2" / "dataset_maestro_v2.csv"
DEFAULT_OUTPUT = ROOT / "data" / "interim" / "fase_4b"
KEY = ["source", "listing_id"]
TARGET = "price_usd"
NUMERIC = ["construction_m2", "land_m2", "total_m2", "bedrooms", "bathrooms",
           "half_bathrooms", "parking", "age_years", "hoa_fee_usd", "floors"]
FLAGS = ["private_community", "security", "garden"]
E00 = [*NUMERIC, "property_condition", *FLAGS]
E0 = [*E00, "parish", "sector"]
CONFIG = {
    "n_estimators": 300, "criterion": "squared_error", "max_depth": None,
    "min_samples_split": 2, "min_samples_leaf": 2, "max_features": 1.0,
    "bootstrap": True, "n_jobs": 1, "random_state": 42,
}


def _key(row):
    return str(row["source"]), str(row["listing_id"])


def clean_houses(master):
    frame = master[master["property_type"].eq("casa")].copy()
    exclusions = []
    for _, row in frame.iterrows():
        key = (str(row["source"]), str(row["listing_id"]))
        price = row[TARGET]
        if pd.isna(price) or not np.isfinite(price) or price <= 1:
            exclusions.append({**dict(zip(KEY, key)), "motivo": "precio_no_verificado_o_no_positivo",
                               "valor": None if pd.isna(price) else float(price)})
        elif key in {
            ("iCasas", "3ddd-85fb-e508c5f0-556a994bce88-415a"),
            ("iCasas", "2e19-bedd-f9c987d6-7cb11414950-1273"),
        }:
            exclusions.append({**dict(zip(KEY, key)), "motivo": "precio_de_venta_no_verificado",
                               "valor": float(price)})
    excluded = {(x["source"], x["listing_id"]) for x in exclusions}
    frame = frame[[ (str(row["source"]), str(row["listing_id"])) not in excluded
                    for row in frame.to_dict("records")]].copy()
    frame.loc[frame["hoa_fee_usd"].eq(0), "hoa_fee_usd"] = np.nan
    frame.loc[frame["hoa_fee_usd"].ge(frame[TARGET]), "hoa_fee_usd"] = np.nan
    return frame, exclusions


def semantic_audit(master):
    rows = []
    surface = master["construction_m2"].notna() & master["total_m2"].notna() & (
        master["construction_m2"] > master["total_m2"])
    for _, row in master[surface].iterrows():
        rows.append({**dict(zip(KEY, _key(row))), "campo": "construction_m2",
                     "valor": float(row["construction_m2"]), "referencia": float(row["total_m2"]),
                     "decision": "conservar_valor_publicado",
                     "motivo": "total_m2_y_construction_m2_no_son_semanticamente_equivalentes; puede existir mult planta",
                     "plantas_publicadas": None if pd.isna(row["floors"]) else float(row["floors"])})
    zero = master["hoa_fee_usd"].eq(0)
    for _, row in master[zero].iterrows():
        rows.append({**dict(zip(KEY, _key(row))), "campo": "hoa_fee_usd",
                     "valor": 0.0, "referencia": None, "decision": "convertir_a_nulo",
                     "motivo": "cero_no_distingue_exencion_de_ausencia_de_informacion",
                     "plantas_publicadas": None})
    conflict = master["hoa_fee_usd"].notna() & master[TARGET].notna() & (
        master["hoa_fee_usd"] >= master[TARGET])
    for _, row in master[conflict].iterrows():
        rows.append({**dict(zip(KEY, _key(row))), "campo": "hoa_fee_usd",
                     "valor": float(row["hoa_fee_usd"]), "referencia": float(row[TARGET]),
                     "decision": "convertir_a_nulo",
                     "motivo": "alicuota_igual_o_superior_al_precio_objetivo",
                     "plantas_publicadas": None})
    return pd.DataFrame(rows)


def digest_keys(frame, indices, group_column="grupo_preventivo_v2"):
    packet = json.dumps(frame.iloc[list(indices)][KEY + [group_column]].astype(str).values.tolist(),
                        ensure_ascii=False, separators=(",", ":")).encode()
    return hashlib.sha256(packet).hexdigest()


def make_preprocessor(columns):
    numeric = [column for column in columns if column in NUMERIC]
    categorical = [column for column in columns if column not in numeric]
    return ColumnTransformer([
        ("numericas", Pipeline([
            ("mediana", SimpleImputer(strategy="median", add_indicator=True,
                                      keep_empty_features=True)),
        ]), numeric),
        ("categoricas", Pipeline([
            ("desconocido", SimpleImputer(strategy="constant", fill_value="Desconocido")),
            ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]), categorical),
    ], remainder="drop")


def _coerce_frame(frame, *, columns):
    result = frame[columns].copy()
    for column in NUMERIC:
        if column in result:
            result[column] = pd.to_numeric(result[column], errors="coerce")
    for column in result.columns:
        if column not in NUMERIC:
            result[column] = result[column].astype("string").fillna("Desconocido")
    return result


def make_model(kind, columns):
    transformer = make_preprocessor(columns)
    if kind == "Dummy":
        model = DummyRegressor(strategy="median")
    elif kind == "RandomForest":
        model = RandomForestRegressor(**CONFIG)
    else:
        raise ValueError(f"modelo no soportado: {kind}")
    return Pipeline([
        ("tipos", FunctionTransformer(_coerce_frame, kw_args={"columns": columns},
                                      feature_names_out="one-to-one")),
        ("preprocesamiento", transformer), ("modelo", model),
    ])


def metrics(actual, predicted):
    absolute = np.abs(actual - predicted)
    return {
        "MAE": float(mean_absolute_error(actual, predicted)),
        "RMSE": float(np.sqrt(mean_squared_error(actual, predicted))),
        "R2": float(r2_score(actual, predicted)),
        "MedAE": float(median_absolute_error(actual, predicted)),
        "MdAPE_pct": float(np.median(absolute / actual) * 100),
    }


def build_partition(frame, seed=42):
    splitter = GroupShuffleSplit(n_splits=1, test_size=.20, random_state=seed)
    train, test = next(splitter.split(frame, groups=frame["grupo_preventivo_v2"]))
    train_groups = set(frame.iloc[train]["grupo_preventivo_v2"])
    test_groups = set(frame.iloc[test]["grupo_preventivo_v2"])
    if train_groups & test_groups or set(train) & set(test) or len(set(train) | set(test)) != len(frame):
        raise ValueError("La partición viola integridad de filas o grupos.")
    return train, test


def build_folds(frame, train_indices):
    train_frame = frame.iloc[train_indices].reset_index(drop=True)
    splitter = GroupKFold(n_splits=5)
    records = []
    for fold, (fit, valid) in enumerate(
            splitter.split(train_frame, groups=train_frame["grupo_preventivo_v2"]), start=1):
        if set(train_frame.iloc[fit]["grupo_preventivo_v2"]) & set(train_frame.iloc[valid]["grupo_preventivo_v2"]):
            raise ValueError("Un fold comparte grupos entre ajuste y validación.")
        records.extend({"source": row["source"], "listing_id": row["listing_id"],
                        "fold": fold, "rol": "validacion",
                        "grupo_preventivo_v2": row["grupo_preventivo_v2"]}
                       for _, row in train_frame.iloc[valid].iterrows())
    return pd.DataFrame(records), train_frame


def evaluate_cv(train_frame, folds, columns):
    fold_ids = {tuple(row[key] for key in KEY): int(row["fold"])
                for row in folds.to_dict("records")}
    rows = []
    oof = []
    for model_name in ("Dummy", "RandomForest"):
        for fold in range(1, 6):
            valid = train_frame[[fold_ids[(str(row["source"]), str(row["listing_id"]))] == fold
                                 for row in train_frame.to_dict("records")]]
            fit = train_frame[[fold_ids[(str(row["source"]), str(row["listing_id"]))] != fold
                               for row in train_frame.to_dict("records")]]
            estimator = make_model(model_name, columns)
            start = time.perf_counter()
            estimator.fit(fit[columns], fit[TARGET])
            prediction = estimator.predict(valid[columns])
            elapsed = time.perf_counter() - start
            values = metrics(valid[TARGET].to_numpy(), prediction)
            transformed = len(estimator.named_steps["preprocesamiento"].get_feature_names_out())
            rows.append({"modelo": model_name, "fold": fold, "n_validacion": len(valid),
                         "tiempo_ajuste_s": elapsed, "n_caracteristicas": transformed, **values})
            if model_name == "RandomForest":
                q1, q2 = fit[TARGET].quantile([1/3, 2/3])
                for (_, item), predicted in zip(valid.iterrows(), prediction):
                    band = "economica" if item[TARGET] <= q1 else "intermedia" if item[TARGET] <= q2 else "cara"
                    known = bool(pd.notna(item.get("parish")) or pd.notna(item.get("sector")))
                    oof.append({**dict(zip(KEY, item[KEY])), "fold": fold,
                                "real": float(item[TARGET]), "predicho": float(predicted),
                                "residuo": float(item[TARGET] - predicted),
                                "banda_precio": band, "ubicacion_original_conocida": known})
    return pd.DataFrame(rows), pd.DataFrame(oof)


def summarize_results(rows):
    return rows.groupby("modelo")[["MAE", "RMSE", "R2", "MedAE", "MdAPE_pct",
                                   "tiempo_ajuste_s", "n_caracteristicas"]].agg(["mean", "std"]).round(6)


def build_outputs(output_dir=DEFAULT_OUTPUT):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    master = pd.read_csv(MASTER, dtype={"source": str, "listing_id": str})
    frame, exclusions = clean_houses(master)
    grouped, _, group_summary = build_preventive_groups(frame)
    train, test = build_partition(grouped)
    folds, train_frame = build_folds(grouped, train)
    cv_rows, oof = evaluate_cv(train_frame, folds, E00)
    # E0 se evalúa con los mismos folds y no contiene variables pendientes.
    cv_e0, oof_e0 = evaluate_cv(train_frame, folds, E0)
    cv_rows["experimento"] = "E00"
    cv_e0["experimento"] = "E0"
    results = pd.concat([cv_rows, cv_e0], ignore_index=True)
    grouped.to_csv(output_dir / "dataset_casas_definitivo_v2.csv", index=False, encoding="utf-8")
    pd.DataFrame(exclusions).to_csv(output_dir / "exclusiones_casas_v2.csv", index=False, encoding="utf-8")
    semantic_audit(master).to_csv(output_dir / "auditoria_semantica_superficies_alicuotas_v2.csv",
                                  index=False, encoding="utf-8")
    folds.to_csv(output_dir / "folds_training_v2.csv", index=False, encoding="utf-8")
    partition = {
        "seed": 42, "test_size": .20, "population": len(grouped),
        "training_n": len(train), "test_n": len(test),
        "training_keys": grouped.iloc[train][KEY].to_dict("records"),
        "test_keys": grouped.iloc[test][KEY].to_dict("records"),
        "training_digest": digest_keys(grouped, train), "test_digest": digest_keys(grouped, test),
        "all_keys_groups_digest": digest_keys(
            grouped.sort_values(KEY).reset_index(drop=True), np.arange(len(grouped))),
        "group_overlap": False, "executed_for_model_selection": False,
        "note": "Test queda reservado; solo se evalúa CV dentro de Training.",
    }
    partition["folds"] = folds.groupby("fold").size().astype(int).to_dict()
    (output_dir / "particion_casas_v2.json").write_text(json.dumps(partition, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    results.to_csv(output_dir / "metricas_cv_training_v2.csv", index=False, encoding="utf-8")
    oof.to_csv(output_dir / "predicciones_oof_rf_e00_v2.csv", index=False, encoding="utf-8")
    oof_e0.to_csv(output_dir / "predicciones_oof_rf_e0_v2.csv", index=False, encoding="utf-8")
    manifest = {
        "population": len(grouped), "training": len(train), "test": len(test),
        "groups": group_summary, "exclusions": exclusions,
        "models": ["DummyRegressor(strategy=median)", "RandomForestRegressor"],
        "random_forest": CONFIG, "experiments": {"E00": E00, "E0": E0},
        "summary": json.loads(summarize_results(results).to_json()),
        "test_metrics": None,
        "geographic_sources_authorized": False,
        "geographic_note": "E1-E4 bloqueados; candidatos espaciales no usados.",
        "exploration_note": "Las exploraciones geográficas previas usaron el dataset completo.",
    }
    (output_dir / "entrenamiento_fase_4b.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return grouped, partition, results, oof


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--salida-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    grouped, partition, results, _ = build_outputs(args.salida_dir)
    print(json.dumps({"population": len(grouped), "training": partition["training_n"],
                      "test": partition["test_n"],
                      "models": results["modelo"].value_counts().to_dict()}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
