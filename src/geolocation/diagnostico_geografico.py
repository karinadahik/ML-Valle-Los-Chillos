"""Diagnóstico de evidencia geográfica local, sin aplicar asignaciones."""

import json
import re
from collections import Counter, defaultdict
from urllib.parse import unquote, urlsplit

import pandas as pd

from ..scraping.consolidar_plusvalia import read_source
from .normalizar_ubicaciones import (
    EDITABLE, INPUT_PATH, INTERIM, ROOT, TYPED, load_catalog, normalized, structured_name,
)


REPORT_PATH = INTERIM / "diagnostico_geografico_registro.json"
SAMPLE_PATH = INTERIM / "diagnostico_geografico_muestra.json"
BASELINE_PATH = INTERIM / "dataset_geografico.csv"
SPECIAL_ID = "151064531"
GEO_COLUMNS = ["source", "listing_id", *EDITABLE, "location_raw", "title", "description", "url"]
DETERMINER = r"(?:el|la|los|las)"
LABEL = r"(?:parroquia|sector|barrio|urbanizacion)"
NEARBY = re.compile(
    r"\b(?:cerca(?:no|na)?\s+(?:de(?:l)?|al?)|"
    r"a\s+(?:\d+(?:[.,]\d+)?|un[oa]?|dos|tres|cinco|diez|pocos?)\s+"
    r"(?:minutos?|metros?|km|kilometros?)\s+(?:de(?:l)?|al?)|"
    r"junto\s+al?|frente\s+al?|al\s+lado\s+de(?:l)?|en\s+las\s+cercanias\s+de|"
    r"proxim[oa]\s+a|via|hacia|desde)\s*$"
)
EFFECTIVE = re.compile(
    r"\b(?:(?:ubicad[oa]s?|localizad[oa]s?|se\s+encuentra|se\s+ubica|"
    r"casa|departamento|vivienda|propiedad|inmueble|venta|vendo|se\s+vende)\s+en|"
    r"dentro\s+de(?:l)?|ubicacion|parroquia|sector|barrio|urbanizacion)\s*:?\s*$"
)
NEGATED = re.compile(r"\bno\s+(?:est(?:a|an)\s+)?(?:ubicad[oa]s?|localizad[oa]s?|se\s+ubica|se\s+encuentra)\s+en\s*$")
PREFIX = re.compile(rf"(?:\b{DETERMINER}\s+)?\b({LABEL})\s*:?\s*$")
TRAILING_DETERMINER = re.compile(rf"\b{DETERMINER}\s+$")
PLUSVALIA_HOSTS = {"plusvalia.com", "www.plusvalia.com"}
EFFECTIVE_ROLES = {"estructurada", "ubicacion_explicita"}
AMBIGUOUS_ROLES = {"toponimo_aislado", "alternativa_o_tramo"}


def text_matches(value, field, aliases, pattern):
    # La clasificación se aplica a cada mención. El contexto de cercanía
    # se evalúa antes que palabras genéricas como sector o barrio.
    hits = []
    if not value:
        return hits
    for fragment in re.split(r"[;!?]|\.(?!\d)|\r?\n", normalized(value)):
        clause = fragment.strip(" ,:—-")
        for match in pattern.finditer(clause):
            name, kind = aliases[match[0]]
            prefix = clause[:match.start()]
            label = PREFIX.search(prefix)
            lead = prefix[:label.start()] if label else TRAILING_DETERMINER.sub("", prefix)
            proximity = NEARBY.search(lead) or NEARBY.search(prefix)
            corridor = re.search(r"\bentre\s+[^,;]*$", lead)
            negative = NEGATED.search(lead) or NEGATED.search(prefix)
            if proximity:
                role = "cercania"
            elif corridor:
                role = "alternativa_o_tramo"
            elif negative:
                role = "negada"
            elif EFFECTIVE.search(prefix) or EFFECTIVE.search(lead):
                role = "ubicacion_explicita"
            elif clause == match[0]:
                role = "toponimo_aislado"
            else:
                role = "mencion_ambigua"
            hits.append({
                "campo": field, "nombre": name, "tipo": kind, "contexto": role,
                "metodo": "regex_contextual", "rotulo": label[1] if label else None,
            })
    return hits


def url_matches(value, identifier, aliases, pattern):
    # Solo se consulta el slug publicado de una URL localmente verificable.
    # No se leen parámetros, fragmentos, direcciones ni la red. Las rutas
    # opacas de iCasas se omiten por carecer de un componente geográfico.
    if not value:
        return []
    try:
        parts = urlsplit(value)
    except ValueError:
        return []
    if parts.scheme != "https" or parts.netloc.lower() not in PLUSVALIA_HOSTS:
        return []
    match = re.fullmatch(rf"/propiedades/clasificado/([\w-]+)-{re.escape(identifier)}\.html", unquote(parts.path))
    if not match:
        return []
    slug = normalized(match[1].replace("-", " "))
    return [
        {"campo": "url", "nombre": aliases[item[0]][0], "tipo": aliases[item[0]][1],
         "contexto": "componente_slug", "metodo": "slug_publico_verificado", "rotulo": None}
        for item in pattern.finditer(slug)
    ]


def collect_diagnostic(row, catalog):
    aliases, general, pattern = catalog
    evidence = []
    for field in (*EDITABLE, "location_raw"):
        value = row.get(field)
        match = structured_name(value, aliases, general)
        if match:
            name, kind = match
            label = re.match(rf"^({LABEL})\b", normalized(value))
            evidence.append({
                "campo": field, "nombre": name, "tipo": kind, "contexto": "estructurada",
                "metodo": "catalogo_exacto", "rotulo": label[1] if label else None,
            })
        else:
            evidence.extend(text_matches(value, field, aliases, pattern))
    for field in ("title", "description"):
        evidence.extend(text_matches(row.get(field), field, aliases, pattern))
    evidence.extend(url_matches(row.get("url"), row["listing_id"], aliases, pattern))
    # Se agrupan repeticiones idénticas sin presentarlas como corroboración.
    return list({tuple(item.items()): item for item in evidence}.values())


def assess_field(kind, evidence):
    relevant = [item for item in evidence if item["tipo"] == kind]
    names = sorted({item["nombre"] for item in relevant})
    effective = {item["nombre"] for item in relevant if item["contexto"] in EFFECTIVE_ROLES}
    ambiguous = {item["nombre"] for item in relevant if item["contexto"] in AMBIGUOUS_ROLES}
    # Sector o barrio son rótulos coloquiales en texto libre. Un campo
    # tipado incompatible o una afirmación formal de parroquia sí alertan.
    hard = [
        item for item in evidence if item["contexto"] in EFFECTIVE_ROLES and (
            (TYPED.get(item["campo"]) not in (None, item["tipo"]) and
             kind in {TYPED[item["campo"]], item["tipo"]})
            or (item["rotulo"] == "parroquia" and item["tipo"] != "parroquia")
        )
    ]
    if hard or len(effective) > 1:
        reasons = ["tipo_formal_incompatible"] if hard else []
        if len(effective) > 1:
            reasons.append("lugares_efectivos_distintos")
        return {"candidatos": names, "candidato_unico": None, "confianza": "baja",
                "estado": "contradiccion", "motivos": reasons}
    if (effective and ambiguous - effective) or len(ambiguous) > 1:
        return {"candidatos": names, "candidato_unico": None, "confianza": "baja",
                "estado": "ambiguo", "motivos": ["toponimo_alternativo_sin_contexto_suficiente"]}
    if not effective:
        return {"candidatos": names, "candidato_unico": None, "confianza": "baja",
                "estado": "solo_indicios" if names else "sin_candidato", "motivos": []}
    candidate = next(iter(effective))
    strong = any(item["nombre"] == candidate and item["contexto"] == "estructurada" and (
        item["campo"] == "location_raw" or TYPED.get(item["campo"]) == kind
    ) for item in relevant)
    corroborated = sorted({item["campo"] for item in relevant if item["nombre"] == candidate
                           and item["contexto"] not in {"cercania", "negada", "alternativa_o_tramo"}})
    return {"candidatos": names, "candidato_unico": candidate, "confianza": "alta" if strong else "media",
            "estado": "candidato_unico", "campos_de_respaldo": corroborated,
            "motivos": ["respaldo_estructurado" if strong else "ubicacion_explicita_o_location"]}


def assess_location(sector, parish):
    # Location es un resumen. Si el sector es ambiguo y hay una parroquia
    # clara, se puede considerar esta última a su nivel, sin inferir sector.
    unique = [value for value in (sector, parish) if value["candidato_unico"]]
    if unique:
        result = max(unique, key=lambda value: value["confianza"] == "alta")
    else:
        result = next((value for value in (sector, parish) if value["estado"] == "contradiccion"), None)
        if result is None:
            result = next((value for value in (sector, parish) if value["candidatos"]), parish)
    return {**result, "candidatos": sorted(set(sector["candidatos"] + parish["candidatos"]))}


def diagnose_record(row, baseline, catalog):
    evidence = collect_diagnostic(row, catalog)
    sector = assess_field("sector", evidence)
    parish = assess_field("parroquia", evidence)
    return {
        "source": row["source"], "listing_id": row["listing_id"],
        "origen_consolidado": {field: row.get(field) for field in (*EDITABLE, "location_raw")},
        "valores_fase_2_1": baseline,
        "por_campo": {"location": assess_location(sector, parish), "sector": sector, "parish": parish},
        "evidencia": evidence,
    }


def potential(records):
    # Solo se calcula la cobertura potencial de campos vacíos. El máximo
    # tras revisión suma los candidatos únicos de alta y media confianza,
    # dejando fuera los conflictos y las referencias sin ubicación efectiva.
    result = {}
    total = len(records)
    for field in EDITABLE:
        missing = [record["por_campo"][field] for record in records if not record["valores_fase_2_1"][field]]
        current = total - len(missing)
        counts = Counter(state["estado"] for state in missing)
        high = sum(state["candidato_unico"] is not None and state["confianza"] == "alta" for state in missing)
        medium = sum(state["candidato_unico"] is not None and state["confianza"] == "media" for state in missing)
        result[field] = {
            "presentes_fase_2_1": current, "faltantes": len(missing),
            "faltantes_con_algun_indicio": sum(bool(state["candidatos"]) for state in missing),
            "candidatos_unicos_alta": high, "candidatos_unicos_media": medium,
            "faltantes_por_estado": dict(sorted(counts.items())),
            "potencial_solo_alta": current + high,
            "potencial_alta_y_media": current + high + medium,
            "porcentaje_actual": round(100 * current / total, 2) if total else None,
            "porcentaje_potencial_solo_alta": round(100 * (current + high) / total, 2) if total else None,
            "porcentaje_potencial_alta_y_media": round(100 * (current + high + medium) / total, 2) if total else None,
        }
    return result


def review_material(records):
    # La muestra es deliberadamente estratificada, no aleatoria. Incluye
    # vacíos, conflictos con valores existentes y el caso pedido aparte.
    strata = defaultdict(list)
    pairs = defaultdict(list)
    by_key = {}
    special = []
    for record in records:
        key = (record["source"], record["listing_id"])
        by_key[key] = record
        if record["listing_id"] == SPECIAL_ID:
            special.append(record)
        for field, state in record["por_campo"].items():
            if not record["valores_fase_2_1"][field] or state["estado"] in {"ambiguo", "contradiccion"}:
                strata[(record["source"], field, state["estado"], state["confianza"])].append(key)
        sector = record["por_campo"]["sector"]["candidato_unico"]
        parish = record["por_campo"]["parish"]["candidato_unico"]
        if sector and parish:
            pairs[(sector, parish)].append(key)
    selection = [
        {"portal": source, "campo": field, "estado": status, "confianza": level,
         "universo": len(keys), "ids_muestra": [key[1] for key in sorted(keys)[:2]]}
        for (source, field, status, level), keys in sorted(strata.items())
    ]
    sample_keys = {(group["portal"], identifier) for group in selection for identifier in group["ids_muestra"]}
    sample_keys.update((record["source"], record["listing_id"]) for record in special)
    unverified = [
        {"sector": sector, "parish": parish, "coocurrencias": len(keys),
         "estado": "pendiente_verificacion_oficial",
         "ejemplos": [{"source": source, "listing_id": identifier} for source, identifier in sorted(keys)[:2]]}
        for (sector, parish), keys in sorted(pairs.items())
    ]
    return {"estratos": selection, "anuncios": [by_key[key] for key in sorted(sample_keys)]}, unverified, special


def run_diagnostic():
    catalog = load_catalog()
    original, original_hash = read_source(INPUT_PATH, id_pattern=r"[0-9a-fA-F-]+")
    baseline, baseline_hash = read_source(BASELINE_PATH, id_pattern=r"[0-9a-fA-F-]+")
    # Se usa el consolidado como evidencia para evitar que una asignación
    # anterior se cuente como corroboración nueva. La fase 2.1 solo da la
    # línea base de cobertura y permite ver lo que ya había cambiado.
    keys = ["source", "listing_id"]
    if not original[keys].equals(baseline[keys]) or original.duplicated(keys).any():
        raise ValueError("La fase 2.1 y el consolidado deben conservar las mismas claves únicas en orden.")
    records = []
    for values, previous in zip(original[GEO_COLUMNS].itertuples(index=False, name=None),
                                baseline[list(EDITABLE)].itertuples(index=False, name=None), strict=True):
        row = {name: value if pd.notna(value) else None for name, value in zip(GEO_COLUMNS, values, strict=True)}
        baseline_values = {name: value if pd.notna(value) else None
                           for name, value in zip(EDITABLE, previous, strict=True)}
        records.append(diagnose_record(row, baseline_values, catalog))

    sample, relations, special = review_material(records)
    groups = defaultdict(list)
    for record in records:
        groups[record["source"]].append(record)
    report = {
        "modo": "diagnostico", "asignaciones_aplicadas": 0, "dimensiones_entrada": list(original.shape),
        "entradas": {INPUT_PATH.relative_to(ROOT).as_posix(): original_hash,
                     BASELINE_PATH.relative_to(ROOT).as_posix(): baseline_hash},
        "global": potential(records), "por_portal": {source: potential(group) for source, group in groups.items()},
        "relaciones_pendientes": relations, "caso_151064531": special, "registros": records,
    }
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    SAMPLE_PATH.write_text(json.dumps(sample, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"filas": len(records), "asignaciones_aplicadas": 0, "cobertura_potencial": report["global"],
                      "revision": len(sample["anuncios"])}, ensure_ascii=False, indent=2))
    print(f"Registro: {REPORT_PATH.relative_to(ROOT)} | Muestra: {SAMPLE_PATH.relative_to(ROOT)}")
    return 0
