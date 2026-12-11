"""Extracción local de Plusvalía en modo piloto o completo."""

import argparse
import hashlib
import json
import re
from collections import Counter
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from unicodedata import normalize
from urllib.parse import unquote, urlsplit
from zoneinfo import ZoneInfo

import pandas as pd
from bs4 import BeautifulSoup

from .inspeccionar_plusvalia import CARD, FILENAME, HTML_DIR, ROOT, read_state


COLUMNS = [
    "price_usd", "property_type", "construction_m2", "land_m2", "bedrooms",
    "bathrooms", "parking", "location", "age_years", "source", "url",
    "extraction_date", "total_m2", "unspecified_area_m2", "half_bathrooms",
    "sector", "parish", "location_raw", "title", "description", "listing_id",
    "hoa_fee_usd", "floors", "private_community", "security", "garden",
    "property_condition",
]
AREAS = {"construction_m2": "CFT101", "total_m2": "CFT100"}
COUNTS = {
    "bedrooms": "CFT2", "bathrooms": "CFT3", "parking": "CFT7",
    "half_bathrooms": "CFT4",
}
FLOATS = {"price_usd", "hoa_fee_usd", "land_m2", "unspecified_area_m2", *AREAS}
INTS = {"age_years", "floors", "private_community", "security", "garden", *COUNTS}
PROPERTY_TYPES = {"Casas": "casa", "Departamentos": "departamento"}
PARISHES = {
    "Conocoto", "Alangasí", "Amaguaña", "Guangopolo", "La Merced", "Píntag",
    "Sangolquí", "San Rafael", "San Pedro de Taboada", "Cotogchoa",
    "Rumipamba", "Fajardo",
}
SECTORS = {"La Armenia", "Mirasierra", "La Colina"}
LOCALITIES = PARISHES | SECTORS
URL_PREFIXES = {"veclcain", "veclapin"}
# Solo se permite vocabulario descriptivo genérico. Los nombres geográficos
# autorizados se añaden como palabras conocidas. No se adivina si una palabra
# desconocida es un nombre, un proyecto o parte de una dirección privada.
SAFE_WORDS = set("""
    a acogedor acogedora amplia amplio areas baños baño casa casas con como
    comoda comodo de del departamento departamentos dormitorio dormitorios
    dos el en es esquina estacionamiento estudio excelente junto la las
    hermosa hermoso hasta independiente jardin jardines los lindo linda
    m m2 metros moderna moderno nueva nuevo oportunidad para patio piso pisos
    planta plantas por principal primer propiedad remodelada remodelado sala
    sector segundo sin suites suite terraza tres un una unidades venta vende
    se vista y conjunto privado privada urbanizacion residencial totalmente
    estrenar balcon habitacion habitaciones parqueadero parqueaderos preciosa
    precioso espectacular chillos quito sur valle ecuador piscina cocina comedor
    bodega lavanderia estudio terraza cubierta construccion construida terreno
    construidos banos bano balcon jardin jardines dentro ubicada ubicado
    ubicacion vive vivenda vivienda distribuida distribucion dispone cuenta
    incluye espacios espacio acabados vehiculos vehiculo area anos ano antiguedad
    habitaciones habitacion dormitorios dormitorio seguridad vigilancia
    guardiania cerrada cerrado nuevo nueva estrenar unico unica estilo iluminacion
    natural cuarto dormitorios master walk closet closets sala familiar
    comercial cerca cercania negociable credito entrega inmediata vista niveles
    armada equipada remodelacion remodelada reformada excelente estado conservacion
    remodelado impecable seminueva seminuevo mantenimiento servicios guardiania
    semiamoblado amoblado acceso controlado comun comunal juegos infantil
    exterior interior frontal lateral posterior sociales social doble abierta
    americano americana ventas vendo vendo oferta opcion estrene listo lista
    primer primera segunda tercero principal acogedora amplia
    verdes verde norte centro pichincha armenia mirasierra inmobiliaria
    vendo vendemos hectareas metraje distribuido ubicada ofrecemos oferta
    oportunidad excelente exclusivo exclusiva luminoso luminosa valles
    comercial comercializacion condiciones acabados acabada equipado
    equipados ideal familia residencias ciudad calidad condominio amenidades
    comedor equipada construccion bano frente servicio servicios de
""".split())
RAW_DIR = ROOT / "data" / "raw"
MODES = {"piloto": (2, "plusvalia_piloto"), "completo": (None, "plusvalia_raw")}


def page_metadata(path, page):
    # Lee la paginación publicada en el HTML sin ejecutar JavaScript.
    # Los enlaces visibles muestran una ventana, no el total de páginas.
    soup, _ = read_html(path)
    tag = soup.select_one("script#preloadedData")
    try:
        payload = tag.get_text().partition("window.__PRELOADED_STATE__ =")[2]
        state, _ = json.JSONDecoder().raw_decode(payload.lstrip())
        paging = state["listStore"]["paging"]
        total, limit, declared, current = (
            paging[key] for key in ("total", "limit", "totalPages", "currentPage")
        )
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise ValueError(f"Página {page}: no se pudo leer listStore.paging.") from error
    if any(type(value) is not int or value < 1 for value in (total, limit, declared, current)):
        raise ValueError(f"Página {page}: valores de paginación inválidos.")
    expected = (total + limit - 1) // limit
    if declared != expected:
        raise ValueError(f"Página {page}: totalPages={declared}, pero {total} anuncios a {limit} por página requieren {expected}.")
    active = soup.select(".paging-module__page-item-current[data-qa]")
    if current != page or (active and [tag["data-qa"] for tag in active] != [f"PAGING_{page}"]):
        raise ValueError(f"Página {page}: el nombre del archivo y la paginación interna no coinciden.")
    return total, limit, expected


def input_paths(last_page, folder=HTML_DIR):
    # El piloto conserva sus dos páginas. En modo completo se calcula el
    # inventario esperado a partir del portal, incluso si falta la última.
    pages = {}
    for path in sorted(folder.glob("*.html")):
        match = FILENAME.fullmatch(path.name)
        if not match:
            if last_page is None:
                raise ValueError(f"HTML sin numeración reconocida: {path.name}.")
            continue
        page = int(match[1] or 1)
        if last_page is None or 1 <= page <= last_page:
            pages.setdefault(page, []).append(path)
    repeated = sorted(page for page, matches in pages.items() if len(matches) > 1)
    if repeated:
        raise ValueError(f"Páginas con más de un HTML: {repeated}.")
    if last_page is None:
        if not pages:
            raise ValueError("No hay HTML de Plusvalía para validar la paginación.")
        first = min(pages)
        reference = page_metadata(pages[first][0], first)
        last_page = reference[2]
        # Comparar todos los metadatos evita aceptar archivos de búsquedas
        # con totales distintos o una página renombrada como otra.
        for page in sorted(pages.keys() - {first}):
            if page_metadata(pages[page][0], page) != reference:
                raise ValueError(f"Página {page}: total o tamaño de página distinto del resto de la búsqueda.")
    expected = set(range(1, last_page + 1))
    missing = sorted(expected - pages.keys())
    extra = sorted(pages.keys() - expected)
    if missing or extra:
        raise ValueError(f"Páginas esperadas: 1–{last_page}; faltantes: {missing}; fuera de rango: {extra}.")
    return [(page, pages[page][0]) for page in range(1, last_page + 1)]


def read_html(path):
    # El hash se calcula sobre los mismos bytes que se analizan. Beautiful Soup
    # lee el marcado, sin ejecutar scripts ni abrir recursos externos.
    data = path.read_bytes()
    return BeautifulSoup(data, "html.parser"), hashlib.sha256(data).hexdigest()


def listing_key(value):
    # Limita el identificador exportable al formato numérico observado,
    # pero lo mantiene como texto para conservar sus dígitos exactos.
    text = str(value)
    if re.fullmatch(r"[0-9]+", text):
        return text
    raise ValueError("Identificador fuera del formato esperado.")


def match_cards(soup, postings, duplicates, page):
    # Conserva el orden del DOM, pero enlaza por ID y verifica cardinalidad
    # para detectar duplicados o registros desalineados antes de exportar.
    cards = [(listing_key(card["data-id"]), card) for card in soup.select(CARD)]
    state_rows = [(listing_key(p["postingId"]), p) for p in postings]
    by_id = dict(state_rows)
    identifiers = {key for key, _ in cards}
    if len(identifiers) != len(cards) or len(by_id) != len(postings):
        for source, records in (("DOM", cards), ("JSON", state_rows)):
            for identifier, count in Counter(key for key, _ in records).items():
                if count > 1:
                    duplicates.append({
                        "pagina": page, "listing_id": identifier, "origen": source, "apariciones": count,
                    })
        raise ValueError("Identificadores duplicados dentro de la página.")
    if not identifiers or identifiers != by_id.keys():
        raise ValueError("Los identificadores del DOM y del estado JSON no coinciden.")
    return [(key, card, by_id[key]) for key, card in cards]


def safe_number(value, *, integer=False):
    # Decimal evita aceptar notación de miles, rangos o texto de presentación
    # como si fueran importes. Los conteos necesitan valores enteros.
    if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
        return None
    raw = str(value).strip()
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", raw):
        return None
    try:
        number = Decimal(raw)
    except InvalidOperation:
        return None
    if number > Decimal("1e15") or (integer and number != number.to_integral_value()):
        return None
    return int(number) if integer else float(number)


def positive_area(value):
    # Cero y las superficies negativas no son medidas válidas. Para texto
    # localizado se exige agrupación completa de tres dígitos y se aceptan
    # decimales de uno o dos dígitos. Cualquier otra sintaxis queda nula.
    if isinstance(value, str):
        text = value.strip()
        formats = (
            (r"[1-9]\d{0,2}(?:\.\d{3})+(?:,\d{1,2})?", ".", ","),
            (r"[1-9]\d{0,2}(?:,\d{3})+(?:\.\d{1,2})?", ",", "."),
            (r"[1-9]\d{0,2}(?:[ \u00a0\u202f]\d{3})+(?:[.,]\d{1,2})?", " ", ","),
        )
        for pattern, grouping, decimal in formats:
            if re.fullmatch(pattern, text):
                text = text.replace("\u00a0", " ").replace("\u202f", " ")
                value = text.replace(grouping, "").replace(decimal, ".")
                break
        else:
            if not re.fullmatch(r"(?:0|[1-9]\d*)(?:[.,]\d{1,2})?", text):
                return None
            value = text.replace(",", ".")
    result = safe_number(value)
    return result if result is not None and result > 0 else None


def sale_price(posting):
    operations = [
        item for item in posting.get("priceOperationTypes") or []
        if (item.get("operationType") or {}).get("name") == "Venta"
    ]
    if not operations:
        return None, "sin_operacion_de_venta"
    prices = [price for item in operations for price in item.get("prices") or []]
    usd = [price for price in prices if price.get("currency") == "USD"]
    if len(usd) != 1:
        return None, "precio_usd_ausente_o_multiple"
    amount = safe_number(usd[0].get("amount"))
    if amount is None or amount <= 0:
        return None, "precio_usd_no_escalar_o_invalido"
    return amount, None


def folded(text):
    return "".join(ch for ch in normalize("NFKD", text.casefold()) if not 0x300 <= ord(ch) <= 0x36F)


SAFE_TERMS = SAFE_WORDS | {word for name in LOCALITIES for word in folded(name).split()}
UNITS = r"m[2²]|metros cuadrados|habitacion(?:es)?|dormitorios?|banos?|plantas?|pisos?|estacionamientos?|parqueaderos?|anos?"
NUMBER = r"(?<![\d.,/+\-])\d+(?:[.,]\d+)*(?:[ \u00a0\u202f]\d{3}(?:[.,]\d{1,2})?)*(?![\d.,/\-])"
PRIVATE_CONTEXT = re.compile(
    r"\b(?:contact[oa]\w*|asesor\w*|telefono\w*|llam\w*|whatsapp|"
    r"correo|calle|avenida|manzana|direccion|referencia|lote\s+(?:nro|numero|\d))\b"
)
WEAK_CONTEXT = re.compile(r"\b(?:cerca|cercano|cercana|minutos|frente|junto|hacia|via|incluira|podria|proyectad[oa]|opcional|posibilidad|planos)\b")


def safe_fragment(text, slug=False):
    # Un número se publica solo asociado a una unidad inmobiliaria o de
    # antigüedad. Las direcciones, contactos y demás tokenización desconocida
    # hacen fallar el fragmento completo, aunque el resto parezca seguro.
    plain = folded(text)
    if PRIVATE_CONTEXT.search(plain) or not re.fullmatch(r"[a-z0-9 ,.!¿?¡():/+-]+", plain):
        return False
    if slug:
        plain = re.sub(r"\b24\s*[/-]\s*7\b(?=\s+(?:seguridad|vigilancia))", "", plain)
    plain = re.sub(rf"\b{NUMBER}\s*(?:{UNITS})\b", "", plain)
    return bool(re.search(r"[a-z]", folded(text))) and not re.search(r"\d", plain) and (
        set(re.findall(r"[a-z]+", plain)) <= SAFE_TERMS
    )


def text_fragments(text, *, split_commas=True):
    if not isinstance(text, str) or not text.strip():
        return []
    # El portal puede insertar espacios después del separador de miles.
    # Se recompone el número antes de segmentar, solo si termina en una
    # unidad de superficie y cada grupo extra tiene tres dígitos.
    visible = BeautifulSoup(text, "html.parser").get_text("\n") if "<" in text else text
    visible = re.sub(
        r"(?<=\d)([.,])[ \t\u00a0\u202f]+(?=\d{3}(?:[.,]\d+)*\s*(?:m[²2]|metros cuadrados)\b)",
        r"\1", visible, flags=re.IGNORECASE,
    )
    separators = r"\r?\n|[;•|]+|(?<=[.!?])\s+"
    if split_commas:
        separators += r"|,(?!\d)"
    return [
        fragment.strip(" -\t")
        for fragment in re.split(separators, visible)
        if fragment.strip(" -\t")
    ]


def clean_text(text):
    fragments = [fragment for fragment in text_fragments(text) if safe_fragment(fragment)]
    return ". ".join(part.rstrip(".") for part in fragments) or None


def listing_url(card, identifier):
    # La ruta debe existir en la tarjeta y terminar con su ID exacto.
    # Canonicaliza el dominio, descarta rastreo y valida todo el slug; no
    # se inventa un enlace basado solo en el identificador.
    parts = urlsplit(card["data-to-posting"])
    if (parts.scheme or parts.netloc) and (
        parts.scheme != "https" or parts.netloc.lower() not in {"plusvalia.com", "www.plusvalia.com"}
    ):
        return None
    path = unquote(parts.path)
    match = re.fullmatch(rf"/propiedades/clasificado/([\w-]+)-{identifier}\.html", path)
    if match:
        prefix, _, slug = match[1].partition("-")
        if prefix in URL_PREFIXES and safe_fragment(slug.replace("-", " "), slug=True):
            return "https://www.plusvalia.com" + parts.path
    return None


def catalog_matches(fragments, catalog, label):
    # Una localidad en una lista de servicios o como referencia de cercanía
    # no identifica el inmueble. Solo se aceptan anclajes de localización.
    matches = set()
    for name in catalog:
        locality = re.escape(folded(name))
        direct = (
            rf"(?:{label}|ubicad[oa]s?\s+en|localizad[oa]s?\s+en|"
            r"(?:casa|departamento|venta)\s+en)"
        )
        # Se permite una localidad tras el barrio subordinado en una
        # afirmación de ubicación, o tras una urbanización explícita.
        context = rf"(?:{direct}\s*:?\s*|ubicad[oa]s?\s+en\s+[a-z ]{{1,45}},\s*"
        context += r"|(?:dentro de|en)\s+la\s+urbanizacion\s+)" if label == "sector" else ")"
        for fragment in fragments:
            text = folded(fragment)
            for match in re.finditer(rf"\b{context}{locality}\b", text):
                left = text[max(0, match.start() - 30):match.end()]
                if not WEAK_CONTEXT.search(left):
                    matches.add(name)
    return matches


def location_fields(posting, fragments):
    # Se evalúan los nombres públicos de la taxonomía y el catálogo oficial.
    # Nunca se accede a address ni a postingGeolocation.
    node = (posting.get("postingLocation") or {}).get("location") or {}
    name = node.get("name")
    parents = set()
    parent = node.get("parent")
    while isinstance(parent, dict):
        parents.add(parent.get("name"))
        parent = parent.get("parent")
    if parents & {"Guayas", "Manabí", "Azuay"} or name in {"Guayaquil", "Manta", "Cuenca"}:
        return None, None, None, None, "ubicacion_inequivocamente_fuera"
    official = {value for value in LOCALITIES if name and folded(name) == folded(value)}
    sectors = (official & SECTORS) | catalog_matches(fragments, SECTORS, "sector")
    parishes = (official & PARISHES) | catalog_matches(fragments, PARISHES, "parroquia")
    sector = next(iter(sectors)) if len(sectors) == 1 else None
    parish = next(iter(parishes)) if len(parishes) == 1 else None
    raw = "Los Chillos, Quito" if name == "Los Chillos" and "Quito" in parents else next(iter(official), None)
    if len(sectors) > 1 or len(parishes) > 1:
        status = "referencias_geograficas_en_conflicto"
    elif sector or parish:
        status = "localidad_explicita_pendiente_validacion"
    else:
        status = "los_chillos_general" if raw else "ubicacion_ambigua"
    return sector or parish or (raw and raw.split(",")[0]), raw, sector, parish, status


def unique_match(fragments, pattern, convert):
    # Ante valores explícitos contradictorios se conserva el nulo.
    values = {
        convert(next(value for value in match.groups() if value is not None))
        for fragment in fragments
        for match in re.finditer(pattern, fragment)
    } - {None}
    return next(iter(values)) if len(values) == 1 else None


def explicit_binary(fragments, phrase):
    evidence = set()
    for fragment in fragments:
        for match in re.finditer(rf"\b(?:{phrase})\b", fragment):
            before = fragment[:match.start()]
            if re.search(r"\b(?:sin|no (?:tiene|hay|dispone de|cuenta con))\s+(?:un[ao]?\s+)?$", before):
                evidence.add(0)
            elif not re.search(r"\b(?:sin|no|falta)\b[^.!?]*$", before):
                evidence.add(1)
    return next(iter(evidence)) if len(evidence) == 1 else None


def explicit_features(fragments, age, *, area_converter=positive_area):
    # Se extraen solo afirmaciones breves y cuantificadas para el inmueble.
    # Los candidatos a contacto o dirección no se exportan como texto.
    evidence = [
        folded(fragment) for fragment in fragments
        if not WEAK_CONTEXT.search(folded(fragment))
    ]
    area_unit = r"(?:m2|metros cuadrados)"
    land_evidence = [
        fragment for fragment in evidence
        if not re.search(r"\d\s*(?:-|a|hasta)\s*\d", fragment)
        # La superficie de un proyecto, área común o urbanización no
        # acredita terreno propio de la vivienda anunciada.
        and not re.search(r"\b(?:proyecto|area(?:s)? comun(?:es)?|terreno comunal)\b", fragment)
    ]
    land = unique_match(
        land_evidence,
        rf"\b(?:area (?:de |del )?)?(?:terreno|lote)\s*(?::|de|=)?\s*({NUMBER})\s*{area_unit}\b"
        rf"|\b({NUMBER})\s*{area_unit}\s+(?:de|del)\s+terreno\b",
        area_converter,
    )
    floors = unique_match(
        evidence, r"\b(?:de|en|tiene|distribuid[oa] en|consta de)\s+([1-9]|una|dos|tres|cuatro)\s+plantas?\b",
        lambda value: {"una": 1, "dos": 2, "tres": 3, "cuatro": 4}.get(value) or safe_number(value, integer=True),
    )
    age_value = safe_number(age.get("value"), integer=True)
    age_text_before = unique_match(
        evidence, r"\bantiguedad\s*(?::|de)?\s*(\d{1,3})\s+anos?\b",
        lambda value: safe_number(value, integer=True),
    )
    age_text_after = unique_match(
        evidence, r"\b(\d{1,3})\s+anos?\s+de\s+(?:antiguedad|construccion)\b",
        lambda value: safe_number(value, integer=True),
    )
    age_evidence = {age_text_before, age_text_after} - {None}
    condition = unique_match(
        evidence, r"\b((?:excelente|buen|regular|mal)\s+estado)(?:\s+de conservacion)?\b"
        r"|\b(?:casa|departamento|propiedad|vivienda)\b.{0,30}?\b(a estrenar|remodelad[oa])\b",
        lambda value: value,
    )
    return {
        "land_m2": land, "floors": floors, "property_condition": condition,
        "private_community": explicit_binary(evidence, r"conjunto\s+(?:privado|cerrado)"),
        "security": explicit_binary(evidence, r"(?:seguridad|vigilancia|guardiania)\s+(?:privada|permanente|24(?:\s*/\s*7|\s+horas?)?)"),
        "garden": explicit_binary(evidence, r"jardin(?:es)?(?!\s+(?:comunal|comunitario|publico|botanico|infantil))"),
        "age_years": age_value if age.get("measure") in {"año", "años"} or (
            age_value is not None and age_evidence == {age_value}
        ) else None,
    }


def surface_issues(row):
    # Una diferencia es una alerta para revisión. Los valores originales
    # se mantienen, y terreno no se compara con construcción de varios pisos.
    total = row["total_m2"]
    if total is None:
        return []
    return [
        {"campo": field, "valor_m2": row[field], "total_m2": total, "motivo": "supera_superficie_total"}
        for field in ("construction_m2", "land_m2")
        if row[field] is not None and row[field] > total
    ]


def extract_listing(identifier, card, posting, execution_date):
    if card["data-posting-type"] != "PROPERTY":
        return None, "desarrollo" if card["data-posting-type"] == "DEVELOPMENT" else "tipo_tarjeta_no_elegible"
    kind = PROPERTY_TYPES.get((posting.get("realEstateType") or {}).get("name"))
    if kind is None:
        return None, "tipo_inmueble_no_elegible"
    price, reason = sale_price(posting)
    if reason:
        return None, reason
    title = posting.get("title")
    description = posting.get("descriptionNormalized")
    fragments = text_fragments(title) + text_fragments(description)
    geo_fragments = text_fragments(title, split_commas=False) + text_fragments(
        description, split_commas=False
    )
    location, location_raw, sector, parish, location_status = location_fields(posting, geo_fragments)
    if location_status == "ubicacion_inequivocamente_fuera":
        return None, location_status

    features = posting.get("mainFeatures") or {}
    expenses = posting.get("expenses") or {}
    row = dict.fromkeys(COLUMNS)
    row.update(
        price_usd=price, property_type=kind, location=location,
        location_raw=location_raw, source="Plusvalía", extraction_date=execution_date,
        listing_id=identifier, url=listing_url(card, identifier),
        title=clean_text(title), description=clean_text(description),
        sector=sector, parish=parish,
        hoa_fee_usd=safe_number(expenses.get("amount")) if expenses.get("currency") == "USD" else None,
    )
    for field, code in AREAS.items():
        feature = features.get(code) or {}
        if feature.get("measure") == "m²":
            # En el JSON el separador decimal es el punto y la unidad se
            # declara aparte. No se reinterpretan decimales como miles.
            value = safe_number(feature.get("value"))
            row[field] = value if value is not None and value > 0 else None
    for field, code in COUNTS.items():
        row[field] = safe_number((features.get(code) or {}).get("value"), integer=True)

    # Se incorpora la descripción visible de la tarjeta como evidencia,
    # vinculada al mismo ID. Su texto no se añade al CSV ni al registro.
    dom_description = card.select_one('h2[data-qa="POSTING_CARD_DESCRIPTION"]')
    if dom_description is not None:
        fragments.extend(text_fragments(dom_description.get_text("\n", strip=True)))
    row.update(explicit_features(fragments, features.get("CFT5") or {}))
    return row, location_status


def build_dataframe(rows):
    # Los tipos anulables de pandas preservan el significado de un vacío
    # y evitan convertir conteos enteros en decimales por datos faltantes.
    types = {
        name: "Float64" if name in FLOATS else "Int64" if name in INTS else "string"
        for name in COLUMNS
    }
    return pd.DataFrame(rows, columns=COLUMNS).astype(types)


def build_extraction(mode, folder=HTML_DIR):
    last_page, _ = MODES[mode]
    execution_date = datetime.now(ZoneInfo("America/Guayaquil")).date().isoformat()
    report = {
        "modo": mode, "fecha_ejecucion": execution_date, "archivos": [], "anuncios_encontrados": 0,
        "registros_exportados": 0, "exclusiones": [], "errores": [],
        "geografia_pendiente": [], "alicuotas_cero": [], "ids_duplicados": [],
        "inconsistencias_superficies": [],
    }
    rows = []
    seen = {}
    try:
        paths = input_paths(last_page, folder)
    except (OSError, ValueError) as error:
        report["errores"].append(str(error))
        paths = []

    for page, path in paths:
        entry = {"pagina": page, "archivo": path.relative_to(ROOT).as_posix()}
        report["archivos"].append(entry)
        try:
            soup, entry["sha256"] = read_html(path)
            entry["anuncios"] = len(soup.select(CARD))
            report["anuncios_encontrados"] += entry["anuncios"]
            records = match_cards(soup, read_state(soup), report["ids_duplicados"], page)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            # No se vuelcan excepciones del HTML ni fragmentos JSON al registro.
            report["errores"].append({"pagina": page, "lectura_o_estructura": type(error).__name__})
            continue
        for identifier, card, posting in records:
            if identifier in seen:
                report["ids_duplicados"].append({
                    "listing_id": identifier, "primera_pagina": seen[identifier], "pagina": page,
                })
            seen.setdefault(identifier, page)
            try:
                row, reason = extract_listing(identifier, card, posting, execution_date)
            except (ValueError, TypeError, AttributeError) as error:
                report["errores"].append({"pagina": page, "listing_id": identifier, "tipo": type(error).__name__})
                continue
            event = {"pagina": page, "listing_id": identifier, "motivo": reason}
            if row is None:
                report["exclusiones"].append(event)
                continue
            rows.append(row)
            report["inconsistencias_superficies"].extend(
                {"pagina": page, "listing_id": identifier, **issue} for issue in surface_issues(row)
            )
            report["geografia_pendiente"].append(event)
            if row["hoa_fee_usd"] == 0:
                report["alicuotas_cero"].append(identifier)

    frame = build_dataframe(rows)
    counts = frame.notna().sum()
    report["validacion"] = {
        "dimensiones": list(frame.shape), "columnas": list(frame.columns),
        "tipos": {name: str(dtype) for name, dtype in frame.dtypes.items()},
        "tipos_de_vivienda": frame["property_type"].value_counts().to_dict(),
        "faltantes": {name: int(count) for name, count in frame.isna().sum().items()},
        "cobertura": {
            name: {"presentes": int(count), "porcentaje": round(100 * int(count) / len(frame), 2) if len(frame) else None}
            for name, count in counts.items()
        },
        "exclusiones_por_motivo": dict(Counter(e["motivo"] for e in report["exclusiones"])),
        "ids_duplicados_distintos": len({e["listing_id"] for e in report["ids_duplicados"]}),
        "precios_invalidos": sum(e["motivo"].startswith("precio_") for e in report["exclusiones"]),
        "campos_sin_valores_verificados": [name for name in COLUMNS if frame[name].isna().all()],
        "geografia_pendiente_conteo": len(report["geografia_pendiente"]),
        "inconsistencias_superficies_conteo": len(report["inconsistencias_superficies"]),
    }
    return frame, report


def write_report(path, report):
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def compare_ids(frame, exclusions, baseline_path):
    # CSV lee los IDs como texto y mantiene su representación exacta.
    # La comparación usa filas elegibles de la muestra, sin modificar la base.
    baseline = pd.read_csv(baseline_path, dtype={"listing_id": "string"}, keep_default_na=False)
    if list(baseline.columns) != COLUMNS:
        raise ValueError("La base comparada no tiene las 27 columnas del Master en el orden previsto.")
    reference = {listing_key(value) for value in baseline["listing_id"]}
    sample = set(frame["listing_id"])
    found = sample | {event["listing_id"] for event in exclusions}
    new_ids = sorted(sample - reference)
    repeated_ids = sorted(sample & reference)
    return {
        "archivo_base": baseline_path.relative_to(ROOT).as_posix(),
        "filas_base": len(baseline),
        "ids_distintos_base": len(reference),
        "ids_nuevos": new_ids,
        "ids_repetidos_en_base": repeated_ids,
        "conteo_ids_nuevos": len(new_ids),
        "conteo_ids_repetidos_en_base": len(repeated_ids),
        "conteo_ids_encontrados_nuevos": len(found - reference),
        "conteo_ids_encontrados_repetidos_en_base": len(found & reference),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--modo", choices=MODES, default="piloto", help="piloto: páginas 1–2; completo: todas las páginas anunciadas")
    parser.add_argument("--entrada", type=Path, default=HTML_DIR, help="Carpeta HTML dentro del proyecto")
    parser.add_argument("--salida", help="Nombre del CSV sin extensión, dentro de data/raw")
    parser.add_argument("--comparar-con", type=Path, help="CSV de referencia dentro del proyecto")
    args = parser.parse_args(argv)
    folder = (ROOT / args.entrada).resolve()
    baseline_path = (ROOT / args.comparar_con).resolve() if args.comparar_con else None
    if not folder.is_relative_to(ROOT) or not folder.is_dir():
        parser.error("--entrada debe ser una carpeta existente dentro del proyecto")
    if baseline_path and not baseline_path.is_relative_to(ROOT):
        parser.error("--comparar-con debe apuntar a un CSV dentro del proyecto")
    _, default_stem = MODES[args.modo]
    stem = args.salida or default_stem
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", stem):
        parser.error("--salida debe ser un nombre sin ruta ni extensión")
    # Los nombres históricos se reservan para la carpeta original; una
    # búsqueda independiente siempre escribe archivos con su propio nombre.
    reserved = {name for _, name in MODES.values()}
    if folder != HTML_DIR.resolve() and (not args.salida or stem.casefold() in reserved):
        parser.error("usa --salida con un nombre distinto de plusvalia_piloto y plusvalia_raw")
    csv_path = RAW_DIR / f"{stem}.csv"
    log_path = RAW_DIR / f"{stem}_registro.json"
    if baseline_path and baseline_path in {csv_path.resolve(), log_path.resolve()}:
        parser.error("la salida no puede sobrescribir el archivo de referencia")
    frame, report = build_extraction(args.modo, folder)
    # Un problema de lectura o una colisión de ID impide publicar un piloto
    # parcial. Cada modo tiene su propio registro para revisar el problema.
    if report["errores"] or report["ids_duplicados"]:
        write_report(log_path, report)
        print(f"Extracción detenida. Revisa {log_path.relative_to(ROOT)}.")
        return 1
    if baseline_path:
        try:
            report["comparacion_ids"] = compare_ids(frame, report["exclusiones"], baseline_path)
        except (OSError, ValueError) as error:
            report["errores"].append({"comparacion_csv": type(error).__name__})
            write_report(log_path, report)
            print(f"Comparación detenida. Revisa {log_path.relative_to(ROOT)}.")
            return 1
    frame.to_csv(csv_path, index=False, encoding="utf-8")
    report["registros_exportados"] = len(frame)
    write_report(log_path, report)
    print(json.dumps(report["validacion"], ensure_ascii=False, indent=2))
    print(f"Exclusiones: {report['exclusiones']}")
    if baseline_path:
        comparison = report["comparacion_ids"]
        print(f"IDs nuevos: {comparison['conteo_ids_nuevos']}; repetidos en la base: {comparison['conteo_ids_repetidos_en_base']}")
    print(f"CSV: {csv_path.relative_to(ROOT)} | Registro: {log_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
