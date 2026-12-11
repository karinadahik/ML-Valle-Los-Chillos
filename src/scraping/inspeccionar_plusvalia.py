"""Auditoría local de las páginas HTML guardadas de Plusvalía."""

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from bs4 import BeautifulSoup


ROOT = Path(__file__).resolve().parents[2]
HTML_DIR = ROOT / "data" / "raw_html" / "plusvalia"
FILENAME = re.compile(r".+? - (?:Pagina (\d+) - )?Plusvalía\.html")
CARD = "div[data-id][data-posting-type][data-to-posting]"
WRAPPER = "div.postingsList-module__card-container"
LAYOUT = "postingCardLayout-module__posting-card-layout"
DOM_FIELDS = {
    "Precio visible": 'h2[data-qa="POSTING_CARD_PRICE"]',
    "Alícuota visible": '[data-qa="expensas"]',
    "Ubicación visible": 'h4[data-qa="POSTING_CARD_LOCATION"]',
    "Características visibles": (
        'h3[data-qa="POSTING_CARD_FEATURES"] '
        "span.postingMainFeatures-module__posting-main-features-span"
    ),
    "Descripción visible (nodo)": 'h2[data-qa="POSTING_CARD_DESCRIPTION"]',
}
CFT = {
    "CFT100": "Superficie total",
    "CFT101": "Superficie cubierta",
    "CFT2": "Habitaciones",
    "CFT3": "Baños",
    "CFT7": "Estacionamiento",
    "CFT4": "Medio baño",
    "CFT5": "Antigüedad",
}


def present(value):
    # Una cadena vacía es ausencia. Cero cuenta como valor observado:
    # su significado comercial se revisa aparte, sin imputar ausencias.
    return value is not None and (not isinstance(value, str) or bool(value.strip()))


def read_state(soup):
    # Solo se decodifica el objeto JSON inicial. El resto del script queda
    # sin ejecutar, al igual que cualquier recurso referenciado por el HTML.
    tag = soup.select_one("script#preloadedData")
    if tag is None:
        raise ValueError("falta script#preloadedData")
    _, assignment, payload = tag.get_text().partition("window.__PRELOADED_STATE__ =")
    if not assignment:
        raise ValueError("falta la asignación a window.__PRELOADED_STATE__")
    state, _ = json.JSONDecoder().raw_decode(payload.lstrip())
    postings = state["listStore"]["listPostings"]
    if not isinstance(postings, list) or not all(isinstance(p, dict) for p in postings):
        raise ValueError("listPostings no es una lista de objetos")
    return postings


def read_ld(soup, issues):
    # El total del portal se lee del listado, no de los bloques de cada
    # inmueble. Se registra cualquier JSON-LD inválido y se sigue leyendo.
    types = Counter()
    offers = []
    coverage = Counter({"Fecha de publicación": 0, "Ubicación JSON-LD": 0})
    entities = 0
    for index, tag in enumerate(soup.select('script[type="application/ld+json"]'), 1):
        try:
            block = json.loads(tag.get_text())
            kind = block["@type"]
            types[kind] += 1
            if kind == "RealEstateListing":
                entries = block["mainEntity"]
                if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
                    raise ValueError("mainEntity no es una lista de objetos")
                offers.append((int(block["offers"]["offerCount"]), len(entries)))
                entities += len(entries)
                coverage["Fecha de publicación"] += sum(present(e.get("datePosted")) for e in entries)
                coverage["Ubicación JSON-LD"] += sum(bool(e.get("contentLocation")) for e in entries)
        except (ValueError, KeyError, TypeError) as error:
            issues.append(f"bloque JSON-LD {index} inesperado ({type(error).__name__})")
    return types, offers, coverage, entities


def inspect_fields(postings, page, signatures):
    # Solo se cuentan campos explícitos. Se conservan metadatos de los CFT
    # para comparar su semántica, nunca valores de coordenadas o direcciones.
    coverage = Counter()
    types = Counter()
    flags = Counter()
    for posting in postings:
        kind = (posting.get("realEstateType") or {}).get("name")
        types[kind or "(sin tipo)"] += 1
        location = posting.get("postingLocation") or {}
        expenses = posting.get("expenses") or {}
        geo = location.get("postingGeolocation") or {}
        pair = geo.get("geolocation") or {}
        pair_present = all(present(pair.get(key)) for key in ("latitude", "longitude"))
        operations = posting.get("priceOperationTypes") or []
        prices = [price for op in operations for price in (op.get("prices") or [])]
        fields = {
            "postingId": present(posting.get("postingId")),
            "Precio (importe)": any(present(p.get("amount")) for p in prices),
            "Moneda del precio": any(present(p.get("currency")) for p in prices),
            "Operación": any(present((op.get("operationType") or {}).get("name")) for op in operations),
            "Tipo de inmueble": present(kind),
            "Ubicación general": present((location.get("location") or {}).get("name")),
            "Alícuota (importe)": present(expenses.get("amount")),
            "Moneda de alícuota": present(expenses.get("currency")),
            "Descripción JSON (presencia)": present(posting.get("descriptionNormalized")),
            "Antigüedad (clave independiente)": present(posting.get("antiquity")),
            "Par de coordenadas (presencia)": pair_present,
        }
        coverage.update({name: int(found) for name, found in fields.items()})
        flags["Alícuota con importe cero"] += expenses.get("amount") in (0, "0")
        flags["Par con visibilidad nula"] += pair_present and geo.get("visibility") is None
        features = posting.get("mainFeatures") or {}
        for code in CFT:
            feature = features.get(code) or {}
            value = present(feature.get("value"))
            limits = all(present(feature.get(key)) for key in ("minValue", "maxValue"))
            coverage[f"{code} escalar"] += value
            coverage[f"{code} escalar o rango"] += value or limits
            if feature:
                signature = (feature.get("label"), feature.get("measure"))
                signatures[code][signature][kind or "(sin tipo)"].add(page)
    return coverage, types, flags


def print_coverage(title, counts, total):
    print(f"\n{title} (denominador: {total})")
    for field, count in counts.items():
        percentage = f"{count / total:.2%}" if total else "n/d"
        print(f"  {field}: {count} ({percentage})")


def main():
    issues = []
    pages = []
    # Si un HTML no cumple la convención, se informa por nombre. Más abajo
    # también se detectan páginas ausentes o repetidas, incluso si hay 11 archivos.
    for path in sorted(HTML_DIR.iterdir() if HTML_DIR.is_dir() else ()):
        if path.is_file() and path.suffix.lower() in {".html", ".htm"}:
            match = FILENAME.fullmatch(path.name)
            if match:
                pages.append((int(match[1] or 1), path))
            else:
                issues.append(f"HTML con nombre sin número reconocible: {path.name}")
    pages.sort()
    if [page for page, _ in pages] != list(range(1, 12)):
        issues.append("el inventario no contiene exactamente una copia de cada página 1–11")

    global_dom, global_json = Counter(), Counter()
    dom_locations, json_locations = defaultdict(list), defaultdict(list)
    dom_coverage, json_coverage, categories, kinds, flags = (
        Counter(), Counter(), Counter(), Counter(), Counter()
    )
    signatures = defaultdict(lambda: defaultdict(lambda: defaultdict(set)))
    json_shapes = Counter()
    portal_totals = Counter()
    ld_coverage = Counter()
    ld_entities = 0
    print("Pág | bytes | DOM | JSON | PROPERTY | DEVELOPMENT | Casas | Deptos | IDs iguales")

    for page, path in pages:
        try:
            data = path.read_bytes()
        except OSError as error:
            issues.append(f"página {page}: error de lectura en {path.name} ({type(error).__name__})")
            continue

        soup = BeautifulSoup(data, "html.parser")
        cards = soup.select(CARD)
        wrappers = soup.select(WRAPPER)
        if not cards or len(cards) != len(wrappers) or any(
            card.find_parent(class_="postingsList-module__card-container") is None
            or LAYOUT not in card.get("class", [])
            for card in cards
        ) or any(len(wrapper.select(CARD)) != 1 for wrapper in wrappers):
            issues.append(f"página {page}: contenedores o tarjetas DOM inesperados")
        by_id = Counter(card["data-id"] for card in cards if present(card["data-id"]))
        global_dom.update(by_id)
        for identifier in by_id:
            dom_locations[identifier].append(path.name)
        by_category = Counter(card["data-posting-type"] for card in cards)
        categories.update(by_category)
        if by_category.keys() - {"PROPERTY", "DEVELOPMENT"} or by_id.total() != len(cards):
            issues.append(f"página {page}: tipo de tarjeta inesperado o ID DOM vacío")
        dom_counts = Counter({
            field: sum(card.select_one(selector) is not None for card in cards)
            for field, selector in DOM_FIELDS.items()
        })
        dom_counts["ID DOM"] = by_id.total()
        for attr in ("data-posting-type", "data-to-posting"):
            dom_counts[attr] = sum(present(card[attr]) for card in cards)
        dom_coverage.update(dom_counts)

        page_issues = []
        ld_types, offers, ld_fields, entity_count = read_ld(soup, page_issues)
        ld_coverage.update(ld_fields)
        ld_entities += entity_count
        portal_totals.update(total for total, _ in offers)
        if len(offers) != 1 or any(count != len(cards) for _, count in offers):
            page_issues.append("listado JSON-LD ausente, repetido o con mainEntity de otro tamaño")
        if not {"RealEstateListing", "Organization"} <= ld_types.keys() or ld_types["House"] + ld_types["Apartment"] != len(cards):
            page_issues.append("tipos o conteos JSON-LD inesperados")

        json_count = None
        page_kinds = Counter()
        same = None
        try:
            postings = read_state(soup)
            json_count = len(postings)
            json_shapes.update(tuple(sorted(posting)) for posting in postings)
            by_state_id = Counter(
                str(p["postingId"]) for p in postings if present(p.get("postingId"))
            )
            global_json.update(by_state_id)
            for identifier in by_state_id:
                json_locations[identifier].append(path.name)
            same = by_id == by_state_id and by_id.total() == len(cards) == len(postings)
            if not same:
                page_issues.append(
                    f"IDs DOM/JSON distintos: solo DOM {sorted(by_id.keys() - by_state_id.keys())}; "
                    f"solo JSON {sorted(by_state_id.keys() - by_id.keys())}; "
                    f"IDs con distinta frecuencia {sum(by_id[i] != by_state_id[i] for i in by_id.keys() | by_state_id.keys())}"
                )
            for source, counts in (("DOM", by_id), ("JSON", by_state_id)):
                repeated = {i: n for i, n in counts.items() if n > 1}
                if repeated:
                    page_issues.append(f"IDs repetidos dentro de la página ({source}): {repeated}")
            totals, page_kinds, page_flags = inspect_fields(postings, page, signatures)
            json_coverage.update(totals)
            kinds.update(page_kinds)
            flags.update(page_flags)
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            page_issues.append(f"estado precargado o campos inesperados ({type(error).__name__})")

        issues.extend(f"página {page}: {message}" for message in page_issues)
        print(
            f"{page:>3} | {len(data)} | {len(cards)} | {json_count} | "
            f"{by_category['PROPERTY']} | {by_category['DEVELOPMENT']} | "
            f"{page_kinds['Casas']} | {page_kinds['Departamentos']} | {same}"
        )
        print(f"    JSON-LD: {dict(ld_types)}; (offerCount, mainEntity): {offers}")

    print(f"\nTotales por tipo de tarjeta: {dict(categories)}")
    print(f"Totales por tipo de inmueble: {dict(kinds)}")
    print(f"Esquemas de claves de primer nivel en listPostings: {len(json_shapes)}")
    if len(json_shapes) != 1:
        issues.append("no hay un único esquema de claves de primer nivel en listPostings")
    for source, locations in (("DOM", dom_locations), ("JSON", json_locations)):
        repeated = {i: names for i, names in locations.items() if len(names) > 1}
        print(f"IDs repetidos entre archivos ({source}): {len(repeated)}")
        for identifier, names in sorted(repeated.items()):
            print(f"  {identifier}: {', '.join(names)}")
    print(f"Filas DOM: {categories.total()}; IDs DOM distintos: {len(global_dom)}")
    print(f"IDs JSON distintos: {len(global_json)}")
    print(f"Totales anunciados (frecuencia): {dict(portal_totals)}")
    for advertised in portal_totals:
        print(f"Diferencia DOM frente a {advertised}: {categories.total() - advertised:+d}")

    # Los porcentajes describen tarjetas y registros auditados, sin eliminar
    # desarrollos ni duplicados. Se separan fuentes y formatos de valor.
    print_coverage("Cobertura DOM por tarjeta (presencia de nodo)", dom_coverage, categories.total())
    print_coverage("Cobertura JSON por registro (presencia de valor)", json_coverage, kinds.total())
    print_coverage("Cobertura JSON-LD por entrada de mainEntity", ld_coverage, ld_entities)
    print(f"\nConteos de valores ambiguos: {dict(flags)}")
    print("\nEtiquetas y unidades CFT por tipo y página:")
    for code, variants in signatures.items():
        for (label, unit), by_kind in variants.items():
            print(f"  {code}: {label!r}, unidad {unit!r}: { {k: sorted(v) for k, v in by_kind.items()} }")
    print("\nIncidencias de lectura o estructura:")
    for issue in issues:
        print(f"  {issue}")
    if not issues:
        print("  Ninguna.")
    return 1 if issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
