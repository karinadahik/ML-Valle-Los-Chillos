"""Auditoría complementaria de duplicados con datos y HTML locales."""

import json
import re
from collections import Counter
from hashlib import sha256

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from ..geolocation.auditar_geocodificacion import HTML_ROOT, audit_html
from ..geolocation.normalizar_ubicaciones import load_catalog, normalized
from .detectar_duplicados import GENERIC, INTERIM, KEY, RULES, compare
from .validar_duplicados import CSV_PATH, REPORT_PATH, icasas, load_inputs, pair_key, plusvalia

OUTPUT = INTERIM / "deduplicacion_complementaria_registro.json"
REVIEW = INTERIM / "muestra_revision_manual.csv"
SEED = 421
LEVELS = ("descartado", "baja", "media", "alta")
FIELDS = ("property_type", "parish", "sector", "price_usd", "construction_m2", "land_m2",
          "total_m2", "bedrooms", "bathrooms", "half_bathrooms", "parking")
CODE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{1,47}")


def char_scores(values, left, right):
    # Se aplican las mismas exclusiones comerciales que en el modelo de
    # palabras. Se preservan las grafías restantes para los fragmentos.
    texts = [normalized(value) for value in values.fillna("")]
    generic = set(GENERIC)
    masked = [" ".join(word for word in re.findall(r"[^\W\d_]+", value) if word not in generic)
              for value in texts]
    vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=2, max_df=.20,
                                 sublinear_tf=True, dtype=np.float32)
    if len(masked) < 10 or not any(masked):
        return np.zeros(len(left), dtype=np.float32), texts
    try:
        vectors = vectorizer.fit_transform(masked)
    except ValueError as error:
        if "empty vocabulary" not in str(error) and "After pruning" not in str(error):
            raise
        return np.zeros(len(left), dtype=np.float32), texts
    return cosine_similarity(vectors)[left, right], texts


def code_key(value):
    # Limita la lectura a códigos compactos. No se exportan cadenas ni
    # hashes de referencia y nunca se consultan campos de propietario.
    if not isinstance(value, (str, int)) or isinstance(value, bool):
        return None
    code = str(value).strip().casefold()
    if not CODE.fullmatch(code) or code in {"null", "none", "false", "na", "n-a", "s-c"} or not any(c.isdigit() for c in code):
        return None
    return sha256(code.encode()).hexdigest()


def html_evidence(inspector, portal):
    def inspect(card, item, fields, catalog):
        flags, evidence = inspector(card, item, fields, catalog)
        listing_id = item["postingId"] if portal == "Plusvalía" else item["item_id"]
        listing_code = code_key(listing_id)
        # Los campos de portal se auditan como códigos de alcance desconocido.
        # No se les atribuye semántica de vivienda por su nombre.
        candidates = {name: item.get(name) for name in ("postingCode", "alphanumeric_key")}
        for name in ("sku", "productID", "identifier"):
            tag = card.select_one(f'meta[itemprop="{name}"][content]')
            candidates[f"dom.{name}"] = tag.get("content") if tag else None
        for name, value in candidates.items():
            if isinstance(value, (str, int)) and not isinstance(value, bool) and str(value).strip():
                flags.add(f"campo_presente:{name}")
            if key := code_key(value):
                if key == listing_code:
                    flags.add(f"equivale_id_publicacion:{name}")
                else:
                    evidence.add((f"codigo:{name}", key))
        if portal == "Plusvalía" and (item.get("units") or item.get("developmentFeatures")):
            flags.add("estructura_proyecto_presente")
        return flags, evidence
    return inspect


def synthetic_pairs(base, rng):
    # Por cada ficha base se crean dos variantes en memoria. El negativo
    # es una vivienda distinta por construcción del control, con texto y
    # cifras cercanas para representar el caso difícil de un mismo proyecto.
    rows, targets = [], []
    for i, (_, record) in enumerate(base.iterrows()):
        index = len(rows)
        original = record.to_dict()
        positive = original.copy()
        negative = original.copy()
        for label, row in (("base", original), ("positiva", positive), ("negativa", negative)):
            row["listing_id"] = f"sintetico-{i}-{label}"
        positive["price_usd"] = float(original["price_usd"]) * (1 + rng.choice([-.08, .05, .12]))
        # Se preserva el sentido de una lista de palabras alterando orden
        # y grafía. La variante no representa un anuncio publicado.
        words = str(original["description"]).split()
        cut = max(1, len(words) // 3)
        altered = [word[:-1] if j % 7 == 0 and len(word) > 5 else word
                   for j, word in enumerate(words[cut:] + words[:cut])]
        positive["description"] = " ".join(altered)
        title = str(original["title"]).split()
        positive["title"] = " ".join(title[1:] + title[:1])
        for field in (("parish", "parking"), ("sector", "bedrooms"), ("title", "land_m2"))[i % 3]:
            positive[field] = pd.NA
        negative["description"] = (
            " ".join(words[:max(3, len(words) // 2)]) +
            " distribución lateral con acceso independiente y dormitorio en planta baja")
        negative["title"] = original["title"]
        negative["construction_m2"] = float(original["construction_m2"]) + 2
        negative["bathrooms"] = int(original["bathrooms"]) + 1
        rows.extend((original, positive, negative))
        targets.extend(((index, index + 1, True), (index, index + 2, False)))
    return pd.DataFrame(rows), targets


def synthetic_metrics(frame, targets, scorer=None):
    options = {} if scorer is None else {"scorer": scorer}
    left, right, levels, _, _, _ = compare(frame, **options)
    expected = {(i, j): positive for i, j, positive in targets}
    distributions = {"positivos": Counter(), "negativos": Counter()}
    for idx, (i, j) in enumerate(zip(left, right)):
        if (i, j) in expected:
            kind = "positivos" if expected[i, j] else "negativos"
            distributions[kind][LEVELS[levels[idx]]] += 1
    return {kind: {"total": sum(counts.values()), "recuperados": sum(counts.values()) - counts["descartado"],
                   "prioridad_alta_o_media": counts["alta"] + counts["media"],
                   "por_nivel": {label: counts[label] for label in LEVELS}}
            for kind, counts in distributions.items()}


def load_validation():
    rows = pd.read_csv(CSV_PATH, dtype={"listing_id_a": str, "listing_id_b": str}, keep_default_na=False)
    report = json.loads(REPORT_PATH.read_bytes())
    if len(rows) != report["pares_revisados"]:
        raise ValueError("El CSV y el registro de validación tienen conteos distintos.")
    return {pair_key(row): row for row in rows.to_dict("records")}


def main():
    detection, frame, hashes = load_inputs()
    validated = load_validation()
    hashes.update({path.name: sha256(path.read_bytes()).hexdigest() for path in (CSV_PATH, REPORT_PATH)})
    keys = list(frame[KEY].itertuples(index=False, name=None))
    expected = set(keys)
    html, files, observed, errors = audit_html(dict.fromkeys(keys, {"registradas": set()}), load_catalog(),
                                              inspectors=(html_evidence(plusvalia, "Plusvalía"),
                                                          html_evidence(icasas, "iCasas")))
    if errors or set(html) != expected:
        raise ValueError(f"Cruce HTML incompleto: {len(errors)} incidencias, {len(expected - set(html))} fichas ausentes.")
    galleries = {key: {value for name, value in row["senales"] if name == "galeria"} for key, row in html.items()}
    codes = {key: {(name, value) for name, value in row["senales"] if name.startswith("codigo:")}
             for key, row in html.items()}
    frequencies = Counter(asset for gallery in galleries.values() for asset in gallery)
    coverage = {}
    for source in sorted({key[0] for key in keys}):
        selected = [key for key in keys if key[0] == source]
        present = Counter(flag for key in selected for flag in html[key]["campos"])
        code_counts = Counter(name for key in selected for name, _ in codes[key])
        same_code = Counter((name, value) for key in selected for name, value in codes[key])
        coverage[source] = {
            "html": sum(item["source"] == source for item in files),
            "fichas_en_html_contando_apariciones": sum(count for key, count in observed.items() if key[0] == source),
            "claves_distintas_html": sum(key[0] == source for key in observed),
            "claves_dataset_cruzadas": len(selected), "apariciones_dataset_cruzadas": sum(observed[key] for key in selected),
            "claves_html_fuera_del_dataset": sum(key[0] == source and key not in expected for key in observed),
            "fichas_con_galeria": sum(bool(galleries[key]) for key in selected),
            "indicadores_codigo": dict(present), "codigos_compactos_por_campo": dict(code_counts),
            "valores_compartidos_por_campo": dict(Counter(name for (name, _), count in same_code.items() if count > 1)),
        }

    left, right, original, _, word, _ = compare(frame)
    _, _, characters, _, char, _ = compare(frame, scorer=char_scores)
    if len(left) != detection["pares_evaluados"] or any(
        int(np.count_nonzero(original == level)) != detection["niveles"][label] for level, label in enumerate(LEVELS)
    ):
        raise ValueError("La detección de palabras no reproduce el diagnóstico aprobado.")
    index = {key: i for i, key in enumerate(keys)}

    def ordinal(a, b):
        i, j = index[a], index[b]
        return i * (2 * len(keys) - i - 1) // 2 + j - i - 1

    def details(k):
        i, j = int(left[k]), int(right[k])
        a, b = keys[i], keys[j]
        prior_row = validated.get((a, b), {})
        shared = galleries[a] & galleries[b]
        shared_codes = sorted({f"{name_a}/{name_b}" for name_a, code_a in codes[a] for name_b, code_b in codes[b]
                               if code_a == code_b})
        info = {"source_a": a[0], "listing_id_a": a[1], "source_b": b[0], "listing_id_b": b[1],
                "particion_a": frame.at[i, "particion"], "particion_b": frame.at[j, "particion"],
                "nivel_palabras": LEVELS[original[k]], "nivel_caracteres": LEVELS[characters[k]],
                "grupo_preventivo_a": prior_row.get("grupo_preventivo_a", ""),
                "grupo_preventivo_b": prior_row.get("grupo_preventivo_b", ""),
                "galeria_referencias_compartidas": len(shared),
                "galeria_referencias_solo_en_el_par": sum(frequencies[asset] == 2 for asset in shared),
                "galeria_referencias_reutilizadas_en_otras_fichas": sum(frequencies[asset] > 2 for asset in shared),
                "campos_codigo_compartidos_alcance_no_verificado": "|".join(shared_codes),
                "discrepancias": "|".join(name for name, values in word.items() if name.endswith("_difiere") and values[k]),
                "motivo_documental": prior_row.get("motivo", "sin_referencia_de_unidad_verificable"),
                "conclusion_documental": "identidad_indeterminada",
                "evidencia_faltante": "identificador verificable de unidad o evidencia independiente equivalente"}
        for field in ("titulo", "descripcion"):
            for label, scores in (("palabras", word), ("caracteres", char)):
                info[f"coseno_{field}_{label}"] = round(float(scores[f"coseno_{field}"][k]), 4)
        for suffix, row in (("a", i), ("b", j)):
            for field in FIELDS:
                value = frame.at[row, field]
                info[f"{field}_{suffix}"] = None if pd.isna(value) else value.item() if isinstance(value, np.generic) else value
        return info

    highs = sorted(np.flatnonzero(original == 3).tolist())
    gallery_pairs = sorted(ordinal(*pair) for pair, row in validated.items() if int(row["referencias_compartidas"]))
    # Se analiza también la lista completa de medios cruzados. El orden
    # prioriza la mejor señal textual de ambos campos y métodos.
    cross = (frame["source"].to_numpy()[left] != frame["source"].to_numpy()[right])
    def priority(k):
        combined = max(float(word["coseno_descripcion"][k]) + float(word["coseno_titulo"][k]),
                       float(char["coseno_descripcion"][k]) + float(char["coseno_titulo"][k]))
        return -combined, k

    cross_media = sorted(np.flatnonzero(cross & (original == 2)).tolist(), key=priority)
    new = sorted(np.flatnonzero((original == 0) & (characters >= 2)).tolist(), key=priority)
    sample = []
    sections = ((highs, "alta_original", 13), (gallery_pairs, "galeria_compartida", 4),
                (cross_media, "entre_portales", 5), (new, "recuperado_por_caracteres", 5))
    included = set()
    for candidates, reason, quota in sections:
        picks = [k for k in candidates if k not in included][:quota]
        for k in picks:
            sample.append({"prioridad": len(sample) + 1, "motivo_prioridad": reason, **details(k),
                           "decision_esperada": "misma vivienda | viviendas diferentes | indeterminado",
                           "mi_decision": "", "mi_evidencia": "", "mis_notas": ""})
        included.update(picks)

    rng = np.random.default_rng(SEED)
    training_pool = frame.dropna(subset=["title", "description", "construction_m2", "bathrooms", "price_usd"])
    training_pool = training_pool[training_pool["description"].str.split().str.len() >= 12]
    bases = rng.choice(training_pool.index.to_numpy(), size=64, replace=False)
    controls = {}
    for name, indices in (("ajuste_exploratorio", bases[:32]), ("evaluacion_reservada", bases[32:])):
        generated, targets = synthetic_pairs(frame.loc[indices], rng)
        controls[name] = {"bases": frame.loc[indices, KEY].to_dict("records"),
                          "palabras": synthetic_metrics(generated, targets),
                          "caracteres": synthetic_metrics(generated, targets, char_scores)}

    transitions = [{"palabras": a, "caracteres": b, "pares": int(np.count_nonzero((original == i) & (characters == j)))}
                   for i, a in enumerate(LEVELS) for j, b in enumerate(LEVELS)]
    # Un nombre de archivo tampoco constituye autorización de uso. En esta
    # fase solo se comprueba la disponibilidad local bajo el árbol de datos.
    images = sum(path.is_file() and path.suffix.casefold() in {".jpg", ".jpeg", ".png", ".webp", ".avif", ".gif", ".tiff"}
                 for path in HTML_ROOT.parent.rglob("*"))
    report = {
        "hashes_entradas": hashes, "html": coverage, "inventario_html": files, "incidencias_html": errors,
        "codigos": {"id_publicacion": ["postingId", "item_id"], "id_unidad_verificados": 0,
                    "campos_comerciales": ["postingCode", "alphanumeric_key", "meta sku/productID/identifier"],
                    "galeria": "referencia de recurso; no identifica la vivienda ni la fotografía por contenido"},
        "auditoria_altos": [details(k) for k in highs],
        "auditoria_galerias_compartidas": [details(k) for k in gallery_pairs],
        "auditoria_mejores_cruces": [details(k) for k in cross_media[:10]],
        "transiciones": transitions, "nuevos_media_alta": len(new),
        "comparacion_textual": {"caracteres": "char_wb (3, 5)", "mismos_cortes": RULES,
                               "levenshtein": "no evaluado: misma familia de señal textual"},
        "controles": {"semilla": SEED, **controls, "etiqueta_fisica": "no inferida a partir de simulaciones"},
        "fotografias": {"archivos_locales_en_data": images, "uso_autorizado_verificado": False,
                        "phash_hamming": "no ejecutados; faltan fotografías locales de anuncios con autorización verificada"},
        "muestra_manual": {"pares": len(sample), "por_motivo": dict(Counter(row["motivo_prioridad"] for row in sample))},
    }
    # Conserva decisiones ya ingresadas al volver a generar la misma muestra.
    if REVIEW.exists():
        saved = pd.read_csv(REVIEW, dtype=str, keep_default_na=False, encoding="utf-8-sig")
        previous = {pair_key(row): row for row in saved.to_dict("records")}
        for row in sample:
            for column in ("mi_decision", "mi_evidencia", "mis_notas"):
                row[column] = previous.get(pair_key(row), {}).get(column, "")
    pd.DataFrame(sample).to_csv(REVIEW, index=False, encoding="utf-8-sig")
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"cobertura": coverage, "muestra": report["muestra_manual"], "nuevos_media_alta": len(new)},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
