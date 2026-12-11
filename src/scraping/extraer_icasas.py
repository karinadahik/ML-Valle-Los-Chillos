"""Extrae los anuncios individuales de los HTML locales de iCasas."""

import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from .extraer_plusvalia import COLUMNS, RAW_DIR, ROOT, build_dataframe, folded, surface_issues
from .inspeccionar_icasas import (
    AMOUNT, CARD, FOLDER, PUBLIC_ID, SEARCHES, analytics, evidence_values,
    filename_page, icasas_number, node_text, page_info,
)


OUTPUTS = {"piloto": "icasas_piloto", "completo": "icasas_raw"}
EXPECTED_TYPES = ["casas", "departamentos"]


def location_slug(value):
    # El texto de item_category3 y los slugs de búsqueda usan convenciones
    # distintas para acentos y espacios. La Merced se guarda como merced.
    slug = re.sub(r"\s+", "-", folded(value.strip()))
    return "merced" if slug == "la-merced" else slug


def validate_listing(listing, city, locations):
    # La localidad se valida en el registro individual, usando su jerarquía
    # y la selección comprobada en esa página. No se asigna desde el título
    # de la búsqueda y no se consulta la dirección ni la geolocalización.
    kind = listing.get("item_category")
    if kind == "Desarrollo":
        return "desarrollo"
    if kind not in {"Casa", "Departamento"}:
        return "tipo_no_elegible"
    if listing.get("item_category2") != "venta":
        return "operacion_distinta_de_venta"
    if listing.get("currency") != "USD":
        return "moneda_distinta_de_usd"
    price = icasas_number(listing.get("price"))
    if price is None or price <= 0:
        return "precio_usd_invalido"
    identifier = listing.get("item_id")
    if not isinstance(identifier, str) or not PUBLIC_ID.fullmatch(identifier):
        return "identificador_invalido"
    parts = (listing.get("item_category3") or "").split("/")
    if len(parts) < 2 or location_slug(parts[1]) != city or location_slug(parts[0]) not in locations:
        return "localidad_individual_no_coincide_con_busqueda"
    return None


def extract_page(soup, scripts, entry, execution_date, report):
    # El ID de la tarjeta es la clave interna de gAListings. Una
    # discrepancia invalida la página para evitar cruzar datos por orden.
    cards = soup.select(CARD)
    state = analytics(scripts)
    internal_ids = [card["id"] for card in cards]
    if len(set(internal_ids)) != len(internal_ids) or set(internal_ids) != state.keys():
        raise ValueError("los IDs internos del DOM y gAListings no coinciden de forma unívoca")
    entry["tarjetas"] = len(cards)
    entry["candidatos"] = 0
    candidates = []
    for card in cards:
        listing = state[card["id"]]
        identifier = listing.get("item_id")
        origin = {"busqueda": entry["busqueda"], "pagina": entry["pagina"], "archivo": entry["archivo"]}
        event = {
            **origin,
            "listing_id": identifier if isinstance(identifier, str) and PUBLIC_ID.fullmatch(identifier) else None,
        }
        reason = validate_listing(listing, entry["busqueda"], entry["localidades"])
        if reason:
            report["exclusiones"].append({**event, "motivo": reason})
            continue
        values = evidence_values(card, listing, identifier)
        if values["location"] is None:
            report["exclusiones"].append({**event, "motivo": "localidad_fuera_del_catalogo"})
            continue
        values["extraction_date"] = execution_date
        if values["url"] is None:
            report["alertas"].append({**event, "motivo": "url_no_verificada"})
        else:
            values["url"] = "https://www.icasas.ec" + values["url"]
        visible = re.search(AMOUNT + r"\s*\$", node_text(card, ".ad-data .price"))
        if visible and icasas_number(visible[1]) != values["price_usd"]:
            report["alertas"].append({**event, "motivo": "precio_dom_json_distinto"})
        if values["hoa_fee_usd"] == 0:
            report["alertas"].append({**event, "motivo": "alicuota_cero"})
        for issue in surface_issues(values):
            report["alertas"].append({**event, **issue})
        candidates.append((values, origin))
        entry["candidatos"] += 1
    return candidates


def inspect_inventory(entries, mode, report):
    # Se obtiene la última página de la navegación visible y se cotejan
    # los números con las rutas y el DOM ya leídos. rel=next solo se
    # verifica si existe, porque Quito lo omite después de la página 9.
    grouped = defaultdict(list)
    for entry in entries:
        grouped[entry["busqueda"]].append(entry)
    for city in sorted(SEARCHES.keys() - grouped.keys()):
        report["errores"].append({"busqueda": city, "motivo": "busqueda_sin_html"})
    for city, pages in sorted(grouped.items()):
        pages.sort(key=lambda item: item["pagina"])
        numbers = [item["pagina"] for item in pages]
        signatures = {(p["anunciados"], tuple(p["localidades"])) for p in pages}
        terminals = [p["pagina"] for p in pages if not p["siguiente_dom"]]
        missing_localities = sorted(set(SEARCHES[city]["localidades"]) - set(pages[0]["localidades"]))
        summary = {
            "paginas": numbers,
            "anunciados": pages[0]["anunciados"],
            "localidades_confirmadas": pages[0]["localidades"],
            "localidades_esperadas_ausentes": missing_localities,
            "tarjetas": sum(p.get("tarjetas", 0) for p in pages),
            "candidatos": sum(p.get("candidatos", 0) for p in pages),
        }
        report["busquedas"][city] = summary
        for locality in missing_localities:
            report["alertas"].append({"busqueda": city, "motivo": "localidad_no_seleccionada", "localidad": locality})
        if len(signatures) != 1:
            report["errores"].append({"busqueda": city, "motivo": "filtros_o_totales_distintos_entre_paginas"})
        if mode == "piloto":
            valid = numbers == [1]
        else:
            valid = len(terminals) == 1 and numbers == list(range(1, terminals[0] + 1))
            if valid and summary["candidatos"] != summary["anunciados"]:
                report["alertas"].append({"busqueda": city, "motivo": "conteo_candidatos_distinto_del_anunciado"})
        if not valid:
            report["errores"].append({
                "busqueda": city, "motivo": "paginacion_incompleta_o_repetida",
                "paginas_encontradas": numbers, "paginas_sin_siguiente": terminals,
            })


def resolve_duplicates(candidates):
    # Se comparan las 27 columnas normalizadas. Si cualquier campo difiere,
    # incluso un nulo frente a un valor, se conservan todas las apariciones.
    # Se reportan campos y procedencia, sin copiar textos al registro.
    indices = defaultdict(list)
    for index, (row, _) in enumerate(candidates):
        indices[row["listing_id"]].append(index)
    removed = set()
    events = []
    for identifier, group in indices.items():
        if len(group) < 2:
            continue
        first = candidates[group[0]][0]
        differences = [
            name for name in COLUMNS
            if any(candidates[index][0][name] != first[name] for index in group[1:])
        ]
        if not differences:
            removed.update(group[1:])
        events.append({
            "listing_id": identifier,
            "apariciones": [candidates[index][1] for index in group],
            "columnas_distintas": differences,
            "decision": "conservar_todas_por_conflicto" if differences else "conservar_primera_equivalente",
        })
    return [row for index, (row, _) in enumerate(candidates) if index not in removed], events, len(indices)


def extract(mode):
    execution_date = datetime.now(ZoneInfo("America/Guayaquil")).date().isoformat()
    report = {
        "modo": mode, "fecha_ejecucion": execution_date,
        "archivos": [], "busquedas": {}, "exclusiones": [], "duplicados": [], "errores": [], "alertas": [],
        "localidad_no_incluida_por_diseno": ["Píntag"],
    }
    candidates = []
    for path in sorted(FOLDER.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in {".html", ".htm"}:
            continue
        if mode == "piloto" and filename_page(path) != 1:
            continue
        entry = {"archivo": path.relative_to(ROOT).as_posix()}
        report["archivos"].append(entry)
        try:
            data = path.read_bytes()
            entry["sha256"] = hashlib.sha256(data).hexdigest()
            soup = BeautifulSoup(data, "html.parser")
            city, page, total, op, kinds, locations, next_dom, _, checks, scripts = page_info(soup, path)
            if city not in SEARCHES or op != "venta" or kinds != EXPECTED_TYPES or not all(checks.values()):
                raise ValueError("filtros, paginación o convención numérica no verificados")
            entry.update(busqueda=city, pagina=page, anunciados=total, localidades=locations, siguiente_dom=next_dom)
            candidates.extend(extract_page(soup, scripts, entry, execution_date, report))
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as error:
            # El registro nunca vuelca líneas HTML ni mensajes del decodificador
            # que pudieran contener datos ajenos a la auditoría.
            report["errores"].append({"archivo": entry["archivo"], "tipo": type(error).__name__})
    inspect_inventory([entry for entry in report["archivos"] if "busqueda" in entry], mode, report)
    candidates.sort(key=lambda pair: (pair[1]["busqueda"], pair[1]["pagina"]))
    rows, duplicates, distinct = resolve_duplicates(candidates)
    frame = build_dataframe(rows)
    report.update(
        tarjetas=sum(entry.get("tarjetas", 0) for entry in report["archivos"]),
        candidatos_antes_de_duplicados=len(candidates), ids_distintos=distinct,
        duplicados=duplicates, registros_exportados=0,
        dimensiones=list(frame.shape), columnas=list(frame.columns),
        tipos={name: str(dtype) for name, dtype in frame.dtypes.items()},
        tipos_de_vivienda={name: int(count) for name, count in frame["property_type"].value_counts().items()},
        conteo_exclusiones=dict(Counter(event["motivo"] for event in report["exclusiones"])),
        conteo_alertas=dict(Counter(event["motivo"] for event in report["alertas"])),
        cobertura={
            name: {
                "presentes": int(frame[name].count()), "faltantes": int(frame[name].isna().sum()),
                "porcentaje": round(100 * int(frame[name].count()) / len(frame), 2) if len(frame) else None,
            }
            for name in COLUMNS
        },
    )
    return frame, report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--modo", choices=OUTPUTS, default="piloto", help="piloto: primera página por búsqueda; completo: inventario entero")
    mode = parser.parse_args(argv).modo
    frame, report = extract(mode)
    stem = OUTPUTS[mode]
    csv_path = RAW_DIR / f"{stem}.csv"
    log_path = RAW_DIR / f"{stem}_registro.json"
    # Si falta una página o no coincide el cruce DOM/JSON, solo se escribe
    # el registro diagnóstico. Los conflictos de ID sí se exportan para revisión.
    if not report["errores"]:
        frame.to_csv(csv_path, index=False, encoding="utf-8")
        report["registros_exportados"] = len(frame)
    log_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Candidatos: {report['candidatos_antes_de_duplicados']}; IDs distintos: {report['ids_distintos']}; filas exportadas: {report['registros_exportados']}.")
    print(f"Exclusiones: {report['conteo_exclusiones']}; grupos repetidos: {len(report['duplicados'])}; errores: {len(report['errores'])}.")
    print(f"Registro: {log_path.relative_to(ROOT)}")
    return int(bool(report["errores"]))


if __name__ == "__main__":
    raise SystemExit(main())
