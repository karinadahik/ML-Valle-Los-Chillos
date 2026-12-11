"""Consolida los diez CSV completos de Plusvalía antes de la limpieza."""

import hashlib
import io
import json
from datetime import datetime
from math import isfinite
from zoneinfo import ZoneInfo

import pandas as pd

from .extraer_plusvalia import COLUMNS, FLOATS, INTS, PARISHES, RAW_DIR, ROOT, SECTORS


INPUT_NAMES = (
    "plusvalia_raw.csv",
    "plusvalia_conocoto_raw.csv",
    "plusvalia_sangolqui_raw.csv",
    "plusvalia_alangasi_raw.csv",
    "plusvalia_amaguana_raw.csv",
    "plusvalia_armenia_raw.csv",
    "plusvalia_fajardo_raw.csv",
    "plusvalia_la_merced_raw.csv",
    "plusvalia_ruminahui_raw.csv",
    "plusvalia_san_rafael_raw.csv",
)
DTYPES = {
    column: "Float64" if column in FLOATS else "Int64" if column in INTS else "string"
    for column in COLUMNS
}
EXPECTED_ROWS = 953
EXPECTED_TYPES = {"casa": 821, "departamento": 132}
KEY = ["source", "listing_id"]
INTERIM = ROOT / "data" / "interim"
CSV_PATH = INTERIM / "plusvalia_consolidado.csv"
REPORT_PATH = INTERIM / "plusvalia_consolidado_registro.json"


def read_source(path, *, id_pattern=r"[0-9]+"):
    # Un CSV no conserva tipos. Se lee como texto y luego se aplica el
    # esquema del extractor; así se preservan los dígitos del identificador
    # y los literales de texto, y solo la celda vacía representa un nulo.
    data = path.read_bytes()
    frame = pd.read_csv(io.BytesIO(data), dtype="string", keep_default_na=False, na_values=[""])
    if list(frame.columns) != COLUMNS:
        raise ValueError(f"{path.name}: se requieren las 27 columnas en el orden oficial.")
    for column, dtype in DTYPES.items():
        try:
            frame[column] = frame[column].astype(dtype)
        except (ValueError, TypeError, OverflowError) as error:
            raise ValueError(f"{path.name}: la columna {column} no es compatible con {dtype}.") from error
    valid_id = frame["listing_id"].str.fullmatch(id_pattern, na=False)
    valid_source = frame["source"].str.strip().fillna("").ne("")
    if not (valid_id & valid_source).all():
        bad_rows = (frame.index[~(valid_id & valid_source)] + 1).tolist()
        raise ValueError(f"{path.name}: source o listing_id inválidos en los registros {bad_rows}.")
    return frame, hashlib.sha256(data).hexdigest()


def references(frame, index):
    # El número es ordinal dentro del CSV, sin contar el encabezado.
    # Esto sigue siendo verificable si una descripción ocupa varias líneas.
    return {
        "archivo": frame.at[index, "_archivo"],
        "registro": int(frame.at[index, "_registro"]),
    }


def audit_duplicates(frame):
    # Se separan copias de las 27 columnas y grupos con el mismo ID que
    # difieren en algún campo. Un grupo puede contener ambos casos.
    # Todas sus filas quedan en el consolidado para revisar en limpieza.
    repeated = frame.loc[frame.duplicated(KEY, keep=False)]
    exact_groups = []
    conflicts = []
    for (source, identifier), group in repeated.groupby(KEY, sort=False):
        exact = group.loc[group.duplicated(COLUMNS, keep=False)]
        base = {"source": source, "listing_id": identifier}
        if not exact.empty:
            exact_groups.append({
                **base,
                "copias_adicionales": int(exact.duplicated(COLUMNS).sum()),
                "registros": [references(frame, index) for index in exact.index],
            })
        distinct = group.drop_duplicates(COLUMNS)
        if len(distinct) > 1:
            conflicts.append({
                **base,
                "columnas_en_conflicto": distinct[COLUMNS].nunique(dropna=False).loc[lambda n: n > 1].index.tolist(),
                "registros": [references(frame, index) for index in group.index],
            })
    return {
        "ids_repetidos": int(len(repeated[KEY].drop_duplicates())),
        "filas_con_id_repetido": len(repeated),
        "copias_exactas_adicionales": sum(item["copias_adicionales"] for item in exact_groups),
        "grupos_con_copias_exactas": exact_groups,
        "grupos_con_conflicto": conflicts,
    }


def price_limits(frame):
    # Cercas exteriores de Tukey por tipo de vivienda. Evitan seleccionar
    # un precio máximo arbitrario y sirven solo como alerta descriptiva.
    limits = {}
    for kind, group in frame.groupby("property_type", sort=False):
        prices = group["price_usd"].dropna()
        prices = prices[prices.gt(0) & prices.map(isfinite)]
        if len(prices) < 4:
            continue
        q1, q3 = prices.quantile([0.25, 0.75])
        spread = q3 - q1
        if spread > 0:
            limits[kind] = {
                "inferior": float(max(0, q1 - 3 * spread)),
                "superior": float(q3 + 3 * spread),
                "registros_de_referencia": len(prices),
            }
    return limits


def audit_quality(frame):
    limits = price_limits(frame)
    alerts = {category: [] for category in ("precios", "superficies", "alicuotas", "ubicaciones")}

    def flag(category, mask, column, reason, related=None):
        # Se guarda el campo relevante y la procedencia, sin duplicar
        # títulos ni descripciones en el registro de calidad.
        for index in frame.index[mask.fillna(False)]:
            candidates = [column] if related is None else [column, related]
            observed = {}
            for field in candidates:
                value = frame.at[index, field]
                if pd.isna(value):
                    observed[field] = None
                elif DTYPES[field] == "Float64":
                    observed[field] = float(value) if isfinite(value) else str(value)
                else:
                    observed[field] = str(value)
            alerts[category].append({
                **references(frame, index),
                "listing_id": frame.at[index, "listing_id"],
                "motivo": reason,
                "valores": observed,
            })

    price = frame["price_usd"]
    flag("precios", price.isna(), "price_usd", "precio_ausente")
    flag("precios", price.notna() & (price.le(0) | price.isin([float("inf"), -float("inf")])),
         "price_usd", "precio_no_positivo_o_no_finito")
    for kind, bounds in limits.items():
        outside = price.gt(bounds["superior"]) | price.lt(bounds["inferior"])
        flag("precios", frame["property_type"].eq(kind) & price.gt(0) & outside
             & ~price.isin([float("inf"), -float("inf")]), "price_usd", "fuera_de_cercas_de_tukey", "property_type")

    total = frame["total_m2"]
    for column in ("total_m2", "construction_m2", "land_m2", "unspecified_area_m2"):
        area = frame[column]
        invalid = area.le(0) | area.isin([float("inf"), -float("inf")])
        flag("superficies", area.notna() & invalid, column, "area_no_positiva_o_no_finita")
        # No se compara el terreno con el área cubierta: una vivienda
        # de varios pisos puede tener más área cubierta que suelo.
        if column in ("construction_m2", "land_m2"):
            flag("superficies", area.gt(total) & ~invalid & total.gt(0),
                 column, "supera_superficie_total", "total_m2")

    fee = frame["hoa_fee_usd"]
    flag("alicuotas", fee.eq(0), "hoa_fee_usd", "cero_publicado_significado_pendiente")
    flag("alicuotas", fee.lt(0) | fee.isin([float("inf"), -float("inf")]),
         "hoa_fee_usd", "alicuota_negativa_o_no_finita")
    flag("alicuotas", fee.ge(price) & fee.gt(0) & price.gt(0)
         & ~fee.isin([float("inf"), -float("inf")]), "hoa_fee_usd", "alicuota_iguala_o_supera_precio", "price_usd")

    location = frame["location"]
    sector = frame["sector"]
    parish = frame["parish"]
    flag("ubicaciones", location.isna(), "location", "ubicacion_ausente")
    flag("ubicaciones", location.str.casefold().eq("los chillos") & sector.isna() & parish.isna(),
         "location", "zona_general_sin_sector_ni_parroquia")
    flag("ubicaciones", parish.notna() & ~parish.isin(PARISHES), "parish", "parroquia_fuera_del_catalogo")
    flag("ubicaciones", sector.notna() & ~sector.isin(SECTORS), "sector", "sector_fuera_del_catalogo")
    # La ubicación consolidada sigue la prioridad del extractor: sector,
    # parroquia o zona general. Una diferencia se registra para revisión.
    flag("ubicaciones", sector.notna() & location.notna() & location.ne(sector),
         "location", "ubicacion_difiere_del_sector", "sector")
    flag("ubicaciones", sector.isna() & parish.notna() & location.notna() & location.ne(parish),
         "location", "ubicacion_difiere_de_la_parroquia", "parish")
    return {
        "umbrales_precio_usd_por_tipo": limits,
        "conteo_por_categoria": {kind: len(events) for kind, events in alerts.items()},
        "alertas": alerts,
    }


def column_coverage(frame):
    # El denominador es el grupo completo: una celda nula cuenta como
    # faltante, mientras que un cero explícito sigue siendo un valor.
    return {
        column: {
            "presentes": int(frame[column].count()),
            "faltantes": int(frame[column].isna().sum()),
            "porcentaje": round(100 * int(frame[column].count()) / len(frame), 2) if len(frame) else None,
        }
        for column in COLUMNS
    }


def consolidate():
    frames = []
    files = []
    # Lista cerrada de entradas completas. Los pilotos y los registros
    # JSON se mantienen fuera de la operación.
    for name in INPUT_NAMES:
        frame, digest = read_source(RAW_DIR / name)
        files.append({"archivo": name, "registros": len(frame), "sha256": digest})
        frames.append(frame.assign(_archivo=name, _registro=frame.index + 1))
    joined = pd.concat(frames, ignore_index=True)
    data = joined[COLUMNS]
    types = {name: int(count) for name, count in data["property_type"].value_counts(dropna=False).items()
             if pd.notna(name)}
    report = {
        "fecha_ejecucion": datetime.now(ZoneInfo("America/Guayaquil")).isoformat(timespec="seconds"),
        "archivos": files,
        "dimensiones": list(data.shape),
        "columnas": list(data.columns),
        "tipos": {name: str(dtype) for name, dtype in data.dtypes.items()},
        "tipos_de_vivienda": types,
        "verificacion_esperados": {
            "filas": EXPECTED_ROWS,
            "columnas": len(COLUMNS),
            "tipos_de_vivienda": EXPECTED_TYPES,
            "coincide": data.shape == (EXPECTED_ROWS, len(COLUMNS)) and types == EXPECTED_TYPES,
        },
        "cobertura": column_coverage(data),
        "duplicados": audit_duplicates(joined),
        "calidad": audit_quality(joined),
    }
    return data, report


def main():
    # Se validan las diez fuentes antes de escribir; las únicas salidas
    # están en interim. Las alertas y los duplicados no cambian ninguna fila.
    try:
        data, report = consolidate()
    except (OSError, ValueError) as error:
        print(f"Consolidación detenida. {error}")
        return 1
    data.to_csv(CSV_PATH, index=False, encoding="utf-8")
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Dimensiones: {len(data)} filas, {len(data.columns)} columnas.")
    print(f"Tipos de vivienda: {report['tipos_de_vivienda']}")
    print(f"Coincide con los conteos esperados: {report['verificacion_esperados']['coincide']}")
    duplicates = report["duplicados"]
    print(f"IDs repetidos: {duplicates['ids_repetidos']}; copias exactas: {duplicates['copias_exactas_adicionales']}; conflictos: {len(duplicates['grupos_con_conflicto'])}.")
    print(f"Alertas: {report['calidad']['conteo_por_categoria']}")
    print(f"CSV: {CSV_PATH.relative_to(ROOT)} | Registro: {REPORT_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
