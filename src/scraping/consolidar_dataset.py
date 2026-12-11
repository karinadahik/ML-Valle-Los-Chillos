"""Consolida Plusvalía e iCasas en el esquema del Master antes de limpiar."""

import json
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd

from .consolidar_plusvalia import (
    COLUMNS, INTERIM, RAW_DIR, ROOT, audit_duplicates, audit_quality, column_coverage, read_source,
)
from .inspeccionar_icasas import PUBLIC_ID


INPUTS = (
    (INTERIM / "plusvalia_consolidado.csv", "Plusvalía", r"[0-9]+"),
    (RAW_DIR / "icasas_raw.csv", "iCasas", PUBLIC_ID),
)
CSV_PATH = INTERIM / "dataset_consolidado.csv"
REPORT_PATH = INTERIM / "dataset_consolidado_registro.json"
EXPECTED_ROWS = 1624
EXPECTED_TYPES = {"casa": 1394, "departamento": 230}


def summarize(frame):
    # Los conteos y la cobertura usan todas las filas del grupo. No
    # deduplicamos ni quitamos observaciones para calcular porcentajes.
    return {
        "filas": len(frame),
        "tipos_de_vivienda": {str(kind): int(count) for kind, count in frame["property_type"].value_counts().items()},
        "cobertura": column_coverage(frame),
    }


def consolidate():
    frames = []
    inputs = []
    sources_by_file = {}
    for path, source, pattern in INPUTS:
        # Se comprueban los tipos anulables y el formato de ID específico
        # del portal sin convertir IDs alfanuméricos ni perder sus letras.
        frame, digest = read_source(path, id_pattern=pattern)
        if not frame["source"].eq(source).all():
            raise ValueError(f"{path.name}: la columna source no coincide con el portal de la entrada.")
        relative_path = path.relative_to(ROOT).as_posix()
        inputs.append({"archivo": relative_path, "source": source, "registros": len(frame), "sha256": digest})
        sources_by_file[relative_path] = source
        # La procedencia se usa solo en el registro; el CSV mantiene las
        # 27 columnas del Master en su orden original.
        frames.append(frame.assign(_archivo=relative_path, _registro=frame.index + 1))

    joined = pd.concat(frames, ignore_index=True)
    data = joined[COLUMNS]
    global_summary = summarize(data)
    by_source = {source: summarize(group) for source, group in data.groupby("source", sort=False)}
    quality = audit_quality(joined)
    # Se aplican las mismas reglas de alertas a los datos unidos. Los
    # umbrales de precio se estiman por tipo de vivienda sobre el total
    # y se desglosan las alertas por fuente sin modificar las filas.
    for source, summary in by_source.items():
        summary["alertas_por_categoria"] = {
            category: sum(sources_by_file[event["archivo"]] == source for event in events)
            for category, events in quality["alertas"].items()
        }
    report = {
        "fecha_ejecucion": datetime.now(ZoneInfo("America/Guayaquil")).isoformat(timespec="seconds"),
        "archivos": inputs,
        "dimensiones": list(data.shape),
        "columnas": list(data.columns),
        "tipos": {name: str(dtype) for name, dtype in data.dtypes.items()},
        "global": global_summary,
        "por_portal": by_source,
        "duplicados": audit_duplicates(joined),
        "calidad": quality,
        # Los conteos esperados son una comprobación informativa. Una
        # discrepancia aparece en el registro sin ajustar los resultados.
        "verificacion_esperados": {
            "filas": EXPECTED_ROWS,
            "columnas": len(COLUMNS),
            "tipos_de_vivienda": EXPECTED_TYPES,
            "coincide": data.shape == (EXPECTED_ROWS, len(COLUMNS))
            and global_summary["tipos_de_vivienda"] == EXPECTED_TYPES,
        },
    }
    return data, report


def main():
    try:
        data, report = consolidate()
    except (OSError, ValueError) as error:
        print(f"Consolidación detenida. {error}")
        return 1
    # Los grupos repetidos y las alertas son diagnósticos. Todas las filas
    # válidas por esquema permanecen en la salida de esta fase.
    data.to_csv(CSV_PATH, index=False, encoding="utf-8")
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Dimensiones: {len(data)} filas, {len(data.columns)} columnas.")
    print(f"Viviendas: {report['global']['tipos_de_vivienda']}")
    print(f"Coincide con los conteos esperados: {report['verificacion_esperados']['coincide']}")
    duplicates = report["duplicados"]
    print(f"IDs repetidos por portal: {duplicates['ids_repetidos']}; copias exactas: {duplicates['copias_exactas_adicionales']}; conflictos: {len(duplicates['grupos_con_conflicto'])}.")
    print(f"Alertas: {report['calidad']['conteo_por_categoria']}")
    print(f"CSV: {CSV_PATH.relative_to(ROOT)} | Registro: {REPORT_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
