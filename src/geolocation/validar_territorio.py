"""Contrasta los casos geográficos pendientes con las fichas HTML locales."""

import json
from collections import Counter, defaultdict
from hashlib import sha256

from bs4 import BeautifulSoup

from ..scraping.inspeccionar_icasas import CARD as ICASAS_CARD, analytics, meta_content
from ..scraping.inspeccionar_plusvalia import CARD as PLUSVALIA_CARD, read_state
from .diagnostico_geografico import (
    BASELINE_PATH, REPORT_PATH, SPECIAL_ID, assess_field, assess_location, text_matches,
)
from .normalizar_ubicaciones import EDITABLE, INPUT_PATH, INTERIM, ROOT, load_catalog, structured_name


HTML_ROOT = ROOT / "data" / "raw_html"
TERRITORIAL_REPORT = INTERIM / "validacion_territorial_registro.json"
REFERENCES = (
    ("La Armenia", "Conocoto", "EPMMOP, intervención en dos calles",
     "https://epmmop.quito.gob.ec/movilidad-mas-segura-en-conocoto-cambia-el-sentido-de-dos-calles-clave-en-la-armenia/"),
    ("Mirasierra", "Alangasí", "Quito Informa, Parque de la Mujer",
     "https://quitoinforma.quito.gob.ec/2022/08/26/parque-de-la-mujer-de-mirasierra-mas-seguro-e-iluminado/"),
    ("La Colina Alta", "Sangolquí", "Municipio de Rumiñahui, centro de acopio",
     "https://www.ruminahui.gob.ec/ruminahui-fue-elegido-centro-de-acopio-para-abastecimiento-de-alimentos-en-pichincha/"),
    (None, "Fajardo", "Municipio de Rumiñahui, socialización de proyectos",
     "https://www.ruminahui.gob.ec/socializacion-de-proyectos-a-la-parroquia-fajardo/"),
)


def select_cases(records):
    # La unidad de revisión es anuncio y campo. Un anuncio puede aparecer
    # simultáneamente en el grupo por sector y en los candidatos medios.
    targets = {}
    for record in records:
        previous = record["valores_fase_2_1"]
        scopes = defaultdict(list)
        if previous["sector"] and not previous["parish"]:
            scopes["parish"].append("sector_registrado_sin_parroquia")
        for field, state in record["por_campo"].items():
            if not previous[field] and state["candidato_unico"] and state["confianza"] == "media":
                scopes[field].append("candidato_medio_fase_2_2")
        if record["listing_id"] == SPECIAL_ID:
            scopes["parish"].append("caso_prioritario")
        if scopes:
            targets[(record["source"], record["listing_id"])] = (record, dict(scopes))
    return targets


def structured_evidence(value, field, catalog):
    aliases, general, _ = catalog
    match = structured_name(value, aliases, general)
    if not match:
        return []
    name, kind = match
    return [{"campo": field, "nombre": name, "tipo": kind, "contexto": "estructurada",
             "metodo": "catalogo_exacto_html", "rotulo": None}]


def public_text(node, selector):
    selected = node.select_one(selector) if node is not None else None
    return selected.get_text(" ", strip=True) if selected is not None else ""


def plusvalia_evidence(card, posting, catalog):
    # Solo se recorren los nombres de la taxonomía pública. No se
    # inspeccionan el nodo address ni los campos de geolocalización.
    location = (posting.get("postingLocation") or {}).get("location")
    evidence = []
    for level in range(8):
        if not isinstance(location, dict):
            break
        field = "html_plusvalia.taxonomia" if level == 0 else f"html_plusvalia.taxonomia_padre_{level}"
        evidence.extend(structured_evidence(location.get("name"), field, catalog))
        location = location.get("parent")
    evidence.extend(structured_evidence(public_text(card, 'h4[data-qa="POSTING_CARD_LOCATION"]'),
                                        "html_plusvalia.rotulo_ubicacion", catalog))
    aliases, _, pattern = catalog
    for field in ("title", "descriptionNormalized"):
        evidence.extend(text_matches(posting.get(field), f"html_plusvalia.{field}", aliases, pattern))
    return evidence


def icasas_evidence(card, listing, catalog):
    # item_category3 es la jerarquía pública de la ficha. addressLocality
    # puede corroborarla, pero no se consulta streetAddress ni span.geo.
    locality, *_ = (listing.get("item_category3") or "").split("/")
    evidence = structured_evidence(locality, "html_icasas.item_category3", catalog)
    if card is not None:
        public_locality = meta_content(card, 'meta[itemprop="addressLocality"]')
        evidence.extend(structured_evidence(public_locality, "html_icasas.addressLocality", catalog))
    aliases, _, pattern = catalog
    for field, selector in (("title", 'h2.title[itemprop="name"]'),
                            ("description", 'p.description[itemprop="description"]')):
        evidence.extend(text_matches(public_text(card, selector), f"html_icasas.{field}", aliases, pattern))
    return evidence


def collect_html(targets, catalog):
    found = defaultdict(list)
    errors = []
    for path in sorted(HTML_ROOT.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in {".html", ".htm"}:
            continue
        if "icasas" in path.relative_to(HTML_ROOT).parts[:-1]:
            source = "iCasas"
        elif any("plusval" in component.casefold() for component in path.relative_to(HTML_ROOT).parts[:-1]):
            source = "Plusvalía"
        else:
            continue
        relative = path.relative_to(ROOT).as_posix()
        try:
            soup = BeautifulSoup(path.read_bytes(), "html.parser")
            if source == "Plusvalía":
                cards = {card["data-id"]: card for card in soup.select(PLUSVALIA_CARD)}
                matches = ((str(row["postingId"]), str(row["postingId"]), row) for row in read_state(soup))
                extract = plusvalia_evidence
            else:
                cards = {card["id"]: card for card in soup.select(ICASAS_CARD)}
                state = analytics([tag.string for tag in soup.select("script") if tag.string])
                matches = ((row["item_id"], internal, row) for internal, row in state.items())
                extract = icasas_evidence
            for listing_id, internal, row in matches:
                key = (source, listing_id)
                if key in targets:
                    card = cards.get(internal)
                    if card is None:
                        errors.append({"archivo": relative, "listing_id": listing_id, "motivo": "sin_tarjeta_dom"})
                        continue
                    evidence = extract(card, row, catalog)
                    evidence = list({tuple(item.items()): item for item in evidence}.values())
                    found[key].append({"archivo": relative, "evidencia": evidence})
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as error:
            errors.append({"archivo": relative, "motivo": type(error).__name__})
    return found, errors


def reference_notes(sector):
    # Las referencias municipales son contexto, nunca evidencia de un
    # anuncio. La Colina Alta no es un alias automático de La Colina.
    if sector == "La Colina":
        return [{"sector_referencia": "La Colina Alta", "parish": "Sangolquí",
                 "estado": "alcance_distinto_no_equivalente"}]
    return [{"sector_referencia": label, "parish": parish, "estado": "relacion_posible_no_generalizable"}
            for label, parish, _, _ in REFERENCES if label and label == sector]


def field_proposal(field, state, prior, evidence):
    name = state["candidato_unico"]
    structured = sorted({
        item["campo"] for item in evidence
        if item["nombre"] == name and item["metodo"] == "catalogo_exacto_html"
    })
    if state["estado"] == "contradiccion":
        classification = "contradictoria"
    elif state["estado"] == "ambiguo":
        classification = "ambigua"
    elif name and structured:
        classification = "verificada_en_ficha"
    elif name:
        classification = "posible_requiere_revision"
    else:
        classification = "sin_propuesta"
    return {
        "estado": classification, "valor_actual": prior,
        "valor_propuesto": name if not prior and classification in {
            "verificada_en_ficha", "posible_requiere_revision"
        } else None,
        "candidatos": state["candidatos"], "fuentes_estructuradas_html": structured,
        "motivos": state["motivos"],
    }


def assess_case(record, scope, appearances):
    prior = record["valores_fase_2_1"]
    evidence = record["evidencia"] + [
        item for appearance in appearances for item in appearance["evidencia"]
    ]
    evidence = list({tuple(item.items()): item for item in evidence}.values())
    sector = assess_field("sector", evidence)
    parish = assess_field("parroquia", evidence)
    fields = {"sector": sector, "parish": parish, "location": assess_location(sector, parish)}
    return {
        "source": record["source"], "listing_id": record["listing_id"], "grupos": scope,
        "sector_registrado": prior["sector"],
        "referencias_contextuales": reference_notes(prior["sector"]),
        "apariciones_html": appearances,
        "evidencia_fase_2_2": record["evidencia"],
        "campos": {field: field_proposal(field, fields[field], prior[field], evidence) for field in scope},
    }


def coverage_projection(records, cases):
    # Cada campo se cuenta una vez por anuncio. Se separa evidencia
    # verificada en ficha de posibles asignaciones que requieren revisión.
    totals = {}
    for field in EDITABLE:
        present = sum(bool(record["valores_fase_2_1"][field]) for record in records)
        proposals = Counter(case["campos"][field]["estado"] for case in cases
                            if field in case["campos"] and case["campos"][field]["valor_propuesto"] is not None)
        verified = proposals["verificada_en_ficha"]
        possible = proposals["posible_requiere_revision"]
        total = len(records)
        totals[field] = {
            "actual": present, "verificadas_en_ficha": verified, "posibles": possible,
            "potencial_verificadas": present + verified, "potencial_si_se_confirman_todas": present + verified + possible,
            "porcentaje_actual": round(100 * present / total, 2),
            "porcentaje_potencial": round(100 * (present + verified + possible) / total, 2),
        }
    return totals


def run_territorial_validation():
    diagnostic = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    # No se comparan revisiones de distintas versiones de la entrada.
    for path in (INPUT_PATH, BASELINE_PATH):
        key = path.relative_to(ROOT).as_posix()
        if sha256(path.read_bytes()).hexdigest() != diagnostic["entradas"].get(key):
            raise ValueError("El diagnóstico de fase 2.2 no coincide con los CSV actuales.")
    records = diagnostic["registros"]
    targets = select_cases(records)
    found, errors = collect_html(targets, load_catalog())
    cases = [assess_case(record, scopes, found.get(key, [])) for key, (record, scopes) in sorted(targets.items())]
    report = {
        "modo": "diagnostico_territorial", "asignaciones_aplicadas": 0,
        "dimensiones_entrada": diagnostic["dimensiones_entrada"], "entradas": diagnostic["entradas"],
        "referencias_aportadas_no_consultadas": [
            {"sector": sector, "parish": parish, "alcance": scope, "url": url}
            for sector, parish, scope, url in REFERENCES
        ],
        "anuncios_revisados": len(cases),
        "sin_html_individual": [{"source": source, "listing_id": identifier}
                                for source, identifier in sorted(targets.keys() - found.keys())],
        "conteo_por_grupo": dict(Counter(reason for case in cases for reasons in case["grupos"].values()
                                         for reason in reasons)),
        "estados_por_campo": {field: dict(Counter(case["campos"][field]["estado"] for case in cases
                                                 if field in case["campos"])) for field in EDITABLE},
        "cobertura_potencial": coverage_projection(records, cases),
        "errores_html": errors, "casos": cases,
    }
    TERRITORIAL_REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key in {
        "anuncios_revisados", "conteo_por_grupo", "estados_por_campo", "cobertura_potencial",
        "asignaciones_aplicadas",
    }}, ensure_ascii=False, indent=2))
    print(f"Registro: {TERRITORIAL_REPORT.relative_to(ROOT)}")
    return 0
