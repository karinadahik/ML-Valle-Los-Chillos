"""Normaliza únicamente los campos geográficos del dataset consolidado."""

import argparse
import json
import re
from collections import Counter
from datetime import datetime
from unicodedata import normalize
from zoneinfo import ZoneInfo

import pandas as pd

from ..scraping.consolidar_plusvalia import COLUMNS, INTERIM, ROOT, read_source


CATALOG_PATH = ROOT / "config" / "catalogo_geografico.json"
INPUT_PATH = INTERIM / "dataset_consolidado.csv"
CSV_PATH = INTERIM / "dataset_geografico.csv"
REPORT_PATH = INTERIM / "normalizacion_geografica_registro.json"
EDITABLE = ("location", "sector", "parish")
TYPED = {"sector": "sector", "parish": "parroquia"}
LEVELS = {"baja": 0, "media": 1, "alta": 2}
NEAR = re.compile(
    r"\b(?:cerca(?:no|na)?\s+(?:del?|al?)|a\s+(?:\d+(?:[.,]\d+)?|pocos?)\s+"
    r"(?:minutos?|metros?|km)\s+(?:del?|al?)|junto\s+al?|frente\s+al?|al lado del?|"
    r"proxim[oa]\s+a|en las cercanias de|hacia|via|desde|entre)\s+(?:el\s+|la\s+)?$"
)
DIRECT = re.compile(
    r"\b(?:(?:ubicad[oa]s?|localizad[oa]s?)\s+en|(?:casa|departamento|propiedad|vivienda|venta)\s+en|"
    r"parroquia|sector|barrio|dentro de la urbanizacion)\s*:?\s*$"
)
DECLARED_KIND = {"parroquia": "parroquia", "sector": "sector", "barrio": "sector"}


def normalized(value):
    # Los signos se preservan para distinguir límites de palabra, frases
    # y calificadores. La comparación ignora tildes, mayúsculas y espacios.
    text = normalize("NFKD", value.casefold())
    return " ".join("".join(char for char in text if not 0x300 <= ord(char) <= 0x36F).split())


def load_catalog(path=CATALOG_PATH):
    catalog = json.loads(path.read_text(encoding="utf-8"))
    aliases = {}
    for group, kind in (("parroquias", "parroquia"), ("sectores", "sector")):
        for item in catalog[group]:
            canonical = (item["nombre"], kind)
            for variant in [item["nombre"], *item["variantes"]]:
                key = normalized(variant)
                if key in aliases and aliases[key] != canonical:
                    raise ValueError(f"Variante geográfica ambigua en el catálogo: {variant}")
                aliases[key] = canonical
    general = {normalized(name): name for name in catalog["zonas_generales"]}
    # Ordenar primero las variantes largas evita consumir parte de un
    # topónimo compuesto. Los límites impiden coincidencias parciales.
    choices = "|".join(re.escape(key) for key in sorted(aliases, key=lambda key: (-len(key), key)))
    return aliases, general, re.compile(rf"(?<!\w)(?:{choices})(?!\w)")


def structured_name(value, aliases, general):
    if not value:
        return None
    text = normalized(value)
    # Un encabezado con calificadores generales es válido solo si todos
    # los componentes restantes son zonas conocidas. No crea jerarquías.
    first, *qualifiers = (part.strip() for part in text.split(","))
    if any(part not in general for part in qualifiers):
        return None
    name = re.sub(r"^(?:parroquia|sector|barrio)\s*:?\s+", "", first)
    return aliases.get(name)


def text_evidence(value, field, aliases, pattern):
    hits = []
    if not value:
        return hits
    for clause in re.split(r"[;.!?]|\r?\n", normalized(value)):
        for match in pattern.finditer(clause):
            name, kind = aliases[match[0]]
            # Se evalúa el contexto contiguo de cada mención, no toda la
            # descripción. Una referencia de cercanía no compite con un
            # lugar efectivo en otra parte de la misma frase.
            before = clause[:match.start()]
            prefix = re.sub(r"\b(?:parroquia|sector|barrio)\s*:?\s*$", "", before)
            near = bool(NEAR.search(before) or NEAR.search(prefix))
            direct = DIRECT.search(before)
            role = "cercania" if near else "ubicacion_explicita" if direct else "mencion_sin_contexto"
            typed = re.search(r"\b(parroquia|sector|barrio)\s*:?\s*$", before)
            stated_kind = DECLARED_KIND[typed[1]] if typed else None
            hits.append({
                "campo": field, "nombre": name, "tipo": kind, "contexto": role,
                "metodo": "regex_catalogo", "confianza": "media" if role == "ubicacion_explicita" else "baja",
                "tipo_declarado": stated_kind,
            })
    return hits


def collect_evidence(row, aliases, general, pattern):
    evidence = []
    for field in (*EDITABLE, "location_raw"):
        match = structured_name(row.get(field), aliases, general)
        if match is None:
            # Una cadena no exacta en un campo de ubicación se conserva.
            # Sus coincidencias siguen siendo solo evidencia contextual.
            if field in {"location", "location_raw"}:
                evidence.extend(text_evidence(row.get(field), field, aliases, pattern))
            continue
        name, kind = match
        declared = TYPED.get(field)
        label = re.match(r"^(parroquia|sector|barrio)\b", normalized(row[field]))
        if label and DECLARED_KIND[label[1]] != kind:
            declared = DECLARED_KIND[label[1]]
        high = field == "location_raw" or declared == kind
        evidence.append({
            "campo": field, "nombre": name, "tipo": kind, "contexto": "valor_estructurado",
            "metodo": "equivalencia_exacta_catalogo", "confianza": "alta" if high else "media",
            "tipo_declarado": declared,
        })
    for field in ("title", "description"):
        evidence.extend(text_evidence(row.get(field), field, aliases, pattern))
    return evidence


def normalize_record(row, catalog):
    aliases, general, pattern = catalog
    evidence = collect_evidence(row, aliases, general, pattern)
    # Agrupar por nombre y tipo evita contar repeticiones en la descripción
    # como fuentes independientes o elevarlas automáticamente a confianza alta.
    candidates = {}
    for item in evidence:
        key = (item["tipo"], item["nombre"])
        current = candidates.setdefault(key, {"tipo": key[0], "nombre": key[1], "confianza": "baja"})
        if LEVELS[item["confianza"]] > LEVELS[current["confianza"]]:
            current["confianza"] = item["confianza"]
    contradictions = []
    for item in evidence:
        if item["confianza"] != "baja" and item["tipo_declarado"] not in (None, item["tipo"]):
            contradiction = {"motivo": "tipo_declarado_distinto_del_catalogo", "campo": item["campo"],
                             "nombre": item["nombre"], "tipo_declarado": item["tipo_declarado"]}
            if contradiction not in contradictions:
                contradictions.append(contradiction)
    for kind in ("parroquia", "sector"):
        effective = sorted(item["nombre"] for item in candidates.values()
                           if item["tipo"] == kind and item["confianza"] != "baja")
        if len(effective) > 1:
            contradictions.append({"motivo": "ubicaciones_efectivas_distintas", "tipo": kind, "nombres": effective})

    previous = {field: row.get(field) for field in (*EDITABLE, "location_raw")}
    result = {field: previous[field] for field in EDITABLE}
    assignments = []
    if not contradictions:
        high = {item["tipo"]: item["nombre"] for item in candidates.values() if item["confianza"] == "alta"}
        proposed = {"sector": high.get("sector"), "parish": high.get("parroquia"),
                    "location": high.get("sector") or high.get("parroquia")}
        for field, target in proposed.items():
            original = result[field]
            current = structured_name(original, aliases, general)
            if field == "location" and current and high.get(current[1]) == current[0]:
                # Una ubicación existente puede ser más general o distinta
                # de la prioridad de llenado. Solo se normaliza su grafía.
                target = current[0]
            if not target or original == target:
                continue
            if not original or (current and current[0] == target):
                action = "normalizar_equivalente" if original else "completar_desde_evidencia_estructurada"
                assignments.append({"campo": field, "anterior": original, "valor": target,
                                    "metodo": action, "confianza": "alta"})
                result[field] = target
    confidence = max((item["confianza"] for item in candidates.values()), key=LEVELS.get, default="baja")
    status = "contradiccion" if contradictions else "asignado" if assignments else (
        "sin_candidato" if not candidates else "conservado"
    )
    return result, {
        "valores_anteriores": previous, "valores_resultantes": result,
        "candidatos": list(candidates.values()), "asignaciones": assignments, "evidencia": evidence,
        "metodo": "catalogo_local_regex", "confianza": "baja" if contradictions else confidence,
        "estado": status, "contradicciones": contradictions,
    }


def coverage(frame, catalog):
    aliases, general, _ = catalog
    # Se distingue un valor presente (incluso si es una zona general)
    # de una coincidencia con una parroquia o sector del catálogo.
    count = len(frame)
    metrics = {}
    for field in EDITABLE:
        values = frame[field].dropna()
        known = sum(
            field == "location" or match[1] == TYPED[field]
            for value in values if (match := structured_name(value, aliases, general)) is not None
        )
        metrics[field] = {
            "presentes": len(values), "faltantes": count - len(values), "en_catalogo": known,
            "porcentaje_presente": round(100 * len(values) / count, 2) if count else None,
            "porcentaje_en_catalogo": round(100 * known / count, 2) if count else None,
        }
    return metrics


def run():
    catalog = load_catalog()
    original, digest = read_source(INPUT_PATH, id_pattern=r"[0-9a-fA-F-]+")
    output = original.copy()
    records = []
    columns = ["source", "listing_id", *EDITABLE, "location_raw", "title", "description"]
    # El texto libre se procesa en memoria. El registro solo conserva
    # coincidencias del catálogo y su contexto, sin copiar la descripción.
    for index, values in enumerate(original[columns].itertuples(index=False, name=None)):
        row = {name: value if pd.notna(value) else None for name, value in zip(columns, values, strict=True)}
        changes, trace = normalize_record(row, catalog)
        for field, value in changes.items():
            output.at[index, field] = value
        records.append({"source": row["source"], "listing_id": row["listing_id"], "registro": index + 1, **trace})

    def compare(before, after):
        return {"filas": len(before), "antes": coverage(before, catalog), "despues": coverage(after, catalog)}

    untouched = [field for field in COLUMNS if field not in EDITABLE]
    # Esta comprobación defiende el orden, los tipos y el hecho de que la
    # fase solo puede modificar las tres columnas autorizadas.
    if not output[untouched].equals(original[untouched]) or not output.dtypes.equals(original.dtypes):
        raise ValueError("La normalización cambió datos fuera de las columnas autorizadas.")
    report = {
        "fecha_ejecucion": datetime.now(ZoneInfo("America/Guayaquil")).isoformat(timespec="seconds"),
        "entrada": INPUT_PATH.relative_to(ROOT).as_posix(), "sha256_entrada": digest,
        "catalogo": CATALOG_PATH.relative_to(ROOT).as_posix(), "dimensiones": list(output.shape),
        "global": compare(original, output),
        "por_portal": {source: compare(group, output.loc[group.index])
                       for source, group in original.groupby("source", sort=False)},
        "estados": dict(Counter(record["estado"] for record in records)),
        "confianzas": dict(Counter(record["confianza"] for record in records)),
        "cambios_por_campo": dict(Counter(a["campo"] for record in records for a in record["asignaciones"])),
        "registros": records,
    }
    return output, report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--modo", choices=("normalizar", "diagnostico", "territorial"), default="normalizar")
    mode = parser.parse_args(argv).modo
    if mode == "territorial":
        from .validar_territorio import run_territorial_validation

        return run_territorial_validation()
    if mode == "diagnostico":
        # La fase 2.2 revisa evidencia en una ruta separada. No llega a la
        # escritura de CSV ni cambia el resultado reproducible de la fase 2.1.
        from .diagnostico_geografico import run_diagnostic

        return run_diagnostic()
    frame, report = run()
    frame.to_csv(CSV_PATH, index=False, encoding="utf-8")
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Dimensiones: {len(frame)} filas, {len(frame.columns)} columnas.")
    print(f"Estados: {report['estados']}; cambios: {report['cambios_por_campo']}")
    print(f"CSV: {CSV_PATH.relative_to(ROOT)} | Registro: {REPORT_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
