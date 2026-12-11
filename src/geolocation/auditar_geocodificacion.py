"""Audita señales geográficas en HTML locales sin exportar sus valores."""

import json
import re
from collections import Counter, defaultdict

import pandas as pd
from bs4 import BeautifulSoup

from ..scraping.consolidar_plusvalia import read_source
from ..scraping.inspeccionar_icasas import CARD as ICASAS_CARD, analytics, meta_content
from ..scraping.inspeccionar_plusvalia import CARD as PLUSVALIA_CARD, read_state
from .diagnostico_geografico import EFFECTIVE, NEARBY, TRAILING_DETERMINER
from .normalizar_ubicaciones import INTERIM, ROOT, load_catalog, normalized, structured_name
from .validar_territorio import HTML_ROOT, public_text


INPUT = INTERIM / "dataset_geografico.csv"
OUTPUT = INTERIM / "auditoria_geocodificacion_registro.json"
ROAD = r"(?:calle(?:jon)?|avenida|av\.?|avda\.?|pasaje|via)"
NAME = r"(?:[a-z][a-z0-9-]{2,}|\d+[a-z]?)"
SIGNALS = {
    "calle": ROAD,
    "barrio": r"barrio",
    "urbanizacion": r"(?:urbanizacion|urb\.?|conjunto(?:\s+residencial)?)",
    "referencia_publica": r"(?:parque|plaza|iglesia|colegio|escuela|universidad|hospital|"
                          r"centro\s+de\s+salud|centro\s+comercial|mercado|estacion|terminal|"
                          r"redondel|puente|polideportivo|estadio|municipio)",
}
GENERIC_NAMES = {
    "principal", "secundaria", "secundario", "privada", "privado", "publica", "publico",
    "cerrada", "cerrado", "segura", "seguro", "residencial", "cercano", "cercana",
    "cerca", "asfaltada", "asfaltado", "con", "sin", "para", "donde", "que", "hacia",
    "tiene", "cuenta", "de", "del", "las", "los", "una", "uno", "este", "esta", "central",
    "infantil", "comunal", "comunitario", "interior", "exterior", "peatonal", "vehicular",
    "transitada", "tranquila", "tranquilo", "amplia", "amplio", "acceso", "seguridad",
}
AUDITED_FLAGS = (
    "direccion_estructurada", "marca_direccion_exact", "visibilidad_direccion_campo",
    "par_campos_coordenadas", "visibilidad_geo_campo", "visibilidad_geo_nula",
    "precision_geo_campo", "mapa_estatico_campo", "toponimo_estructurado_adicional",
)
JOIN = r"(?:\s+(?:y|con|esquina\s+con)\s+|\s*&\s*)"
SELECTORS = {
    "Plusvalía": {
        "tarjeta": PLUSVALIA_CARD,
        "id": "data-id ↔ listStore.listPostings[].postingId en script#preloadedData",
        "direccion": "postingLocation.address.name",
        "localidad": "postingLocation.location.name y parent.name; h4[data-qa=POSTING_CARD_LOCATION]",
        "texto": "title y descriptionNormalized; h2[data-qa=POSTING_CARD_DESCRIPTION]",
        "coordenadas_presencia": "postingLocation.postingGeolocation.geolocation: claves latitude y longitude",
        "visibilidad": "postingLocation.address.visibility y postingLocation.postingGeolocation.visibility",
        "mapa_presencia": "postingLocation.postingGeolocation.urlStaticMap",
    },
    "iCasas": {
        "tarjeta": ICASAS_CARD,
        "id": "li[id] ↔ clave de gAListings; item_id es el ID público",
        "direccion": 'span[itemprop="address"] meta[itemprop="streetAddress"][content]',
        "localidad": 'gAListings[*].item_category3; meta[itemprop="addressLocality"][content]',
        "texto": 'h2.title[itemprop="name"]; p.description[itemprop="description"]',
        "coordenadas_presencia": 'span[itemprop="geo"] meta[itemprop="latitude"], meta[itemprop="longitude"]',
        "visibilidad": "Sin atributo explícito detectado en los microdatos de geo o dirección",
    },
}
GROUP = re.compile(
    r"\b(?:de(?:l)?\s+)?(?:(?:la|el|las|los)\s+)?(" + NAME + r")\b",
)


def candidate_word(value):
    # Se exige una palabra distintiva. «Calle principal» o «parque
    # infantil» son referencias genéricas y quedan fuera de este conteo.
    return value not in GENERIC_NAMES and (not value.isdecimal() or len(value) <= 3)


def geographical_context(prefix, structured):
    lead = TRAILING_DETERMINER.sub("", prefix.rstrip() + " ")
    if NEARBY.search(lead) or re.search(
        r"\b(?:a\s+(?:\d+|una|dos|pocas?)\s+cuadras?\s+de(?:l)?|"
        r"a\s+\d+\s+min\.?\s+de(?:l)?|cerca\s+de(?:l)?|al\s+costado\s+de(?:l)?)\s*$", lead
    ):
        return "cercania"
    if re.search(r"\b(?:no\s+(?:esta\s+)?ubicad[oa]\s+en|no\s+esta\s+en)\s*$", lead):
        return "ambigua"
    if structured or EFFECTIVE.search(lead) or re.search(r"\b(?:sobre|ubicacion\s*:|direccion\s*:|vive\s+en)\s*$", lead):
        return "efectiva"
    return "ambigua"


def scan_signals(text, structured=False):
    # Se inspecciona texto en memoria. Solo se devuelve la categoría y
    # el contexto, nunca el nombre, la frase ni el valor estructurado.
    results = set()
    if not isinstance(text, str) or not text.strip():
        return results
    for part in re.split(r"[;!?]|\r?\n|(?<!\bav)(?<!\burb)(?<!\bavda)\.(?!\d)", normalized(text)):
        for category, cue in SIGNALS.items():
            for match in re.finditer(rf"\b{cue}(?!\w)\s*:?\s+", part):
                name = GROUP.match(part, match.end())
                if name and candidate_word(name[1]):
                    results.add((category, geographical_context(part[:match.start()], structured)))
        # Exigir dos componentes viales rotulados evita contar «esquina»
        # sola o el separador de dos características inmobiliarias.
        double_road = rf"\b({ROAD})\s+({NAME}(?:\s+{NAME}){{0,4}}?){JOIN}({ROAD})\s+({NAME})"
        for match in re.finditer(double_road, part):
            if candidate_word(match[2].split()[0]) and candidate_word(match[4]):
                prefix = re.sub(r"\b(?:interseccion|esquina|cruce)\s*(?:de|entre)?\s*$", "", part[:match.start()])
                results.add(("interseccion", geographical_context(prefix, structured)))
    return results


def new_catalog_place(value, registered, catalog):
    aliases, general, _ = catalog
    item = structured_name(value, aliases, general)
    return item is not None and item[0] not in registered


def has_text(value):
    return isinstance(value, str) and bool(value.strip())


def plusvalia_signals(card, posting, registered, catalog):
    location = posting.get("postingLocation") or {}
    address = location.get("address") or {}
    geographical = location.get("postingGeolocation") or {}
    coordinates = geographical.get("geolocation") or {}
    address_text = address.get("name")
    text_signals = scan_signals(address_text, structured=True)
    for value in (posting.get("title"), posting.get("descriptionNormalized"),
                  public_text(card, 'h2[data-qa="POSTING_CARD_DESCRIPTION"]')):
        text_signals |= scan_signals(value)
    current = location.get("location")
    # En la jerarquía solo se consultan nombres públicos, nunca direcciones
    # de identificación personal ni los valores del objeto de coordenadas.
    places = [public_text(card, 'h4[data-qa="POSTING_CARD_LOCATION"]')]
    for _ in range(8):
        if not isinstance(current, dict):
            break
        places.append(current.get("name"))
        current = current.get("parent")
    flags = {
        "direccion_estructurada": has_text(address_text),
        "marca_direccion_exact": address.get("visibility") == "EXACT",
        "visibilidad_direccion_campo": "visibility" in address,
        "par_campos_coordenadas": {"latitude", "longitude"} <= coordinates.keys(),
        "visibilidad_geo_campo": "visibility" in geographical,
        "visibilidad_geo_nula": "visibility" in geographical and geographical["visibility"] is None,
        "precision_geo_campo": bool({"precision", "accuracy", "approximate"} & geographical.keys()
                                   or {"precision", "accuracy", "approximate"} & coordinates.keys()),
        "mapa_estatico_campo": "urlStaticMap" in geographical,
        "toponimo_estructurado_adicional": any(new_catalog_place(place, registered, catalog) for place in places),
    }
    return {key for key, value in flags.items() if value}, text_signals


def icasas_signals(card, listing, registered, catalog):
    address = card.select_one('span[itemprop="address"]')
    geo = card.select_one('span[itemprop="geo"]')
    street = meta_content(address, 'meta[itemprop="streetAddress"]') if address else ""
    signals = scan_signals(street, structured=True)
    for field in ('h2.title[itemprop="name"]', 'p.description[itemprop="description"]'):
        signals |= scan_signals(public_text(card, field))
    locality = (listing.get("item_category3") or "").split("/")[0]
    locality_dom = meta_content(address, 'meta[itemprop="addressLocality"]') if address else ""
    geo_keys = {part.get("itemprop") for part in geo.select("[itemprop]")} if geo else set()
    flags = {
        "direccion_estructurada": has_text(street),
        "par_campos_coordenadas": {"latitude", "longitude"} <= geo_keys,
        "visibilidad_geo_campo": "visibility" in geo_keys,
        "precision_geo_campo": bool({"precision", "accuracy", "approximate"} & geo_keys),
        "toponimo_estructurado_adicional": any(new_catalog_place(value, registered, catalog)
                                              for value in (locality, locality_dom)),
    }
    return {key for key, value in flags.items() if value}, signals


def audit_html(index, catalog, *, inspectors=(plusvalia_signals, icasas_signals), with_page=False):
    matched = defaultdict(lambda: {"campos": set(), "senales": set(), "apariciones": 0})
    inventory = []
    observed = Counter()
    errors = []
    for path in sorted(HTML_ROOT.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in {".html", ".htm"}:
            continue
        directory = path.relative_to(HTML_ROOT).parts[:-1]
        source = "iCasas" if "icasas" in directory else "Plusvalía" if any(
            "plusval" in part.casefold() for part in directory
        ) else None
        info = {"archivo": path.relative_to(ROOT).as_posix(), "source": source}
        inventory.append(info)
        if source is None:
            errors.append({**info, "error": "portal_no_reconocido"})
            continue
        try:
            soup = BeautifulSoup(path.read_bytes(), "html.parser")
            if source == "Plusvalía":
                cards = {card["data-id"]: card for card in soup.select(PLUSVALIA_CARD)}
                entries = [(str(item["postingId"]), str(item["postingId"]), item) for item in read_state(soup)]
                inspect = inspectors[0]
            else:
                cards = {card["id"]: card for card in soup.select(ICASAS_CARD)}
                state = analytics([tag.string for tag in soup.select("script") if tag.string])
                entries = [(item["item_id"], key, item) for key, item in state.items()]
                inspect = inspectors[1]
            info["anuncios_en_html"] = len(entries)
            if set(cards) != {internal for _, internal, _ in entries}:
                errors.append({**info, "error": "ids_dom_json_no_coinciden"})
            for identifier, internal, entry in entries:
                key = (source, identifier)
                observed[key] += 1
                if key not in index or internal not in cards:
                    continue
                page_context = (soup,) if with_page else ()
                flags, signals = inspect(cards[internal], entry, index[key]["registradas"], catalog, *page_context)
                matched[key]["campos"].update(flags)
                matched[key]["senales"].update(signals)
                matched[key]["apariciones"] += 1
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as error:
            errors.append({**info, "error": type(error).__name__})
    return matched, inventory, observed, errors


def summarize(keys, results):
    # Las ausencias de cruce se indican por separado. Un anuncio repetido
    # conserva la unión de evidencias y aporta una sola observación al grupo.
    found = [results[key] for key in keys if key in results]
    counts = Counter(flag for row in found for flag in row["campos"])
    context = {
        category: {
            role: sum((category, role) in row["senales"] for row in found)
            for role in ("efectiva", "cercania", "ambigua")
        } | {"total": sum(any(item[0] == category for item in row["senales"]) for row in found)}
        for category in (*SIGNALS, "interseccion")
    }

    def effective(row):
        return "toponimo_estructurado_adicional" in row["campos"] or any(
            role == "efectiva" for _, role in row["senales"]
        )

    effective_rows = [row for row in found if effective(row)]
    without_effective = [row for row in found if not effective(row)]
    no_named = [row for row in without_effective if not any(role == "cercania" for _, role in row["senales"])]
    return {
        "anuncios_dataset": len(keys), "cruzados": len(found), "sin_cruce": len(keys) - len(found),
        "campos": {flag: counts[flag] for flag in AUDITED_FLAGS}, "senales_por_contexto": context,
        "con_senales_efectivas": len(effective_rows),
        "con_senales_aprovechables_solo_de_cercania": len(without_effective) - len(no_named),
        "sin_senales_nombradas_aprovechables": len(no_named),
        "sin_senales_nombradas_ni_direccion_ni_coord": sum(
            not ({"direccion_estructurada", "par_campos_coordenadas"} & row["campos"]) for row in no_named
        ),
        "sin_senales_nombradas_ni_direccion": sum("direccion_estructurada" not in row["campos"] for row in no_named),
    }


def main():
    catalog = load_catalog()
    aliases, general, _ = catalog
    frame, digest = read_source(INPUT, id_pattern=r"[0-9a-fA-F-]+")
    index = {}
    for source, identifier, location, sector, parish in frame[
        ["source", "listing_id", "location", "sector", "parish"]
    ].itertuples(index=False, name=None):
        key = (source, identifier)
        if key in index:
            raise ValueError("El dataset contiene una clave repetida por portal e ID.")
        places = {match[0] for value in (location, sector, parish)
                  if pd.notna(value) and (match := structured_name(value, aliases, general))}
        index[key] = {"registradas": places, "sin_parroquia": pd.isna(parish)}
    results, inventory, observed, errors = audit_html(index, catalog)
    keys = list(index)
    by_portal = {source: [key for key in keys if key[0] == source] for source in sorted({key[0] for key in keys})}
    missing = [key for key in keys if index[key]["sin_parroquia"]]
    report = {
        "entrada": INPUT.relative_to(ROOT).as_posix(), "sha256_entrada": digest,
        "dimensiones": list(frame.shape), "html": inventory, "errores": errors, "selectores": SELECTORS,
        "anuncios_html_apariciones": sum(observed.values()), "anuncios_html_ids_distintos": len(observed),
        "ids_html_fuera_del_dataset": len(observed.keys() - index.keys()),
        "ids_html_repetidos": sum(count > 1 for count in observed.values()),
        "global": summarize(keys, results),
        "por_portal": {portal: summarize(group, results) for portal, group in by_portal.items()},
        "sin_parroquia": summarize(missing, results),
        "sin_parroquia_por_portal": {portal: summarize([key for key in group if index[key]["sin_parroquia"]], results)
                                    for portal, group in by_portal.items()},
        "anuncios": [
            {"source": key[0], "listing_id": key[1], "sin_parroquia": bool(index[key]["sin_parroquia"]),
             "apariciones": row["apariciones"], "campos_presentes": sorted(row["campos"]),
             "senales": sorted(row["senales"])}
            for key, row in sorted(results.items())
        ],
    }
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"HTML: {len(inventory)}. Cruces: {len(results)}/{len(index)}. Sin parroquia: {len(missing)}. Incidencias: {len(errors)}.")
    print(f"Registro: {OUTPUT.relative_to(ROOT)}")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
