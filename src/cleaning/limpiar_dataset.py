"""Limpieza diagnósticamente trazable, con partición exclusiva por anuncio."""

import json
import re
from collections import Counter, defaultdict
from hashlib import sha256
from math import isfinite

import pandas as pd

from ..geolocation.auditar_geocodificacion import audit_html
from ..geolocation.cerrar_normalizacion import TRACE
from ..geolocation.normalizar_ubicaciones import INTERIM, ROOT, load_catalog, normalized, structured_name
from ..geolocation.validar_territorio import icasas_evidence, plusvalia_evidence
from ..scraping.consolidar_plusvalia import column_coverage, read_source
from ..scraping.inspeccionar_icasas import node_text
from .auditar_calidad import INPUT, REPORT


KEY = ["source", "listing_id"]
OUTPUTS = {
    "limpio": "dataset_limpio.csv",
    "pendiente": "dataset_pendiente_revision.csv",
    "excluido": "dataset_excluido.csv",
}
LOG = INTERIM / "limpieza_registro.json"
SPECIAL = ("Plusvalía", "145012420")
OUTSIDE = {"guayaquil", "cuenca", "manta"}
BROAD = {"los chillos", "valle de los chillos", "ruminahui"}
NO_FEE = re.compile(r"\b(?:sin\s+(?:pago\s+de\s+)?alicuotas?|no\s+(?:se\s+)?pag[ae]\s+alicuotas?|"
                    r"no\s+(?:tiene|cobra)\s+alicuotas?|exent[oa]\s+de\s+alicuotas?)\b")
PAID_FEE = re.compile(r"\balicuotas?\s*(?:mensual\s*)?[:=]?\s*(?:de\s+)?(?:usd\s*|\$\s*)?[1-9]\d*\b")
NORTH = re.compile(r"\b(?:norte de quito|quito norte)\b")


def text_flags(*values):
    # Solo se conservan indicadores, sin exportar las frases auditadas.
    flags = set()
    for value in values:
        text = normalized(value or "")
        if any(not re.search(r"\b(?:no es|no esta)\s*$", text[:m.start()]) for m in NO_FEE.finditer(text)):
            flags.add("ausencia_alicuota_explicita")
        if PAID_FEE.search(text):
            flags.add("alicuota_positiva_en_texto")
        if NORTH.search(text):
            flags.add("mencion_norte_quito")
        if re.search(r"\b(?:casa|departamento|ubicad[oa]|venta)\s+en\s+(?:el\s+)?(?:valle de\s+)?los chillos\b", text):
            flags.add("ubicacion_explicita_los_chillos")
    return flags


def price_evidence(operations):
    modes = set()
    prices = set()
    for name, currency, amount in operations:
        modes.add(name)
        if name == "venta" and currency == "USD" and type(amount) in (int, float) and isfinite(amount) and amount > 1:
            prices.add(amount)
    return {("operacion", kind) for kind in modes if kind} | {("precio_venta_usd", value) for value in prices}


def explicit_fee_waiver(flags):
    # Una mención a una cuota positiva impide interpretar el cero como exención.
    return "ausencia_alicuota_explicita" in flags and "alicuota_positiva_en_texto" not in flags


def plusvalia(card, posting, _, catalog, soup):
    from json import JSONDecoder

    # El filtro pertenece a la página y se reutiliza para todas sus fichas.
    filters = soup.__dict__.get("_ml_location_filters")
    if filters is None:
        script = soup.select_one("script#preloadedData").get_text()
        state, _ = JSONDecoder().raw_decode(script.partition("window.__PRELOADED_STATE__ =")[2].lstrip())
        filters = [o.get("label", "") for f in state["listStore"].get("appliedFilters", [])
                   if f["type"] == "location" for o in f.get("options", [])]
        soup._ml_location_filters = filters
    prices = [(normalized((group.get("operationType") or {}).get("name", "")), item.get("currency"), item.get("amount"))
              for group in posting.get("priceOperationTypes") or [] for item in group.get("prices") or []]
    facts = plusvalia_evidence(card, posting, catalog)
    location = (posting.get("postingLocation") or {}).get("location") or {}
    flags = text_flags(posting.get("title"), posting.get("descriptionNormalized"))
    return flags, geography_signals(facts, filters, location.get("name"), catalog) | price_evidence(prices)


def icasas(card, listing, _, catalog, soup):
    from urllib.parse import urlsplit

    meta = soup.select_one('meta[property="og:url"]')
    parts = urlsplit(meta.get("content", "") if meta else "").path.strip("/").split("/")
    filters = parts[3].split(",") if len(parts) >= 4 and parts[0] == "venta" else []
    location = (listing.get("item_category3") or "").split("/")[0]
    facts = icasas_evidence(card, listing, catalog)
    flags = text_flags(node_text(card, "h2.title"), node_text(card, "p.description"))
    return flags, geography_signals(facts, filters, location, catalog) | price_evidence([
        (listing.get("item_category2"), listing.get("currency"), listing.get("price"))
    ])


def geography_signals(facts, filters, location, catalog):
    aliases, general, _ = catalog
    signals = {(item["contexto"], item["nombre"]) for item in facts
               if item["contexto"] in {"ubicacion_explicita", "estructurada"}}
    for label in filters:
        text = normalized(label)
        item = structured_name(label, aliases, general)
        # Algunos filtros iCasas son slugs; su ruta solo corrobora ámbito.
        if item is None:
            item = aliases.get(text.replace("-", " "))
        if item or text in BROAD or text == "merced":
            signals.add(("filtro_territorial", item[0] if item else text))
    if isinstance(location, str) and normalized(location) in OUTSIDE:
        signals.add(("taxonomia_fuera", normalized(location)))
    if isinstance(location, str) and normalized(location) in BROAD:
        signals.add(("taxonomia_general", normalized(location)))
    return signals


def decide_territory(state, signals, flags, special=False):
    # Conflictos entre parroquias del propio ámbito no implican que la
    # vivienda esté fuera. Los filtros solo corroboran evidencia individual.
    inside = {name for kind, name in signals if kind in {"estructurada", "ubicacion_explicita"}}
    outside = {name for kind, name in signals if kind == "taxonomia_fuera"}
    if outside and not inside and "mencion_norte_quito" not in flags:
        return "excluido", "fuera_del_ambito_en_taxonomia_individual"
    if outside or (special and "mencion_norte_quito" in flags):
        return "pendiente", "referencias_territoriales_discrepantes"
    if inside or state == "confirmada_en_catalogo_del_ambito":
        return "limpio", "evidencia_individual_dentro_del_ambito"
    if "ubicacion_explicita_los_chillos" in flags and any(k == "filtro_territorial" for k, _ in signals):
        return "limpio", "zona_explicita_corroborada_por_filtro"
    return "pendiente", "pertenencia_territorial_no_verificable"


def main():
    frame, digest = read_source(INPUT, id_pattern=r"[0-9a-fA-F-]+")
    audit = json.loads(REPORT.read_text(encoding="utf-8"))
    geo = json.loads(TRACE.read_text(encoding="utf-8"))
    keys = list(frame[KEY].itertuples(index=False, name=None))
    audits = {(r["source"], r["listing_id"]): r for r in audit["registros"]}
    locations = {(r["source"], r["listing_id"]): r for r in geo["registros"]}
    if (audit["sha256"] != digest or list(audits) != keys or list(locations) != keys
            or len(keys) != len(set(keys)) or len(audit["registros"]) != len(keys)
            or len(geo["registros"]) != len(keys) or audit["errores_html"]):
        raise ValueError("Las entradas no coinciden por hash o clave.")
    found, inventory, _, errors = audit_html(dict.fromkeys(keys, {"registradas": set()}), load_catalog(),
                                             inspectors=(plusvalia, icasas), with_page=True)
    if errors or set(found) != set(keys):
        raise ValueError("El cruce local tiene incidencias o anuncios sin ficha.")
    output = frame.copy()
    parts = defaultdict(list)
    trace = []
    for index, key in enumerate(keys):
        signals = found[key]["senales"]
        flags = found[key]["campos"]
        destination, territory_reason = decide_territory(locations[key]["estado"], signals, flags, key == SPECIAL)
        changes = []
        reviews = []

        def change(field, value, evidence, reason):
            old = output.at[index, field]
            changes.append({"variable": field, "anterior": None if pd.isna(old) else float(old) if isfinite(old) else str(old),
                            "nuevo": value, "evidencia": evidence, "motivo": reason})
            output.at[index, field] = value

        findings = audits[key]["hallazgos"]
        review_fields = defaultdict(list)
        for finding in findings:
            review_fields[finding["campo"]].append(finding)
        for field, group in review_fields.items():
            if field == "hoa_fee_usd" and pd.notna(output.at[index, field]) and output.at[index, field] == 0:
                continue
            corrections = {f["valor_propuesto"] for f in group
                           if f["accion"] == "corregir_con_evidencia" and f["valor_propuesto"] is not None}
            if len(corrections) == 1 and field != "price_usd":
                value = next(iter(corrections))
                change(field, value, group, "correccion_estructurada_inequivoca")
            elif field != "price_usd" and any(f["motivo"] == "dominio_invalido" for f in group):
                change(field, None, group, "valor_no_esencial_invalido_sin_recuperacion")
            else:
                reviews.extend(group)

        fee = output.at[index, "hoa_fee_usd"]
        if pd.notna(fee) and fee == 0:
            if not explicit_fee_waiver(flags):
                change("hoa_fee_usd", None, sorted(flags), "cero_sin_confirmacion_de_ausencia")
            else:
                reviews.append({"campo": "hoa_fee_usd", "accion": "conservar", "motivo": "ausencia_explicita_en_html"})

        # Una ficha mixta se conserva si el importe corresponde a Venta.
        # Si el único precio válido difiere, la fuente local fija el valor.
        prices = {v for kind, v in signals if kind == "precio_venta_usd"}
        operations = {v for kind, v in signals if kind == "operacion"}
        current = output.at[index, "price_usd"]
        price_reason = "venta_usd_verificada"
        if len(prices) == 1 and (pd.isna(current) or current not in prices):
            change("price_usd", next(iter(prices)), sorted(prices), "importe_usd_verificado_en_operacion_venta")
            current = output.at[index, "price_usd"]
        if not prices or pd.isna(current) or current not in prices:
            price_reason = "sin_precio_de_venta_usd_verificable"
            if destination != "excluido":
                destination = "excluido" if operations and "venta" not in operations else "pendiente"
        parts[destination].append(index)
        trace.append({"source": key[0], "listing_id": key[1], "salida": destination,
                      "decision_territorial": {"variable": "location", "anterior": locations[key]["despues"]["location"],
                                               "nuevo": locations[key]["despues"]["location"], "motivo": territory_reason},
                      "decision_precio": {"variable": "price_usd", "motivo": price_reason,
                                          "anterior": None if pd.isna(frame.at[index, "price_usd"]) else float(frame.at[index, "price_usd"]),
                                          "nuevo": None if pd.isna(current) else float(current)},
                      "evidencia": sorted(signals, key=lambda item: (item[0], str(item[1]))),
                      "estado_geografico_previo": locations[key]["estado"],
                      "apariciones_html": found[key]["apariciones"],
                      "indicadores": sorted(flags), "cambios": changes, "revision": reviews})
    if sorted(index for indices in parts.values() for index in indices) != list(range(len(frame))):
        raise ValueError("Las salidas no forman una partición exclusiva.")
    summary = {}
    for category, filename in OUTPUTS.items():
        part = output.loc[parts[category]]
        part.to_csv(INTERIM / filename, index=False, encoding="utf-8")
        summary[category] = {
            "dimensiones": list(part.shape), "cobertura": column_coverage(part),
            "distribucion": [{"source": source, "tipo": kind, "filas": int(count)}
                             for (source, kind), count in part.groupby(["source", "property_type"]).size().items()],
        }
    report = {"entrada": INPUT.relative_to(ROOT).as_posix(), "sha256": digest, "html": len(inventory),
              "hashes_registros_entrada": {path.name: sha256(path.read_bytes()).hexdigest() for path in (REPORT, TRACE)},
              "alertas_numericas_revisadas": audit["anuncios_con_alertas_cruzados"],
              "alicuotas_cero_revisadas": int(frame["hoa_fee_usd"].eq(0).sum()),
              "salidas": summary, "cambios_por_variable": dict(Counter(c["variable"] for r in trace for c in r["cambios"])),
              "motivos_por_salida": {category: {decision: dict(Counter(r[decision]["motivo"] for r in trace
                                                                        if r["salida"] == category))
                                                  for decision in ("decision_territorial", "decision_precio")}
                                      for category in OUTPUTS},
              "registros": trace}
    LOG.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"salidas": {k: v["dimensiones"] for k, v in summary.items()},
                      "cambios_por_variable": report["cambios_por_variable"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
