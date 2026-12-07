"""Audita los listados locales de iCasas y mide el mapeo al esquema Master."""

import json
import re
from collections import Counter, defaultdict
from math import isfinite
from urllib.parse import unquote, urlsplit

from bs4 import BeautifulSoup

from .extraer_plusvalia import (
    COLUMNS, PARISHES, ROOT, SECTORS, catalog_matches, clean_text,
    explicit_features, folded, safe_number, text_fragments, unique_match,
)


FOLDER = ROOT / "data" / "raw_html" / "icasas"
CARD = "ul.listAds > li.serp-snippet[id]"
# Las tarjetas de desarrollo pueden añadir un grupo hexadecimal al ID.
PUBLIC_ID = re.compile(r"[0-9a-f]+(?:-[0-9a-f]+){4,5}", re.I)
BUILT = re.compile(r"([\d.,\s]+)\s*m[²2]", re.I)
AMOUNT = r"(\d+(?:[.,]\d+)*)"
AREA_UNIT = r"(?:m2|metros cuadrados)"
SEARCHES = {
    "quito": {"localidades": ["alangasi", "amaguana", "conocoto", "guangopolo", "merced"], "anuncios": 500, "paginas": 17},
    "ruminahui": {"localidades": ["cotogchoa", "rumipamba", "sangolqui"], "anuncios": 172, "paginas": 6},
}


def node_text(node, selector):
    selected = node.select_one(selector)
    return selected.get_text(" ", strip=True) if selected else ""


def meta_content(node, selector):
    selected = node.select_one(selector)
    return selected.get("content", "") if selected else ""


def filename_page(path):
    match = re.search(r" - p[aá]gina (\d+) - ", path.name, re.I)
    return int(match[1]) if match else 1


def page_info(soup, path):
    # La URL de búsqueda y el enlace de la miga guardan el conjunto de
    # filtros. El título está escrito en singular y no identifica todos
    # los tipos ni las localidades elegidos.
    url = urlsplit(meta_content(soup, 'meta[property="og:url"]'))
    if url.scheme != "https" or url.netloc not in {"www.icasas.ec", "icasas.ec"}:
        raise ValueError("metadato og:url ajeno a iCasas")
    operation, types, city, locations, *suffix = unquote(url.path).strip("/").split("/")
    if suffix and (len(suffix) != 1 or not re.fullmatch(r"p_[1-9]\d*", suffix[0])):
        raise ValueError("sufijo de paginación inválido")
    page = int(suffix[0].removeprefix("p_")) if suffix else 1
    total = int(node_text(soup, "h1.titular").split()[0])
    scripts = [tag.string for tag in soup.select("script") if tag.string]
    active = {
        key: next((
            match[1] for script in scripts
            if (match := re.search(rf"\bvar\s+{key}\s*=\s*['\"]([^'\"]*)['\"]", script))
        ), None)
        for key in ("operationType", "decimalSeparator", "groupingSeparator")
    }
    breadcrumb = soup.select_one("ul.detail-pagination li:last-child a[href]")
    breadcrumb_path = urlsplit(breadcrumb["href"]).path if breadcrumb else ""
    base_path = url.path.rsplit("/", 1)[0] if suffix else url.path
    next_link = soup.select_one('link[rel="next"]')
    has_next = soup.select_one("ul.pagination > li.next") is not None
    next_path = urlsplit(next_link.get("href", "")).path if next_link else ""
    # Se cotejan número del nombre, metadato, paginador visible y enlace
    # local siguiente, sin abrir o solicitar ninguna ruta.
    checks = {
        "numero_nombre": page == filename_page(path),
        "paginador_dom": node_text(soup, "ul.pagination li.current") == str(page),
        "ruta_miga": unquote(breadcrumb_path) == unquote(base_path),
        "operacion_js": active["operationType"] == operation,
        "convencion_numerica": (active["decimalSeparator"], active["groupingSeparator"]) == (",", "."),
        "enlace_siguiente": next_link is None or (
            has_next and unquote(next_path) == f"{unquote(base_path)}/p_{page + 1}"
        ),
    }
    return city, page, total, operation, sorted(types.split(",")), sorted(locations.split(",")), has_next, next_link is not None, checks, scripts


def analytics(scripts):
    # gAListings se serializó como un objeto JSON literal en el HTML.
    # Se lee sin evaluar el JavaScript restante ni extraer item_name,
    # item_brand, contactos u otros campos ajenos a la auditoría.
    for script in scripts:
        match = re.search(r"\bvar\s+gAListings\s*=\s*", script)
        if match:
            values, _ = json.JSONDecoder().raw_decode(script[match.end():].lstrip())
            if not isinstance(values, dict) or not all(isinstance(v, dict) for v in values.values()):
                raise ValueError("gAListings no es un objeto con registros")
            return values
    raise ValueError("falta el objeto gAListings")


def public_path(card, public_id):
    # El ID público se verifica contra la ruta de la tarjeta, con la
    # consulta y el fragmento fuera de la comparación y de la salida.
    node = card.select_one("a.detail-redirection[href]")
    parts = urlsplit(node["href"]) if node else None
    if parts and PUBLIC_ID.fullmatch(public_id) and (
        (not parts.scheme and not parts.netloc) or
        (parts.scheme == "https" and parts.netloc in {"www.icasas.ec", "icasas.ec"})
    ) and parts.path == f"/propiedad/{public_id}":
        return parts.path
    return None


def icasas_number(value):
    # La convención de la página aplica solo al texto. Un JSON numérico
    # como 1.234 ya es un decimal y no se convierte a 1234.
    if type(value) in (int, float):
        return value if isfinite(value) else None
    if isinstance(value, str):
        text = value.strip()
        if re.fullmatch(r"[+-]?(?:\d+|\d{1,3}(?:\.\d{3})+)(?:,\d+)?", text):
            result = float(text.replace(".", "").replace(",", "."))
            return result if isfinite(result) else None
    return None


def icasas_area(value):
    number = icasas_number(value)
    return number if number is not None and number > 0 else None


def evidence_values(card, listing, public_id):
    # Solo se retienen temporalmente datos necesarios para contar cobertura.
    # El texto libre pasa por la misma depuración conservadora de Plusvalía.
    # Los valores de coordenadas y streetAddress jamás se consultan.
    title = node_text(card, 'h2.title[itemprop="name"]')
    description = node_text(card, 'p.description[itemprop="description"]')
    fragments = text_fragments(title) + text_fragments(description)
    evidence = [folded(part) for part in fragments]
    extras = explicit_features(fragments, {}, area_converter=icasas_area)
    locality = listing.get("item_category3", "").split("/")[0].strip()
    parish = next((name for name in PARISHES if folded(name) == folded(locality)), None)
    sector_set = catalog_matches(
        text_fragments(title, split_commas=False) + text_fragments(description, split_commas=False),
        SECTORS, "sector",
    )
    if locality in SECTORS:
        sector_set.add(locality)
    sector = next(iter(sector_set)) if len(sector_set) == 1 else None
    # Solo se acepta la primera parte geográfica del JSON si proviene
    # del catálogo. La cadena completa puede acompañarse de texto libre.
    location = sector or parish
    built_text = node_text(card, ".adCharacteristics .areaBuilt")
    built = BUILT.fullmatch(built_text)
    built_value = icasas_area(built[1].strip()) if built else None

    # La superficie total y los atributos de texto requieren etiquetas
    # expresas. Una medida sin tipo nunca se copia de areaBuilt.
    def measured(pattern, *, area=False):
        convert = icasas_area if area else lambda value: safe_number(value, integer=True)
        return unique_match(evidence, pattern, convert)

    total = measured(rf"\b(?:area|superficie)\s+total\s*(?:de|:)?\s*{AMOUNT}\s*{AREA_UNIT}\b", area=True)
    age = measured(r"\b(?:antiguedad\s*:?\s*(?:de )?)?(\d{1,3})\s+anos?\s+de\s+antiguedad\b")
    if age is None:
        age = measured(r"\bantiguedad\s*:?\s*(?:de )?(\d{1,3})\s+anos?\b")
    fee = unique_match(
        evidence, rf"\balicuota\s*:?\s*(?:de\s+)?(?:usd|us\$)\s*{AMOUNT}\b",
        lambda value: number if (number := icasas_number(value)) is not None and number >= 0 else None,
    )
    raw_price = listing.get("price")
    price = icasas_number(raw_price) if listing.get("currency") == "USD" else None
    kind = {"Casa": "casa", "Departamento": "departamento"}.get(listing.get("item_category"))
    return {
        **extras,
        "price_usd": price if price and price > 0 else None,
        "property_type": kind,
        "construction_m2": built_value,
        "bedrooms": safe_number(node_text(card, ".adCharacteristics .rooms"), integer=True),
        "bathrooms": safe_number(node_text(card, ".adCharacteristics .bathrooms"), integer=True),
        "parking": measured(r"\b(\d{1,2})\s+(?:estacionamientos?|parqueaderos?|garajes?)\b"),
        "location": location,
        "age_years": age,
        "source": "iCasas",
        "url": public_path(card, public_id),
        "extraction_date": "derivable al extraer",
        "total_m2": total,
        "unspecified_area_m2": None,
        "half_bathrooms": measured(r"\b(\d{1,2})\s+medios?\s+banos?\b"),
        "sector": sector,
        "parish": parish,
        "location_raw": locality if locality in PARISHES | SECTORS else None,
        "title": clean_text(title),
        "description": clean_text(description),
        "listing_id": public_id if PUBLIC_ID.fullmatch(public_id) else None,
        "hoa_fee_usd": fee,
    }


def inspect_cards(soup, scripts, search, page):
    state = analytics(scripts)
    cards = soup.select(CARD)
    dom_ids = Counter(card["id"] for card in cards)
    search["discrepancias"]["ids_dom_repetidos_en_pagina"] += sum(n - 1 for n in dom_ids.values())
    search["discrepancias"]["ids_solo_dom"] += len(dom_ids.keys() - state.keys())
    search["discrepancias"]["ids_solo_json"] += len(state.keys() - dom_ids.keys())
    for card in cards:
        listing = state.get(card["id"])
        if listing is None:
            search["exclusiones"]["sin_coincidencia_json"] += 1
            continue
        public_id = listing.get("item_id") or ""
        if PUBLIC_ID.fullmatch(public_id):
            search["ids"][public_id] += 1
            search["paginas_por_id"][public_id].append(page)
        cat, operation = listing.get("item_category"), listing.get("item_category2")
        search["categorias"][f"{cat} | {operation}"] += 1
        search["monedas"][str(listing.get("currency"))] += 1
        geo = card.select_one('span[itemprop="geo"]')
        if geo and all(geo.select_one(f'meta[itemprop="{axis}"][content]') is not None for axis in ("latitude", "longitude")):
            search["pares_coordenadas_dom"] += 1
        if cat not in {"Casa", "Departamento"}:
            search["exclusiones"]["desarrollo" if cat == "Desarrollo" else "otro_tipo"] += 1
            continue
        if operation != "venta":
            search["exclusiones"]["operacion_distinta_de_venta"] += 1
            continue
        values = evidence_values(card, listing, public_id)
        if values["price_usd"] is None or values["listing_id"] is None:
            search["exclusiones"]["precio_usd_o_id_invalido"] += 1
            continue
        search["candidatos"] += 1
        search["discrepancias"]["url_no_verificada"] += values["url"] is None
        for column in COLUMNS:
            search["cobertura"][column] += values[column] is not None
        search["ubicaciones"][values["parish"] or "(parroquia no confirmada)"] += 1
        # Se registran discrepancias agregadas entre campos independientes.
        # No se corrigen superficies ni se compara con el área del terreno
        # una construcción que puede tener varias plantas.
        visible_amount = re.search(AMOUNT + r"\s*\$", node_text(card, ".ad-data .price"))
        if visible_amount:
            search["discrepancias"]["precios_dom_json_comparados"] += 1
            search["discrepancias"]["precio_dom_json_distinto"] += (
                icasas_number(visible_amount[1]) != values["price_usd"]
            )
        if values["total_m2"] is not None:
            for column in ("construction_m2", "land_m2"):
                value = values[column]
                search["discrepancias"][f"{column}_supera_total"] += (
                    value is not None and value > values["total_m2"]
                )
    return len(cards), len(state)


def main():
    searches = defaultdict(lambda: {
        "paginas": [], "categorias": Counter(), "monedas": Counter(), "ids": Counter(),
        "paginas_por_id": defaultdict(list),
        "exclusiones": Counter(), "cobertura": Counter(), "ubicaciones": Counter(),
        "discrepancias": Counter(), "pares_coordenadas_dom": 0, "candidatos": 0,
    })
    errors = []
    files = sorted(p for p in FOLDER.rglob("*") if p.is_file() and p.suffix.lower() in {".html", ".htm"})
    for path in files:
        try:
            soup = BeautifulSoup(path.read_bytes(), "html.parser")
            city, page, total, op, types, locations, has_next, rel_next, checks, scripts = page_info(soup, path)
            search = searches[city]
            cards, json_count = inspect_cards(soup, scripts, search, page)
            search["paginas"].append({
                "archivo": path.name, "pagina": page, "total_anunciado": total, "operacion": op,
                "tipos": types, "localidades": locations, "siguiente": has_next,
                "metadato_rel_next": rel_next,
                "tarjetas": cards, "json": json_count, "verificaciones": checks,
            })
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as error:
            errors.append({"archivo": path.name, "error": type(error).__name__})
    all_ids = Counter()
    id_searches = Counter()
    for city, search in searches.items():
        rows = search["paginas"]
        rows.sort(key=lambda row: row["pagina"])
        expected = SEARCHES.get(city)
        if expected:
            search["paginacion_completa"] = (
                [r["pagina"] for r in rows] == list(range(1, expected["paginas"] + 1))
                and all(r["total_anunciado"] == expected["anuncios"] and all(r["verificaciones"].values())
                        and r["siguiente"] == (r["pagina"] < expected["paginas"]) for r in rows)
            )
            configurations = {(r["operacion"], tuple(r["tipos"]), tuple(r["localidades"])) for r in rows}
            search["filtros_consistentes"] = len(configurations) == 1
            search["localidades_esperadas_no_confirmadas"] = sorted(
                set(expected["localidades"]) - set.intersection(*(set(r["localidades"]) for r in rows))
            ) if rows else expected["localidades"]
        identifiers = search.pop("ids")
        pages_by_id = search.pop("paginas_por_id")
        all_ids.update(identifiers)
        id_searches.update(identifiers.keys())
        search["ids_distintos"] = len(identifiers)
        search["ids_publicos_repetidos"] = {key: pages_by_id[key] for key, n in identifiers.items() if n > 1}
        count = search["candidatos"]
        search["cobertura"] = {
            name: {"presentes": search["cobertura"][name],
                   "porcentaje": round(100 * search["cobertura"][name] / count, 2) if count else None}
            for name in COLUMNS
        }
    between = {key: all_ids[key] for key, n in id_searches.items() if n > 1}
    print(json.dumps({"html": len(files), "busquedas": searches, "ids_publicos_distintos": len(all_ids),
                      "repetidos_entre_busquedas": between, "errores": errors}, ensure_ascii=False, indent=2))
    return int(bool(errors) or not files)


if __name__ == "__main__":
    raise SystemExit(main())
