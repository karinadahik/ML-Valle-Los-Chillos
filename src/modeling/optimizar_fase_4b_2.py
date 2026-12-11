"""Optimización controlada de Random Forest sobre CV congelada de Training."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import time
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
from sklearn.inspection import permutation_importance
from sklearn.model_selection import ParameterSampler
from sklearn.compose import TransformedTargetRegressor

from .entrenar_fase_4b import (
    CONFIG, DEFAULT_OUTPUT, E00, E0, KEY, TARGET, build_folds, build_partition,
    clean_houses, make_model, metrics,
)
from ..cleaning.construir_dataset_maestro_v2 import ROOT

INPUT_DIR = ROOT / "data" / "interim" / "fase_4b"
OUTPUT_DIR = ROOT / "data" / "interim" / "fase_4b_2"
DATASET = INPUT_DIR / "dataset_casas_definitivo_v2.csv"
PARTITION = INPUT_DIR / "particion_casas_v2.json"
FOLDS = INPUT_DIR / "folds_training_v2.csv"
BASELINE_METRICS = INPUT_DIR / "metricas_cv_training_v2.csv"
SEARCH_SIZE = 40
LOG_SIZE = 10
SEARCH_SPACE = {
    "modelo__n_estimators": [200, 300, 500],
    "modelo__max_depth": [5, 10, 15, 25, None],
    "modelo__min_samples_split": [2, 5, 10, 20],
    "modelo__min_samples_leaf": [1, 2, 4, 8],
    "modelo__max_features": ["sqrt", 0.5, 0.75, 1.0],
    "modelo__max_samples": [0.7, 0.85, None],
}


def sha_keys(frame, indices):
    packet = json.dumps(frame.iloc[list(indices)][KEY + ["grupo_preventivo_v2"]]
                        .astype(str).values.tolist(), ensure_ascii=False,
                        separators=(",", ":")).encode()
    return hashlib.sha256(packet).hexdigest()


def load_frozen():
    frame = pd.read_csv(DATASET, dtype={"source": str, "listing_id": str})
    partition = json.loads(PARTITION.read_text(encoding="utf-8"))
    folds = pd.read_csv(FOLDS, dtype={"source": str, "listing_id": str,
                                      "grupo_preventivo_v2": str})
    if len(frame) != partition["population"] or frame.duplicated(KEY).any():
        raise ValueError("Dataset congelado inválido.")
    train_keys = {tuple(row.values()) for row in partition["training_keys"]}
    test_keys = {tuple(row.values()) for row in partition["test_keys"]}
    all_keys = set(map(tuple, frame[KEY].astype(str).to_records(index=False).tolist()))
    if train_keys & test_keys or train_keys | test_keys != all_keys:
        raise ValueError("Las claves de Training/Test no cubren la población sin intersección.")
    actual_train = [i for i, key in enumerate(map(tuple, frame[KEY].astype(str).to_records(index=False).tolist()))
                    if key in train_keys]
    actual_test = [i for i, key in enumerate(map(tuple, frame[KEY].astype(str).to_records(index=False).tolist()))
                   if key in test_keys]
    if sha_keys(frame, actual_train) != partition["training_digest"] or sha_keys(frame, actual_test) != partition["test_digest"]:
        raise ValueError("Las huellas congeladas no coinciden.")
    # Se conserva el orden original del dataset congelado: también forma
    # parte de la reproducibilidad del muestreo interno de Random Forest.
    train = frame.iloc[actual_train].copy()
    test = frame.iloc[actual_test].copy()
    if set(map(tuple, folds[KEY].values)) != train_keys or len(folds) != len(train_keys):
        raise ValueError("Los folds no cubren exactamente Training.")
    return frame, train, test, partition, folds


def frozen_splits(train, folds):
    fold_map = {(str(row["source"]), str(row["listing_id"])): int(row["fold"])
                for row in folds.to_dict("records")}
    splits = []
    for fold in range(1, 6):
        valid = np.array([i for i, row in enumerate(train.to_dict("records"))
                          if fold_map[(str(row["source"]), str(row["listing_id"]))] == fold])
        fit = np.array([i for i in range(len(train)) if i not in set(valid)])
        if set(train.iloc[fit]["grupo_preventivo_v2"]) & set(train.iloc[valid]["grupo_preventivo_v2"]):
            raise ValueError("Fuga de grupos en folds congelados.")
        splits.append((fit, valid))
    return splits


def estimator(kind, columns, params, log_target=False):
    model = make_model("RandomForest", columns)
    model.set_params(**params)
    if log_target:
        return TransformedTargetRegressor(regressor=model, func=np.log1p, inverse_func=np.expm1)
    return model


def evaluate_config(train, splits, columns, params, *, log_target=False,
                    collect_oof=False, collect_train=False):
    records, oof = [], []
    for fold, (fit, valid) in enumerate(splits, start=1):
        model = estimator("RandomForest", columns, params, log_target=log_target)
        start = time.perf_counter()
        model.fit(train.iloc[fit][columns], train.iloc[fit][TARGET])
        elapsed = time.perf_counter() - start
        pred_valid = model.predict(train.iloc[valid][columns])
        valid_metrics = metrics(train.iloc[valid][TARGET].to_numpy(), pred_valid)
        train_metrics = metrics(train.iloc[fit][TARGET].to_numpy(),
                                model.predict(train.iloc[fit][columns]))
        records.append({"fold": fold, "tiempo_ajuste_s": elapsed,
                        "n_caracteristicas": len(model.regressor_.named_steps["preprocesamiento"].get_feature_names_out())
                        if log_target else len(model.named_steps["preprocesamiento"].get_feature_names_out()),
                        **{f"valid_{k}": v for k, v in valid_metrics.items()},
                        **{f"train_{k}": v for k, v in train_metrics.items()}})
        if collect_oof:
            for index, prediction in zip(valid, pred_valid):
                row = train.iloc[index]
                oof.append({**dict(zip(KEY, row[KEY])), "fold": fold,
                            "real": float(row[TARGET]), "predicho": float(prediction),
                            "residuo": float(row[TARGET] - prediction)})
    summary = pd.DataFrame(records)
    return summary, pd.DataFrame(oof)


def parameter_rows():
    return list(ParameterSampler(SEARCH_SPACE, n_iter=SEARCH_SIZE, random_state=42))


def select_best(summary):
    return summary.groupby("config_id")["valid_MAE"].mean().sort_values().index[0]


def global_metrics(oof):
    return metrics(oof["real"].to_numpy(), oof["predicho"].to_numpy())


def error_bands(oof, train):
    cuts = train[TARGET].quantile([1/3, 2/3]).to_numpy()
    values = oof.copy()
    values["banda"] = np.select([values.real <= cuts[0], values.real <= cuts[1]],
                                ["economica", "intermedia"], default="cara")
    return values.groupby("banda").apply(
        lambda group: pd.Series({"n": len(group),
                                 "MAE": np.abs(group.real - group.predicho).mean(),
                                 "sesgo": (group.real - group.predicho).mean()}),
        include_groups=False).reset_index()


def permutation_summary(train, splits, columns, params, log_target=False):
    rows = []
    for fold, (_, valid) in enumerate(splits, start=1):
        fit = np.array([i for i in range(len(train)) if i not in set(valid)])
        model = estimator("RandomForest", columns, params, log_target=log_target)
        model.fit(train.iloc[fit][columns], train.iloc[fit][TARGET])
        result = permutation_importance(model, train.iloc[valid][columns],
                                        train.iloc[valid][TARGET], scoring="neg_mean_absolute_error",
                                        n_repeats=5, random_state=42, n_jobs=1)
        for column, mean, std in zip(columns, result.importances_mean, result.importances_std):
            rows.append({"fold": fold, "variable": column,
                         "incremento_mae_usd": float(mean), "sd_permutacion": float(std)})
    summary = pd.DataFrame(rows).groupby("variable")[["incremento_mae_usd", "sd_permutacion"]].agg(["mean", "std"])
    summary.columns = [f"{field}_{stat}" for field, stat in summary.columns]
    return summary.reset_index()


def build_outputs(output_dir=OUTPUT_DIR):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    frame, train, test, partition, folds = load_frozen()
    splits = frozen_splits(train, folds)
    configs = parameter_rows()
    rows, best_oof = [], {}
    for experiment, columns in (("E00", E00), ("E0", E0)):
        for config_id, params in enumerate(configs):
            summary, _ = evaluate_config(train, splits, columns, params)
            for record in summary.to_dict("records"):
                rows.append({"experimento": experiment, "transformacion": "lineal",
                             "config_id": config_id, **params, **record})
        subset = [configs[i] for i in range(0, SEARCH_SIZE, SEARCH_SIZE // LOG_SIZE)]
        for log_id, params in enumerate(subset):
            summary, _ = evaluate_config(train, splits, columns, params, log_target=True)
            for record in summary.to_dict("records"):
                rows.append({"experimento": experiment, "transformacion": "log1p",
                             "config_id": log_id, **params, **record})
    search = pd.DataFrame(rows)
    best = search.groupby(["experimento", "transformacion", "config_id"])["valid_MAE"].mean().reset_index()
    selected = best.sort_values("valid_MAE").groupby(["experimento", "transformacion"], as_index=False).first()
    selected.to_csv(output_dir / "mejores_configuraciones_fase_4b_2.csv", index=False)
    search.to_csv(output_dir / "metricas_busqueda_fase_4b_2.csv", index=False)
    for _, winner in selected.iterrows():
        exp, transform, config_id = winner.experimento, winner.transformacion, int(winner.config_id)
        columns = E00 if exp == "E00" else E0
        params = configs[config_id] if transform == "lineal" else configs[config_id * (SEARCH_SIZE // LOG_SIZE)]
        summary, oof = evaluate_config(train, splits, columns, params,
                                        log_target=transform == "log1p", collect_oof=True,
                                        collect_train=True)
        summary["experimento"], summary["transformacion"] = exp, transform
        summary.to_csv(output_dir / f"metricas_ganador_{exp}_{transform}.csv", index=False)
        oof["experimento"], oof["transformacion"] = exp, transform
        best_oof[(exp, transform)] = oof
        oof.to_csv(output_dir / f"predicciones_oof_ganador_{exp}_{transform}.csv", index=False)
    all_oof = pd.concat(best_oof.values(), ignore_index=True)
    all_oof.to_csv(output_dir / "predicciones_oof_ganadores_fase_4b_2.csv", index=False)
    importance = []
    for _, winner in selected[selected.transformacion == "lineal"].iterrows():
        exp, config_id = winner.experimento, int(winner.config_id)
        columns = E00 if exp == "E00" else E0
        importance.append(permutation_summary(train, splits, columns, configs[config_id]).assign(experimento=exp))
    pd.concat(importance, ignore_index=True).to_csv(output_dir / "importancia_permutacion_fase_4b_2.csv", index=False)
    summary_payload = {}
    for key, oof in best_oof.items():
        summary_payload[f"{key[0]}_{key[1]}"] = {"global_oof": global_metrics(oof),
                                                  "por_banda": error_bands(oof, train).to_dict("records")}
    manifest = {
        "seed": 42, "search_size": SEARCH_SIZE, "log_size": LOG_SIZE,
        "population": len(frame), "training": len(train), "test": len(test),
        "partition_digests": {"training": partition["training_digest"], "test": partition["test_digest"]},
        "search_space": SEARCH_SPACE, "best": selected.to_dict("records"),
        "summary_oof": summary_payload, "test_evaluated": False,
        "versions": {"python": platform.python_version(), "pandas": pd.__version__,
                     "numpy": np.__version__, "scikit_learn": sklearn.__version__},
        "note": "Las exploraciones geográficas previas usaron el dataset completo; no es una evaluación externa independiente.",
    }
    (output_dir / "optimización_fase_4b_2.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    return search, selected, summary_payload


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--salida-dir", type=Path, default=OUTPUT_DIR)
    args = parser.parse_args(argv)
    search, selected, _ = build_outputs(args.salida_dir)
    print(json.dumps({"configuraciones_evaluadas": len(search[["experimento", "transformacion", "config_id"]].drop_duplicates()),
                      "mejores": selected.to_dict("records")}, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
