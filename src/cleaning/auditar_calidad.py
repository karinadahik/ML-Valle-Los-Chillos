"""Auditoría de calidad reproducible, sin editar los datos de entrada."""

import json
from collections import Counter, defaultdict
from datetime import date
from math import isclose, isfinite
from urllib.parse import urlsplit

import pandas as pd

from ..geolocation.auditar_geocodificacion import audit_html
from ..geolocation.cerrar_normalizacion import OUTPUT as INPUT, TRACE
from ..geolocation.normalizar_ubicaciones import EDITABLE, INTERIM, ROOT, load_catalog
from ..scraping.consolidar_plusvalia import (
    DTYPES, audit_duplicates, audit_quality, column_coverage, read_source,
)
from ..scraping.extraer_plusvalia import AREAS, COUNTS, extract_listing, safe_number, sale_price
from ..scraping.inspeccionar_icasas import PUBLIC_ID, evidence_values

REPORT = INTERIM / "auditoria_calidad_registro.json"
NUMERIC = [field for field, dtype in DTYPES.items() if dtype != "string"]
BINARY = {"private_community", "security", "garden"}
POSITIVE = {"price_usd", "construction_m2", "land_m2", "total_m2", "unspecified_area_m2"}


def statistics(frame):
    # Se estiman cercas exteriores por tipo de vivienda. El IQR nulo o
    # un grupo pequeño no permite definir una cerca útil.
    result = {}
    for kind, group in frame.groupby("property_type", dropna=False):
        fields = {}
        for field in NUMERIC:
            data = group[field].dropna()
            data = data[data.map(isfinite)]
            if data.empty:
                fields[field] = {"n": 0, "faltantes": int(group[field].isna().sum())}
                continue
            q = data.quantile([.01, .25, .5, .75, .99])
            iqr = float(q[.75] - q[.25])
            fields[field] = {
                "n": len(data), "faltantes": int(group[field].isna().sum()),
                "min": float(data.min()), "max": float(data.max()), "media": float(data.mean()),
                "p01": float(q[.01]), "p25": float(q[.25]), "p50": float(q[.5]),
                "p75": float(q[.75]), "p99": float(q[.99]), "iqr": iqr,
                "cerca_exterior": [float(q[.25] - 3 * iqr), float(q[.75] + 3 * iqr)]
                if len(data) >= 4 and iqr > 0 and field not in BINARY and field != "price_usd" else None,
            }
        result[str(kind)] = fields
    return result


def invalid_number(field, value):
    return (not isfinite(value) or value < 0 or (field in POSITIVE and value == 0)
            or (field in BINARY and value not in (0, 1)))


def text_findings(row):
    # Las categorías libres se auditan por presencia. Los campos con
    # contrato explícito se validan sin copiar texto personal al informe.
    if pd.isna(row.property_type) or row.property_type not in {"casa", "departamento"}:
        yield "property_type", "tipo_fuera_del_esquema"
    if pd.notna(row.extraction_date):
        try:
            if date.fromisoformat(row.extraction_date).isoformat() != row.extraction_date:
                yield "extraction_date", "formato_fecha_invalido"
        except ValueError:
            yield "extraction_date", "formato_fecha_invalido"
    if pd.notna(row.url):
        try:
            parts = urlsplit(row.url)
            host = "plusvalia.com" if row.source == "Plusvalía" else "icasas.ec"
            if (parts.scheme != "https" or parts.netloc not in {host, f"www.{host}"}
                or parts.query or parts.fragment or row.listing_id not in parts.path):
                yield "url", "ruta_o_identificador_no_verificado"
        except ValueError:
            yield "url", "ruta_o_identificador_no_verificado"


def html_plusvalia(card, posting, *_):
    # Solo se devuelven medidas, con origen estructurado o reconstruido.
    # El texto libre y los demás campos nunca se incluyen en la salida.
    features = posting.get("mainFeatures") or {}
    expenses = posting.get("expenses") or {}
    direct = {"price_usd": sale_price(posting)[0],
              "hoa_fee_usd": safe_number(expenses.get("amount")) if expenses.get("currency") == "USD" else None}
    for field, code in AREAS.items():
        entry = features.get(code) or {}
        if entry.get("measure") == "m²":
            direct[field] = safe_number(entry.get("value"))
    for field, code in COUNTS.items():
        direct[field] = safe_number((features.get(code) or {}).get("value"), integer=True)
    row, _ = extract_listing(str(posting["postingId"]), card, posting, "")
    return set(), {(field, value, method) for method, values in (
        ("campo_estructurado", direct), ("regla_de_extraccion", row or {}),
    ) for field, value in values.items() if field in NUMERIC and value is not None and isfinite(value)}


def html_icasas(card, listing, *_):
    values = evidence_values(card, listing, listing["item_id"])
    direct = {"price_usd", "construction_m2", "bedrooms", "bathrooms"}
    return set(), {(field, value, "campo_estructurado" if field in direct else "regla_de_extraccion")
                   for field in NUMERIC if (value := values[field]) is not None and isfinite(value)}


def assess_alert(reason, field, current, signals, related_ok=False):
    # Una discrepancia estructurada inequívoca permite proponer una
    # corrección. Un dato reproducido por reglas de texto amerita revisar.
    direct = sorted({value for key, value, method in signals if key == field and method == "campo_estructurado"})
    reconstructed = sorted({value for key, value, method in signals if key == field and method == "regla_de_extraccion"})
    confirmed = len(direct) == 1 and isclose(current, direct[0], rel_tol=1e-9)
    correction = len(direct) == 1 and not confirmed and not invalid_number(field, direct[0])
    if correction:
        status, action = "posible_error_extraccion", "corregir_con_evidencia"
    elif reason == "dominio_invalido":
        status, action = "valor_invalido", "convertir_a_nulo" if confirmed else "revisar"
    elif field == "price_usd" and 0 < current <= 1 and confirmed:
        status, action = "precio_nominal_publicado", "revisar"
    elif reason in {"fuera_de_cercas_de_tukey", "extremo_iqr"} and confirmed:
        status, action = "extremo_publicado_plausible", "conservar"
    elif reason in {"supera_superficie_total", "alicuota_iguala_o_supera_precio"} and confirmed and related_ok:
        status, action = "inconsistencia_en_fuente", "revisar"
    elif reason == "cero_publicado_significado_pendiente" and confirmed:
        status, action = "cero_publicado", "revisar"
    else:
        status, action = "evidencia_insuficiente", "revisar"
    return {"clasificacion": status, "accion": action, "html_estructurado": direct,
            "html_reconstruido": reconstructed, "valor_propuesto": direct[0] if correction else None}


def main():
    frame, digest = read_source(INPUT, id_pattern=r"[0-9a-fA-F-]+")
    trace = json.loads(TRACE.read_text(encoding="utf-8"))
    frames = list(frame.itertuples(index=False))
    keys = [(row.source, row.listing_id) for row in frames]
    if frame.shape != (1624, 27) or len(set(keys)) != len(keys):
        raise ValueError("Dimensiones o claves no coinciden con el cierre.")
    geo = {(r["source"], r["listing_id"]): r for r in trace["registros"]}
    if list(geo) != keys or len(geo) != len(trace["registros"]):
        raise ValueError("La trazabilidad geográfica no coincide con las claves del CSV.")
    stats = statistics(frame)
    alerts = defaultdict(list)
    by_key = dict(zip(keys, frames, strict=True))
    indexed = frame.assign(_archivo=INPUT.name, _registro=frame.index + 1)
    base = audit_quality(indexed)
    for category, events in base["alertas"].items():
        if category == "ubicaciones":
            continue
        for event in events:
            key = keys[event["registro"] - 1]
            fields = list(event["valores"])
            if pd.notna(getattr(by_key[key], fields[0])):
                alerts[key].append((fields[0], event["motivo"], fields[1] if len(fields) > 1 and fields[1] in NUMERIC else None))
    for key, row in by_key.items():
        source, identifier = key
        if not ((source == "Plusvalía" and identifier.isascii() and identifier.isdecimal()) or
                (source == "iCasas" and PUBLIC_ID.fullmatch(identifier))):
            raise ValueError("Identificador incompatible con el portal.")
        if any((None if pd.isna(getattr(row, field)) else getattr(row, field)) != geo[key]["despues"][field]
               for field in EDITABLE):
            raise ValueError("Un valor geográfico no coincide con la trazabilidad.")
        for field in NUMERIC:
            value = getattr(row, field)
            if pd.isna(value):
                continue
            if invalid_number(field, value):
                alerts[key].append((field, "dominio_invalido", None))
            elif field == "price_usd" and value <= 1:
                alerts[key].append((field, "precio_nominal", None))
            elif (bounds := stats[str(row.property_type)][field].get("cerca_exterior")) and not bounds[0] <= value <= bounds[1]:
                alerts[key].append((field, "extremo_iqr", None))

    html, inventory, _, errors = audit_html({key: {"registradas": set()} for key, items in alerts.items() if items},
                                            load_catalog(), inspectors=(html_plusvalia, html_icasas))
    records = []
    for key, row in by_key.items():
        findings = []
        signals = html.get(key, {}).get("senales", set())
        for field, reason, related in sorted(set(alerts[key])):
            current = getattr(row, field)
            related_ok = related is not None and any(
                c == related and method == "campo_estructurado" and pd.notna(getattr(row, related))
                and isclose(value, getattr(row, related), rel_tol=1e-9) for c, value, method in signals
            )
            findings.append({"campo": field, "motivo": reason,
                             "valor": float(current) if isfinite(current) else str(current),
                             **assess_alert(reason, field, current, signals, related_ok)})
        state = geo[key]["estado"]
        findings.extend({"campo": field, "motivo": reason, "clasificacion": "inconsistencia_de_formato",
                         "accion": "revisar"} for field, reason in text_findings(row))
        if state != "confirmada_en_catalogo_del_ambito":
            findings.append({"campo": "location", "motivo": state, "clasificacion": "ambito_no_verificado",
                             "accion": "revisar", "campos_contradictorios": geo[key]["campos_contradictorios"]})
        # Los faltantes se reportan por variable y anuncio. Se conservan
        # nulos hasta contar con evidencia, sin confundir cero con ausencia.
        records.append({"source": key[0], "listing_id": key[1], "estado_geografico": state,
                        "faltantes_conservar_nulo": [field for field in DTYPES if pd.isna(getattr(row, field))],
                        "hallazgos": findings})
    all_findings = [f for row in records for f in row["hallazgos"]]
    report = {
        "modo": "diagnostico", "entrada": INPUT.relative_to(ROOT).as_posix(), "sha256": digest,
        "dimensiones": list(frame.shape), "tipos": dict(frame.dtypes.astype(str)), "duplicados": audit_duplicates(indexed),
        "cobertura": column_coverage(frame), "estadisticas_por_tipo": stats,
        "umbrales_precio_por_tipo": base["umbrales_precio_usd_por_tipo"],
        "geografia": dict(Counter(r["estado_geografico"] for r in records)),
        "html_leidos": len(inventory), "anuncios_con_alertas_cruzados": len(html), "errores_html": errors,
        "clasificaciones": dict(Counter(f["clasificacion"] for f in all_findings)),
        "acciones": dict(Counter(f["accion"] for f in all_findings)), "registros": records,
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("dimensiones", "geografia", "html_leidos", "anuncios_con_alertas_cruzados",
                                            "errores_html", "clasificaciones", "acciones")}, ensure_ascii=False))
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
