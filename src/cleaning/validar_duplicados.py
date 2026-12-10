"""Contrasta pares candidatos y alertas numéricas con los HTML locales."""

import json
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
from urllib.parse import urlsplit

import numpy as np
import pandas as pd

from ..geolocation.auditar_geocodificacion import audit_html
from ..geolocation.normalizar_ubicaciones import load_catalog
from ..scraping.consolidar_plusvalia import read_source
from .auditar_calidad import html_icasas, html_plusvalia
from .detectar_duplicados import INTERIM, KEY, OUTPUTS, PAIR_CSV, PAIR_LOG, RULES, compare

CSV_PATH = INTERIM / "duplicados_validados.csv"
REPORT_PATH = INTERIM / "validacion_duplicados_registro.json"
SEED = 4202
SAMPLE_SIZE = 8


def pair_key(row):
    return tuple(sorted((row[f"source_{side}"], row[f"listing_id_{side}"]) for side in ("a", "b")))


def media_key(raw, portal):
    # Se comparan referencias del CDN presentes en la ficha. Se descartan
    # los parámetros de rastreo y no se descargan ni se publican imágenes.
    if not isinstance(raw, str):
        return None
    url = urlsplit(raw)
    host, path = url.hostname or "", url.path
    valid = (host.endswith(".naventcdn.com") and path.startswith("/avisos/")) if portal == "Plusvalía" else (
        host in {"images.proppit.com", "img.resemmedia.com"} and len(path) > 20)
    if valid and url.scheme in {"https", "http"}:
        canonical_host = "naventcdn.com" if portal == "Plusvalía" else host
        return sha256(f"{canonical_host}{path}".encode()).hexdigest()
    return None


def plusvalia(card, posting, fields, catalog):
    # Solo se utilizan enlaces de la galería y evidencia numérica autorizada.
    # Los indicadores internos del portal no identifican una vivienda física.
    assets = []
    for image in (posting.get("visiblePictures") or {}).get("pictures") or []:
        asset = image.get("url730x532") or image.get("url360x266")
        assets.append(asset)
    signals = {("galeria", key) for url in assets if (key := media_key(url, "Plusvalía"))}
    if fields:
        _, numbers = html_plusvalia(card, posting, fields, catalog)
        signals.update(("numerico", signal) for signal in numbers if signal[0] in fields)
    return set(), signals


def icasas(card, listing, fields, catalog):
    signals = {("galeria", key) for image in card.select("img")
               for attr in ("data-src", "data-lazy", "src")
               if (key := media_key(image.get(attr), "iCasas"))}
    if fields:
        _, numbers = html_icasas(card, listing, fields, catalog)
        signals.update(("numerico", signal) for signal in numbers if signal[0] in fields)
    return set(), signals


def identity_evidence(a, b, galleries, frequencies):
    # Una galería reutilizada puede corresponder a varias unidades de un
    # proyecto. Una galería distinta puede ser otra sesión de la misma casa.
    # El HTML analizado carece de referencias físicas verificables por unidad.
    first, second = galleries[a], galleries[b]
    shared = first & second
    comparable = bool(first and second)
    limited = sum(frequencies[asset] == 2 for asset in shared)
    if shared:
        reason = "referencias_galeria_compartidas_sin_identificador_de_unidad"
    elif comparable:
        reason = "galerias_sin_referencias_en_comun"
    else:
        reason = "galeria_no_comparable"
    return {"clasificacion": "identidad_indeterminada", "motivo": reason,
            "referencias_galeria_a": len(first), "referencias_galeria_b": len(second),
            "galeria_comparable": comparable, "referencias_compartidas": len(shared),
            "compartidas_solo_en_estas_dos_fichas": limited}


def review_numeric(alert, signals):
    # Se propone anular solo la predictora en disputa. Un valor estructurado
    # reproducido sigue siendo inválido para el modelo si contradice el total
    # o el precio y ninguna fuente permite determinar su unidad correcta.
    field, reference = alert["variable"], alert["referencia"]
    relevant = {column: sorted({value for col, value, method in signals
                                if col == column and method == "campo_estructurado"})
                for column in (field, reference)}
    reconstructed = {column: sorted({value for col, value, method in signals
                                     if col == column and method == "regla_de_extraccion"})
                     for column in (field, reference)}
    proposed_field = field
    proposed_value = None
    action = "convertir_predictora_a_nulo"
    reason = "inconsistencia_sin_valor_alternativo_inequivoco"
    price = alert["referencia_actual"] if reference == "price_usd" else None
    if reference == "price_usd" and (price is None or price <= 1 or relevant[reference] != [price]):
        proposed_field = "price_usd"
        action = "separar_sin_precio_objetivo_verificado"
        reason = "precio_de_venta_no_corroborado_por_importe_estructurado"
    elif alert["estado"] != "persiste":
        proposed_value = alert["valor_actual"]
        action = "conservar_valor_actual"
        reason = alert["estado"]
    return {**alert, "evidencia_estructurada_html": relevant, "variable_propuesta": proposed_field,
            "valores_reconstruidos_html": reconstructed,
            "valor_anterior_propuesta": price if proposed_field == "price_usd" else alert["valor_actual"],
            "valor_propuesto": proposed_value, "accion_propuesta": action, "fundamento": reason}


def independent_indices(left, right, pool, keys, forbidden, rng, size=SAMPLE_SIZE):
    # Excluye los pares de calibración y selecciona sin reemplazo. El orden
    # original de claves del detector hace reproducible el muestreo.
    allowed = [int(k) for k in pool if (keys[left[k]], keys[right[k]]) not in forbidden]
    return sorted(rng.choice(allowed, size=min(size, len(allowed)), replace=False).tolist())


def load_inputs():
    detection = json.loads(PAIR_LOG.read_bytes())
    hashes = dict(detection["hashes_entradas"])
    for filename, digest in hashes.items():
        if sha256((INTERIM / filename).read_bytes()).hexdigest() != digest:
            raise ValueError(f"El archivo {filename} difiere de la entrada usada en detección.")
    hashes.update({path.name: sha256(path.read_bytes()).hexdigest() for path in (PAIR_LOG, PAIR_CSV)})
    frames = [read_source(INTERIM / OUTPUTS[partition], id_pattern=r"[0-9a-fA-F-]+")[0].assign(particion=partition)
              for partition in ("limpio", "pendiente")]
    frame = pd.concat(frames, ignore_index=True).sort_values(KEY, ignore_index=True)
    candidates = pd.read_csv(PAIR_CSV, dtype={"listing_id_a": str, "listing_id_b": str})
    if (frame.duplicated(KEY).any() or candidates.duplicated(["source_a", "listing_id_a", "source_b", "listing_id_b"]).any()
            or candidates["nivel"].value_counts().to_dict() != {k: v for k, v in detection["niveles"].items() if k != "descartado"}):
        raise ValueError("Las claves o conteos no coinciden con el diagnóstico.")
    return detection, frame, hashes


def main():
    detection, frame, hashes = load_inputs()
    keys = list(frame[KEY].itertuples(index=False, name=None))
    index = {key: i for i, key in enumerate(keys)}
    left, right, levels, methods, evidence, _ = compare(frame)
    if len(left) != detection["pares_evaluados"] or any(
        int(np.count_nonzero(levels == i)) != detection["niveles"][name]
        for i, name in enumerate(("descartado", "baja", "media", "alta"))
    ):
        raise ValueError("El diagnóstico reproducido no coincide con la versión aprobada.")
    key_portals = np.asarray([key[0] for key in keys])
    pa, pb = key_portals[left], key_portals[right]
    def rank(i, j):
        # Ordinal del par en el triángulo superior, sin construir otro índice.
        return i * (2 * len(keys) - i - 1) // 2 + j - i - 1
    forbidden = {pair_key(row) for rows in detection["muestra"].values() for row in rows}
    forbidden.update(pair_key(row) for row in detection["casos_especificos"])
    rng = np.random.default_rng(SEED)
    chosen = defaultdict(set)
    for k in np.flatnonzero(levels >= 2):
        chosen[int(k)].add("censo_alta_media")
    # El muestreo aleatorio aporta cobertura por combinación de portales;
    # un estrato dirigido a descartes cercanos busca puntos ciegos.
    sample_strata = {}
    similar = np.maximum(evidence["coseno_titulo"], evidence["coseno_descripcion"])
    near = ((similar > 0) & evidence["tipo_coincide"] &
            (evidence["construction_m2_cercano"] | evidence["land_m2_cercano"] | evidence["total_m2_cercano"]))
    portal_pairs = (("Plusvalía", "Plusvalía"), ("Plusvalía", "iCasas"), ("iCasas", "iCasas"))
    for a, b in portal_pairs:
        portal = (pa == a) & (pb == b)
        for name, mask in (("baja", levels == 1), ("descartado", levels == 0),
                           ("descartado_cercano", (levels == 0) & near)):
            label = f"muestra_{name}:{a}/{b}"
            picks = independent_indices(left, right, np.flatnonzero(portal & mask), keys, forbidden, rng)
            sample_strata[label] = len(picks)
            for k in picks:
                chosen[k].add(label)
                forbidden.add((keys[left[k]], keys[right[k]]))

    for row in detection["casos_especificos"]:
        a, b = pair_key(row)
        chosen[rank(index[a], index[b])].add("caso_especifico")

    group_reports = []
    group_by_member = {}
    for group in detection["grupos_potenciales"]:
        members = sorted(index[(row["source"], row["listing_id"])] for row in group["miembros"])
        group_by_member.update(dict.fromkeys(members, group["grupo"]))
        pairs = [rank(i, j) for i, j in combinations(members, 2)]
        missing = [k for k in pairs if levels[k] < 2]
        for k in missing:
            chosen[k].add("enlace_faltante_de_grupo")
        group_reports.append((group, pairs, missing))

    numeric_targets = defaultdict(set)
    for row in detection["inconsistencias"]:
        numeric_targets[row["source"], row["listing_id"]].update((row["variable"], row["referencia"]))
    # Se inspeccionan las galerías de todas las fichas para distinguir
    # referencias compartidas solo por un par de recursos reutilizados.
    html, files, _, errors = audit_html({key: {"registradas": numeric_targets.get(key, set())} for key in keys},
                                       load_catalog(), inspectors=(plusvalia, icasas))
    if errors or set(html) != set(keys):
        raise ValueError(f"Cruce HTML incompleto: {len(errors)} incidencias y {len(set(keys) - set(html))} fichas ausentes.")
    galleries = {key: {value for kind, value in row["senales"] if kind == "galeria"} for key, row in html.items()}
    frequencies = Counter(value for gallery in galleries.values() for value in gallery)
    names = ("descartado", "baja", "media", "alta")
    rows = {}
    for k, reasons in sorted(chosen.items()):
        i, j = int(left[k]), int(right[k])
        a, b = keys[i], keys[j]
        rows[k] = {"source_a": a[0], "listing_id_a": a[1], "source_b": b[0], "listing_id_b": b[1],
                   "particion_a": frame.at[i, "particion"], "particion_b": frame.at[j, "particion"],
                   "nivel_previo": names[levels[k]], "metodo_previo": str(methods[k]),
                   "origen_revision": "|".join(sorted(reasons)), "grupo_preventivo_a": group_by_member.get(i),
                   "grupo_preventivo_b": group_by_member.get(j), "coseno_titulo": round(float(evidence["coseno_titulo"][k]), 4),
                   "coseno_descripcion": round(float(evidence["coseno_descripcion"][k]), 4),
                   "parroquia_difiere": bool(evidence["parroquia_difiere"][k]),
                   "tipo_difiere": bool(evidence["tipo_difiere"][k]),
                   "construction_m2_cercano": bool(evidence["construction_m2_cercano"][k]),
                   "bathrooms_difiere": bool(evidence["bathrooms_difiere"][k]),
                   "parking_difiere": bool(evidence["parking_difiere"][k]),
                   **identity_evidence(a, b, galleries, frequencies)}

    numeric = [review_numeric(alert, {value for kind, value in html[alert["source"], alert["listing_id"]]["senales"]
                                     if kind == "numerico"}) for alert in detection["inconsistencias"]]
    groups = [{**group, "pares_revisados": len(pairs), "enlaces_faltantes_en_diagnostico": len(missing),
               "enlaces_faltantes_con_galeria_compartida": sum(bool(rows[k]["referencias_compartidas"]) for k in missing),
               "confirmado": all(rows[k]["clasificacion"] == "misma_vivienda_confirmada" for k in pairs)}
              for group, pairs, missing in group_reports]
    # Los escenarios restan solo grupos completos bajo una hipótesis
    # explícita. No se unen componentes incompletos por transitividad.
    estimates = {}
    for name, members in (("solo_limpio", set(frame.index[frame["particion"] == "limpio"])),
                          ("incluye_pendientes", set(frame.index))):
        confirmed, hypothetical = 0, 0
        for group, (original, _, _) in zip(groups, group_reports):
            count = sum(index[row["source"], row["listing_id"]] in members for row in original["miembros"])
            confirmed += max(0, count - 1) if group["confirmado"] else 0
            hypothetical += max(0, count - 1) if original["todos_los_pares_alta_o_media"] else 0
        estimates[name] = {"fichas": len(members), "conteo_solo_confirmados": len(members) - confirmed,
                           "escenario_si_todos_los_grupos_preventivos_completos_fueran_duplicados": len(members) - hypothetical}
    census = [rows[k] for k in rows if "censo_alta_media" in chosen[k]]
    sample_summary = {label: {
        "pares": count,
        "pares_con_referencia_galeria_compartida": sum(bool(rows[k]["referencias_compartidas"])
                                                      for k in rows if label in chosen[k]),
    } for label, count in sample_strata.items()}
    methods_low_icasas = Counter(methods[k].item() for k in np.flatnonzero((pa == "iCasas") & (pb == "iCasas") & (levels == 1)))
    cross = (pa != pb) & (levels == 2)
    cross_text = cross & (evidence["coseno_descripcion"] >= RULES["texto_alto"]) & (
        evidence["coseno_titulo"] >= RULES["texto_medio"])
    report = {
        "modo": "diagnostico", "hashes_entradas": hashes, "html_locales": len(files),
        "fichas_con_galeria": dict(Counter(key[0] for key, gallery in galleries.items() if gallery)),
        "pares_revisados": len(rows), "censo_alta_media": len(census),
        "clasificaciones": dict(Counter(row["clasificacion"] for row in rows.values())),
        "censo_con_referencia_galeria_compartida": sum(bool(row["referencias_compartidas"]) for row in census),
        "muestra_independiente": {"semilla": SEED, "tamano_maximo_por_estrato": SAMPLE_SIZE,
                                 "resultados_por_estrato": sample_summary},
        "medios_entre_portales": {"pares": int(cross.sum()),
                                  "superan_texto_de_alta": int(cross_text.sum()),
                                  "de_ellos_con_banos_discrepantes": int((cross_text & evidence["bathrooms_difiere"]).sum())},
        "bajos_icasas_por_metodo": dict(methods_low_icasas), "grupos_preventivos": groups,
        "casos_especificos": [rows[k] for k in rows if "caso_especifico" in chosen[k]],
        "estimacion_conservadora": estimates, "inconsistencias": numeric,
        "acciones_numericas": dict(Counter(row["accion_propuesta"] for row in numeric)),
        "precio_nominal_pendiente_fuera_de_las_35": [
            {"source": row["source"], "listing_id": row["listing_id"],
             "valor_anterior": row["decision_precio"]["anterior"], "propuesta": "mantener_fuera_de_entrenamiento"}
            for row in json.loads((INTERIM / "limpieza_registro.json").read_bytes())["registros"]
            if row["decision_precio"]["motivo"] == "sin_precio_de_venta_usd_verificable"
        ],
    }
    pd.DataFrame(rows.values()).to_csv(CSV_PATH, index=False, encoding="utf-8")
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("pares_revisados", "censo_alta_media", "clasificaciones",
                                                  "acciones_numericas", "estimacion_conservadora")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
