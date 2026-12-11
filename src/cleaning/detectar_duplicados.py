"""Diagnóstico de posibles viviendas repetidas, sin modificar los anuncios."""

import json
import re
from collections import Counter, defaultdict
from hashlib import sha256

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from ..geolocation.cerrar_normalizacion import TRACE
from ..geolocation.normalizar_ubicaciones import normalized
from ..scraping.consolidar_plusvalia import INTERIM, KEY, read_source
from .auditar_calidad import REPORT
from .limpiar_dataset import LOG, OUTPUTS

PAIR_CSV = INTERIM / "duplicados_candidatos.csv"
PAIR_LOG = INTERIM / "deteccion_duplicados_registro.json"
SPECIAL = {"151290646", "151306426", "151200090"}
AREAS = ("construction_m2", "land_m2", "total_m2")
COUNTS = ("bedrooms", "bathrooms", "half_bathrooms", "parking", "floors")
RULES = {"area_estrecha_m2": 3, "area_estrecha_relativa": .03, "area_amplia_m2": 8,
         "area_amplia_relativa": .10, "precio_relativo": .15, "alicuota_usd": 10, "antiguedad_anios": 1,
         "texto_alto": .78, "texto_medio": .50, "texto_bajo": .28, "titulo_alto": .82,
         "semilla": 41, "muestra_por_estrato": 6}
GENERIC = """a al ante con de del desde el en es esta este la las los o para por se sin su un una y
    casa casas departamento departamentos venta vendo hermosa hermoso excelente oportunidad
    espectacular amplio amplia moderno moderna propiedad propiedades informes informacion
    contactanos contacto agenda visita vende ubicacion conjunto residencial inmobiliaria""".split()
UNIT = re.compile(r"\b(?:unidad|lote|casa|departamento)\s*(?:nro\.?|n[°º]|#)\s*([a-z0-9-]+)\b")


def text_scores(values, left, right):
    # Los términos comerciales y los números aislados quedan fuera del modelo.
    # TF-IDF reduce además el peso de frases repetidas entre muchas fichas.
    texts = [normalized(value) for value in values.fillna("")]
    vectorizer = TfidfVectorizer(stop_words=GENERIC, ngram_range=(1, 2), min_df=2, max_df=.20,
                                 token_pattern=r"(?u)\b[^\W\d_]{3,}\b", sublinear_tf=True, dtype=np.float32)
    if not any(texts):
        return np.zeros(len(left), dtype=np.float32), texts
    try:
        vectors = vectorizer.fit_transform(texts)
    except ValueError as error:
        if "empty vocabulary" not in str(error) and "After pruning" not in str(error) and "max_df corresponds" not in str(error):
            raise
        return np.zeros(len(left), dtype=np.float32), texts
    # Cada matriz densa contiene como máximo n² elementos; solo queda el
    # triángulo superior. Un vector vacío no aporta evidencia textual.
    matrix = cosine_similarity(vectors)
    return matrix[left, right], texts


def numeric_comparison(frame, field, left, right, absolute, relative=0):
    values = frame[field].to_numpy(dtype=float, na_value=np.nan)
    a, b = values[left], values[right]
    known = np.isfinite(a) & np.isfinite(b)
    distance = np.abs(a - b)
    tolerance = np.maximum(absolute, relative * np.maximum(np.abs(a), np.abs(b)))
    return known & (distance <= tolerance), known & (distance > tolerance)


def categorical_comparison(values, left, right):
    canonical = np.asarray([normalized(value) for value in values.fillna("")])
    a, b = canonical[left], canonical[right]
    comparable = (a != "") & (b != "")
    return comparable & (a == b), comparable & (a != b)


def compare(frame, *, scorer=text_scores):
    # Con 1.624 filas resulta más simple evaluar los 1,3 millones de pares
    # que bloquear por parroquia. Se vectorizan comparaciones por columna.
    left, right = np.triu_indices(len(frame), k=1)
    same_type, type_conflict = categorical_comparison(frame["property_type"], left, right)
    sector, sector_conflict = categorical_comparison(frame["sector"], left, right)
    parish, parish_conflict = categorical_comparison(frame["parish"], left, right)
    location, _ = categorical_comparison(frame["location"], left, right)
    # Una discrepancia de parroquia se registra, pero no veta un candidato.
    same_geo = sector | parish | location
    geo_conflict = parish_conflict | sector_conflict
    tight = {}
    wide = {}
    conflicts = {}
    for field in AREAS:
        tight[field], _ = numeric_comparison(frame, field, left, right, RULES["area_estrecha_m2"],
                                              RULES["area_estrecha_relativa"])
        wide[field], conflicts[field] = numeric_comparison(frame, field, left, right, RULES["area_amplia_m2"],
                                                            RULES["area_amplia_relativa"])
    counts = {}
    for field in COUNTS:
        counts[field], conflicts[field] = numeric_comparison(frame, field, left, right, 0)
    bedrooms = counts["bedrooms"]
    count_matches = np.stack(list(counts.values())).sum(axis=0)
    core_area = tight["construction_m2"] | tight["land_m2"]
    strict_area = core_area | tight["total_m2"]
    any_area = wide["construction_m2"] | wide["land_m2"] | wide["total_m2"]
    conflict = np.logical_or.reduce(list(conflicts.values()))
    broad_conflict = type_conflict | geo_conflict | conflict
    price, _ = numeric_comparison(frame, "price_usd", left, right, 0, RULES["precio_relativo"])
    fee, _ = numeric_comparison(frame, "hoa_fee_usd", left, right, RULES["alicuota_usd"])
    age, _ = numeric_comparison(frame, "age_years", left, right, RULES["antiguedad_anios"])
    title, titles = scorer(frame["title"], left, right)
    desc, descriptions = scorer(frame["description"], left, right)
    strong_text = (desc >= RULES["texto_alto"]) & (title >= RULES["texto_medio"])
    # Un título corto puede alcanzar coseno 1 por un solo término.
    # Para confianza media se exige apoyo de la descripción.
    medium_text = (desc >= RULES["texto_medio"]) | ((title >= RULES["titulo_alto"]) & (desc >= RULES["texto_bajo"]))
    weak_text = np.maximum(title, desc) >= RULES["texto_bajo"]
    high = same_type & strong_text & core_area & (count_matches >= 2) & ~broad_conflict
    medium = ~type_conflict & medium_text & ((strict_area & ((count_matches >= 1) | same_geo))
                                             | (same_geo & (count_matches >= 2) & ~conflict))
    # La huella numérica genera alertas bajas aun sin texto compartido.
    # Precio y otros atributos auxiliares se reportan sin activar reglas.
    numeric = strict_area & bedrooms & (same_geo | (count_matches >= 2))
    low = ~type_conflict & ((weak_text & (any_area | (same_geo & bedrooms))) | numeric)
    level = np.select([high, medium, low], [3, 2, 1], default=0)
    methods = np.select([high, medium, low & weak_text, low], ["texto_y_huella", "texto_y_contexto",
                                                               "texto_y_apoyo", "huella_para_revision"],
                        default="descartado").astype("U48")
    # Las posibles unidades distintas y las plantillas muy repetidas pueden
    # describir el mismo proyecto. Solo se retienen como pares de revisión.
    frequency = Counter(text for text in descriptions if text)
    units = [set(UNIT.findall(f"{a} {b}")) for a, b in zip(titles, descriptions)]
    same_project_risk = {}
    for k in np.flatnonzero(level):
        i, j = left[k], right[k]
        if units[i] and units[j] and units[i].isdisjoint(units[j]):
            level[k], methods[k] = 1, "unidades_rotuladas_distintas"
        elif descriptions[i] == descriptions[j] and frequency[descriptions[i]] >= 4:
            level[k], methods[k] = 1, "descripcion_repetida_posible_proyecto"
        else:
            continue
        same_project_risk[k] = True
    return left, right, level, methods, {
        "coseno_titulo": title, "coseno_descripcion": desc, "ambos_titulos": np.asarray([bool(x) for x in titles])[left]
        & np.asarray([bool(x) for x in titles])[right], "ambas_descripciones": np.asarray([bool(x) for x in descriptions])[left]
        & np.asarray([bool(x) for x in descriptions])[right], "tipo_coincide": same_type, "tipo_difiere": type_conflict,
        "ubicacion_coincide": location, "parroquia_coincide": parish, "sector_coincide": sector,
        "parroquia_difiere": parish_conflict,
        "sector_difiere": sector_conflict, "precio_cercano": price, "alicuota_cercana": fee, "antiguedad_cercana": age,
        **{f"{field}_cercano": value for field, value in (wide | counts).items()},
        **{f"{field}_difiere": value for field, value in conflicts.items()},
    }, same_project_risk


def potential_groups(n, left, right, level):
    # Los componentes de confianza alta o media son etiquetas preventivas
    # para particiones futuras. Solo un componente completo tiene respaldo
    # par a par. Las cadenas incompletas se marcan sin declarar identidad.
    neighbors = defaultdict(set)
    for k in np.flatnonzero(level >= 2):
        i, j = int(left[k]), int(right[k])
        neighbors[i].add(j)
        neighbors[j].add(i)
    membership, groups = {}, []
    for start in range(n):
        if start in membership or start not in neighbors:
            continue
        group = f"G{len(groups) + 1:04d}"
        stack, members = [start], []
        while stack:
            index = stack.pop()
            if index in membership:
                continue
            membership[index] = group
            members.append(index)
            stack.extend(neighbors[index] - membership.keys())
        complete = all(len(neighbors[i]) == len(members) - 1 for i in members)
        groups.append((group, sorted(members), complete))
    return membership, groups


def check_inconsistencies(audit, cleaning, frame):
    # Se verifica el valor que motivó cada alerta y cualquier cambio de sus
    # operandos. Las inconsistencias abiertas se heredan sin corregirlas.
    result = []
    for record in audit["registros"]:
        key = (record["source"], record["listing_id"])
        for finding in record["hallazgos"]:
            if finding["clasificacion"] != "inconsistencia_en_fuente":
                continue
            field = finding["campo"]
            related = {"supera_superficie_total": "total_m2",
                       "alicuota_iguala_o_supera_precio": "price_usd"}[finding["motivo"]]
            current, reference = frame.loc[key, [field, related]]
            if pd.isna(current) or pd.isna(reference):
                state = "no_evaluable_por_nulo"
            elif (current > reference if related == "total_m2" else current >= reference):
                state = "persiste"
            else:
                state = "ya_no_se_observa"
            changes = [change for change in cleaning[key]["cambios"] if change["variable"] in (field, related)]
            result.append({"source": key[0], "listing_id": key[1], "variable": field, "referencia": related,
                           "motivo_original": finding["motivo"], "valor_auditado": finding["valor"],
                           "valor_actual": None if pd.isna(current) else float(current),
                           "referencia_actual": None if pd.isna(reference) else float(reference),
                           "estado": state, "cambios_limpieza": changes})
    return result


def main():
    frames, hashes = [], {}
    for partition in ("limpio", "pendiente"):
        path = INTERIM / OUTPUTS[partition]
        frame, digest = read_source(path, id_pattern=r"[0-9a-fA-F-]+")
        frames.append(frame.assign(particion=partition))
        hashes[path.name] = digest
    frame = pd.concat(frames, ignore_index=True).sort_values(KEY, ignore_index=True)
    if frame.duplicated(KEY).any():
        raise ValueError("Las entradas deben tener claves únicas.")
    records = {}
    for path in (LOG, TRACE, REPORT):
        data = path.read_bytes()
        records[path] = json.loads(data)
        hashes[path.name] = sha256(data).hexdigest()
    if records[LOG]["sha256"] != records[REPORT]["sha256"]:
        raise ValueError("La auditoría y la limpieza deben referirse al mismo CSV geográfico.")
    cleaning, geography, audit = ({(r["source"], r["listing_id"]): r for r in records[path]["registros"]}
                                  for path in (LOG, TRACE, REPORT))
    keys = list(frame[KEY].itertuples(index=False, name=None))
    expected = {key for key, row in cleaning.items() if row["salida"] in ("limpio", "pendiente")}
    if expected != set(keys) or set(geography) != set(cleaning) or set(audit) != set(cleaning):
        raise ValueError("No coinciden las claves de entradas y trazabilidad.")
    if any(cleaning[key]["salida"] != partition for key, partition in zip(keys, frame["particion"])):
        raise ValueError("La partición no coincide con el registro de limpieza.")

    left, right, level, methods, evidence, project = compare(frame)
    membership, groups = potential_groups(len(frame), left, right, level)
    names = ("descartado", "baja", "media", "alta")

    def pair(k):
        i, j = int(left[k]), int(right[k])
        a, b = keys[i], keys[j]
        info = {"source_a": a[0], "listing_id_a": a[1], "source_b": b[0], "listing_id_b": b[1],
                "particion_a": frame.at[i, "particion"], "particion_b": frame.at[j, "particion"],
                "estado_geografico_a": geography[a]["estado"], "estado_geografico_b": geography[b]["estado"],
                "nivel": names[level[k]], "metodo": str(methods[k]), "grupo_a": membership.get(i),
                "grupo_b": membership.get(j), "posible_proyecto": k in project}
        info.update({name: bool(values[k]) if values.dtype == bool else round(float(values[k]), 4)
                     for name, values in evidence.items()})
        return info

    candidates = [pair(k) for k in np.flatnonzero(level)]
    csv = pd.DataFrame(candidates, columns=list(pair(0)) if len(left) else
                       ["source_a", "listing_id_a", "source_b", "listing_id_b", "nivel", "metodo"])
    rng = np.random.default_rng(RULES["semilla"])
    samples = {}
    for code, label in enumerate(names):
        pool = np.flatnonzero(level == code)
        samples[label] = [pair(k) for k in sorted(rng.choice(pool, size=min(len(pool), RULES["muestra_por_estrato"]),
                                                             replace=False))]
    # Añade descartados cercanos a la regla y los tres cruces solicitados.
    similarity = np.maximum(evidence["coseno_titulo"], evidence["coseno_descripcion"])
    near = np.flatnonzero((level == 0) & evidence["tipo_coincide"]
                          & (evidence["parroquia_coincide"] | evidence["construction_m2_cercano"])
                          & (similarity > 0) & (similarity < RULES["texto_bajo"]))
    samples["descartado_cercano"] = [
        pair(k) for k in sorted(rng.choice(near, size=min(len(near), RULES["muestra_por_estrato"]), replace=False))]
    special = {i for i, key in enumerate(keys) if key[1] in SPECIAL and key[0] == "Plusvalía"}
    special_pairs = [pair(k) for k in np.flatnonzero(np.isin(left, list(special)) & np.isin(right, list(special)))]
    indexed = frame.set_index(KEY)
    inconsistencies = check_inconsistencies(records[REPORT], cleaning, indexed)
    totals = Counter((p["nivel"], p["source_a"], p["source_b"], p["metodo"]) for p in candidates)
    report = {
        "modo": "diagnostico", "hashes_entradas": hashes, "reglas": RULES,
        "pares_evaluados": len(left), "filas_entrada": dict(frame["particion"].value_counts().items()),
        "niveles": {label: int(np.count_nonzero(level == code)) for code, label in enumerate(names)},
        "desglose": [{"nivel": label, "source_a": a, "source_b": b, "metodo": method, "pares": count}
                     for (label, a, b, method), count in sorted(totals.items())],
        "con_algun_pendiente": sum("pendiente" in (p["particion_a"], p["particion_b"]) for p in candidates),
        "grupos_potenciales": [{"grupo": group, "todos_los_pares_alta_o_media": complete,
                                "miembros": [dict(zip(KEY, keys[i])) for i in members]}
                               for group, members, complete in groups],
        "casos_especificos": special_pairs, "muestra": samples,
        "inconsistencias_resumen": dict(Counter(row["estado"] for row in inconsistencies)),
        "inconsistencias": inconsistencies,
    }
    csv.to_csv(PAIR_CSV, index=False, encoding="utf-8")
    PAIR_LOG.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("pares_evaluados", "niveles", "con_algun_pendiente",
                                                 "inconsistencias_resumen")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
