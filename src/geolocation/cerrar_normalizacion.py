"""Adjudicación final de evidencia existente, sin geocodificación nueva."""

import json
from collections import Counter, defaultdict

from ..scraping.consolidar_plusvalia import read_source
from .diagnostico_geografico import BASELINE_PATH, REPORT_PATH as DIAGNOSTIC, SPECIAL_ID
from .geocodificar_ubicaciones import OPTIMIZED
from .normalizar_ubicaciones import EDITABLE, INPUT_PATH, INTERIM, ROOT, coverage, load_catalog, normalized, structured_name
from .validar_territorio import TERRITORIAL_REPORT


OUTPUT = INTERIM / "dataset_geografico_final.csv"
TRACE = INTERIM / "cierre_geografico_registro.json"
KEY = ["source", "listing_id"]
# Ciudades explícitamente fuera del ámbito que ya distingue el extractor.
OUTSIDE = {"guayaquil", "manta", "cuenca"}


def proposals(territorial, spatial):
    grouped = defaultdict(lambda: defaultdict(list))
    for case in territorial["casos"]:
        key = (case["source"], case["listing_id"])
        for field, item in case["campos"].items():
            if item["valor_propuesto"]:
                grouped[key][field].append({"origen": "textual", "valor": item["valor_propuesto"],
                                             "estado": item["estado"]})
    for case in spatial["casos"]:
        if case["grupo"] == "objetivo" and case["propuesta"]:
            key = (case["source"], case["listing_id"])
            grouped[key]["parish"].append({"origen": "osm", "valor": case["propuesta"], "estado": case["estado"],
                                          "evidencia": case["evidencia"]})
    return grouped


def adjudicate(options, field, evidence):
    # Unifica propuestas equivalentes por anuncio y campo. La repetición
    # de una misma fuente nunca equivale a dos confirmaciones.
    names = {item["valor"] for item in options}
    if len(names) != 1:
        return None, "propuestas_discrepantes"
    name = next(iter(names))
    match = [e for e in evidence if e["nombre"] == name and e["contexto"] in {"estructurada", "ubicacion_explicita"}]
    if field == "parish":
        match = [e for e in match if e.get("rotulo") not in {"sector", "urbanizacion", "barrio"}]
    if any(e["contexto"] == "estructurada" and (e["campo"] == "location_raw" or
            e["campo"] == field or e["campo"].startswith("html_")) for e in match):
        return name, "evidencia_individual_estructurada"
    channels = {
        "titulo" if e["campo"].endswith("title") else "descripcion"
        for e in match if e["contexto"] == "ubicacion_explicita"
        and e["campo"].endswith(("title", "description", "descriptionNormalized"))
    }
    if len(channels) == 2:
        return name, "ubicacion_explicita_en_titulo_y_descripcion"
    if channels and any(item["origen"] == "osm" for item in options):
        return name, "cruce_osm_corroborado_por_ubicacion_explicita"
    return None, "evidencia_sin_corroboracion_suficiente"


def classify(values, conflict, ambiguity, catalog):
    if conflict:
        return "contradictoria"
    # Solo un indicador explícito en ubicación estructurada produce esta
    # alerta. Una zona genérica o un nombre desconocido no prueba exclusión.
    if any(value and normalized(value).split(",")[0].strip() in OUTSIDE for value in
           (values.get("location"), values.get("location_raw"))):
        return "posible_fuera_del_ambito"
    aliases, general, _ = catalog
    if not ambiguity and any(
        (match := structured_name(values.get(field), aliases, general)) and match[1] == kind
        for field, kind in (("parish", "parroquia"), ("sector", "sector"))
    ):
        return "confirmada_en_catalogo_del_ambito"
    return "desconocida"


def main():
    original, original_hash = read_source(INPUT_PATH, id_pattern=r"[0-9a-fA-F-]+")
    baseline, baseline_hash = read_source(BASELINE_PATH, id_pattern=r"[0-9a-fA-F-]+")
    diagnostic = json.loads(DIAGNOSTIC.read_text(encoding="utf-8"))
    territorial = json.loads(TERRITORIAL_REPORT.read_text(encoding="utf-8"))
    spatial = json.loads(OPTIMIZED.read_text(encoding="utf-8"))
    paths = {INPUT_PATH.relative_to(ROOT).as_posix(): original_hash,
             BASELINE_PATH.relative_to(ROOT).as_posix(): baseline_hash}
    if diagnostic["entradas"] != paths or territorial["entradas"] != paths or spatial["sha256_dataset"] != baseline_hash:
        raise ValueError("La evidencia de diagnóstico no coincide con los CSV.")
    fixed = [field for field in original.columns if field not in EDITABLE]
    if not original[fixed].equals(baseline[fixed]) or baseline.duplicated(KEY).any():
        raise ValueError("La línea base no conserva los datos y claves originales.")
    catalog = load_catalog()
    diagnoses = {(r["source"], r["listing_id"]): r for r in diagnostic["registros"]}
    territories = {(r["source"], r["listing_id"]): r for r in territorial["casos"]}
    grouped = proposals(territorial, spatial)
    output = baseline.copy()
    traced = []
    for index, (source, identifier) in enumerate(baseline[KEY].itertuples(index=False, name=None)):
        key = (source, identifier)
        diag = diagnoses[key]
        territorial_case = territories.get(key, {})
        checks = territorial_case.get("campos", {})
        evidence = diag["evidencia"] + [e for a in territorial_case.get("apariciones_html", []) for e in a["evidencia"]]
        fields = diag["por_campo"]
        conflicts = {field for field, state in fields.items() if state["estado"] == "contradiccion"}
        conflicts |= {field for field, state in checks.items() if state["estado"] == "contradictoria"}
        ambiguity = sorted(field for field, state in fields.items() if state["estado"] == "ambiguo")
        changes, decisions = [], []
        before = {field: None if baseline[field].isna().iat[index] else baseline.at[index, field]
                  for field in EDITABLE}
        values = before | {"location_raw": diag["origen_consolidado"]["location_raw"]}
        for field, options in grouped.get(key, {}).items():
            value, reason = adjudicate(options, field, evidence)
            if reason == "propuestas_discrepantes":
                conflicts.add(field)
            if field in conflicts or field in ambiguity:
                value, reason = None, "conflicto_o_ambiguedad_del_campo"
            if before[field] is not None:
                value, reason = None, "conservar_valor_previo"
            if value is not None:
                values[field] = value
                changes.append({"campo": field, "antes": before[field], "despues": value, "motivo": reason})
            decisions.append({"campo": field, "propuestas": options, "decision": reason, "aplicada": value is not None})
        if key == ("Plusvalía", SPECIAL_ID) and checks.get("parish", {}).get("estado") == "contradictoria":
            # Solo se revierte la diferencia introducida por la fase 2.1.
            if original["parish"].isna().iat[index] and before["parish"] == "Sangolquí":
                values["parish"] = None
                changes.append({"campo": "parish", "antes": before["parish"], "despues": None,
                                "motivo": "revertir_fase_2_1_por_contradiccion_confirmada"})
        for field in EDITABLE:
            output.at[index, field] = values[field]
        traced.append({"source": source, "listing_id": identifier, "estado": classify(values, conflicts, ambiguity, catalog),
                       "campos_contradictorios": sorted(conflicts), "campos_ambiguos": ambiguity,
                       "antes": before, "despues": {field: values[field] for field in EDITABLE},
                       "evidencia": list({tuple(e.items()): e for e in evidence}.values()),
                       "decisiones": decisions, "cambios": changes})

    def compare(before, after):
        return {"antes": coverage(before, catalog), "despues": coverage(after, catalog)}

    if not output[fixed].equals(baseline[fixed]) or not output.dtypes.equals(baseline.dtypes):
        raise ValueError("Cambios fuera de las columnas autorizadas.")
    report = {
        "dimensiones": list(output.shape), "entradas": paths,
        "estados": dict(Counter(r["estado"] for r in traced)),
        "propuestas_revisadas": sum(len(d["propuestas"]) for r in traced for d in r["decisiones"]),
        "campos_con_propuestas": sum(len(r["decisiones"]) for r in traced),
        "cambios": [{"source": r["source"], "listing_id": r["listing_id"], **c} for r in traced for c in r["cambios"]],
        "global": compare(baseline, output),
        "por_portal": {source: compare(group, output.loc[group.index]) for source, group in baseline.groupby("source")},
        "registros": traced,
    }
    output.to_csv(OUTPUT, index=False, encoding="utf-8")
    TRACE.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "registros"}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
