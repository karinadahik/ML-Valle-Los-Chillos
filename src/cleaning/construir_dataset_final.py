"""Materializa las decisiones de cierre sin modificar los datos históricos."""

import json
import re
from collections import Counter
from hashlib import sha256

import pandas as pd

from ..geolocation.auditar_geocodificacion import HTML_ROOT, audit_html
from ..geolocation.normalizar_ubicaciones import load_catalog, normalized
from ..scraping.consolidar_plusvalia import COLUMNS, INTERIM, KEY, ROOT, column_coverage, read_source
from ..scraping.inspeccionar_icasas import node_text
from .deduplicacion_complementaria import OUTPUT as COMPLEMENTO, REVIEW
from .detectar_duplicados import PAIR_LOG
from .limpiar_dataset import LOG, OUTPUTS
from .validar_duplicados import REPORT_PATH, pair_key

PROCESSED = ROOT / "data" / "processed"
OUT = {"final": PROCESSED / "dataset_final.csv", "pendiente": INTERIM / "dataset_pendiente_final.csv",
       "reservado": INTERIM / "duplicados_reservados.csv"}
SUSPECT = {("iCasas", "3ddd-85fb-e508c5f0-556a994bce88-415a"): 350,
           ("iCasas", "2e19-bedd-f9c987d6-7cb11414950-1273"): 580}
# Las decisiones se atan a identificadores, no a posiciones reutilizables de un CSV.
APPROVED = {
    1: ("149145758", "151121218"),
    2: ("149573606", "149573609"),
    5: ("2cb4-aacb-19e95c1-87a2b7729b8e-7d57", "ffb5-a6af-19db328-51c1780f9764-7125"),
    12: ("8e0-97d6-4a01da92-eb3b2701bbf0-38dd", "de9b-8e7e-22985bfa-617c7317bce0-39ce"),
    13: ("e958-9906-19fe3b5-51dc7d1238b7-8038", "ed7-b9ed-1a0a216-90a4669d91a7-76f5"),
    21: ("151248432", "d3ab-bee4-19e18e8-e6d310442ebe-746b"),
    22: ("151720666", "ac6d-a26e-19c499a-69362c485c11-787f"),
}
WITHHELD = ("title", "description", "url", "location_raw")
UNKNOWN = "identidad_indeterminada"


def local_price(card, entry, *_):
    # Se contrastan etiquetas en memoria. El registro conserva solo
    # indicadores y montos del anuncio, sin publicar texto libre.
    text = normalized(" ".join(node_text(card, selector) or "" for selector in ("h2.title", "p.description")))
    indicators = {
        "mencion_alquiler": r"\b(?:alquiler|arrienda|arriendo|renta)\b",
        "periodicidad_mensual": r"\b(?:mensual|por mes|al mes)\b",
        "mencion_venta": r"\b(?:venta|vende)\b",
        "mencion_cuota": r"\b(?:cuota|entrada|reserva)\b",
    }
    flags = {name for name, pattern in indicators.items() if re.search(pattern, text)}
    return flags, {(entry["item_category2"], entry["currency"], entry["price"])}


def choose_representative(rows, a, b, state):
    # Una ficha elegible prevalece sobre una pendiente. Después se compara
    # completitud de los atributos utilizables ya corregidos, excluyendo
    # campos administrativos y texto libre de la puntuación principal.
    fields = [field for field in COLUMNS if field not in (*WITHHELD, *KEY, "extraction_date")]
    def rank(key):
        row = rows.loc[key]
        return (state[key]["salida"] == "final", int(row[fields].notna().sum()),
                int(row[list(WITHHELD)].notna().sum()))

    scores = {key: rank(key) for key in (a, b)}
    kept, removed = sorted((a, b), key=lambda key: tuple(-int(value) for value in scores[key]) + key)
    return kept, removed, {"representante": list(scores[kept]), "reservado": list(scores[removed])}


def model_groups(keys, historical):
    # Se conservan los grupos preventivos completos como barreras ante
    # fugas. No representan viviendas confirmadas. Los demás IDs son estables.
    prior = {tuple(row[field] for field in KEY): group["grupo"]
             for group in historical for row in group["miembros"]}
    return pd.DataFrame([{**dict(zip(KEY, key)), "grupo_preventivo": prior.get(key) or
                          "S-" + sha256(json.dumps(key, ensure_ascii=False).encode()).hexdigest()[:20]}
                         for key in keys])


def value_or_none(value):
    if pd.isna(value):
        return None
    return value.item() if hasattr(value, "item") else value


def release_view(frame, catalog):
    # Los campos de mayor exposición se preservan en los registros
    # históricos locales y quedan nulos en los tres CSV de cierre.
    frame = frame.copy()
    aliases, general, _ = catalog
    allowed = {entry[0] for entry in aliases.values()} | set(general.values())
    frame[list(WITHHELD)] = pd.NA
    for field in ("location", "parish", "sector"):
        frame[field] = frame[field].where(frame[field].isin(allowed))
    return frame


def main():
    validation = json.loads(REPORT_PATH.read_bytes())
    detection = json.loads(PAIR_LOG.read_bytes())
    complement = json.loads(COMPLEMENTO.read_bytes())
    inputs = {}
    frames = []
    for partition, filename in OUTPUTS.items():
        path = INTERIM / filename
        part, digest = read_source(path, id_pattern=r"[0-9a-fA-F-]+")
        if filename in detection["hashes_entradas"] and detection["hashes_entradas"][filename] != digest:
            raise ValueError(f"Entrada distinta de la revisada: {filename}.")
        inputs[filename] = digest
        frames.append(part.assign(particion=partition))
    raw = pd.concat(frames, ignore_index=True).set_index(KEY)
    cleaning = json.loads(LOG.read_bytes())
    state = {(row["source"], row["listing_id"]): {
        "particion_anterior": row["salida"], "salida": "final" if row["salida"] == "limpio" else row["salida"],
        "motivo": row["decision_territorial"]["motivo"], "cambios": []} for row in cleaning["registros"]}
    if len(raw) != 1624 or not raw.index.is_unique or set(raw.index) != set(state) or any(
        state[key]["particion_anterior"] != partition for key, partition in raw["particion"].items()
    ):
        raise ValueError("Las particiones de entrada no reproducen la limpieza original.")
    rows = raw.drop(columns="particion").copy()
    for path in (LOG, PAIR_LOG, REPORT_PATH, COMPLEMENTO, REVIEW):
        inputs[path.name] = sha256(path.read_bytes()).hexdigest()
    for filename in (LOG.name, REPORT_PATH.name, PAIR_LOG.name):
        if complement["hashes_entradas"][filename] != inputs[filename]:
            raise ValueError(f"Se modificó el registro revisado: {filename}.")

    corrections = validation["inconsistencias"]
    if len(corrections) != 35 or len({(r["source"], r["listing_id"], r["variable_propuesta"]) for r in corrections}) != 35:
        raise ValueError("Se requieren 35 propuestas numéricas individuales.")
    for alert in corrections:
        key = (alert["source"], alert["listing_id"])
        field = alert["variable_propuesta"]
        old = value_or_none(rows.at[key, field])
        if (alert["accion_propuesta"] != "convertir_predictora_a_nulo" or field not in {"construction_m2", "hoa_fee_usd"}
                or old != alert["valor_anterior_propuesta"]):
            raise ValueError(f"Propuesta numérica incompatible para {key}.")
        rows.at[key, field] = pd.NA
        state[key]["cambios"].append({"variable": field, "anterior": old, "nuevo": None,
                                       "evidencia": alert["evidencia_estructurada_html"], "motivo": alert["fundamento"]})

    catalog = load_catalog()
    html, _, _, errors = audit_html(dict.fromkeys(SUSPECT, {"registradas": set()}), catalog,
                                   inspectors=(local_price, local_price))
    if errors or set(html) != set(SUSPECT):
        raise ValueError("No se pudo verificar la fuente de los dos precios señalados.")
    for key, price in SUSPECT.items():
        if rows.at[key, "price_usd"] != price:
            raise ValueError(f"El precio del anuncio {key} cambió respecto al revisado.")
        # El portal registra la cifra, pero esta evidencia no demuestra
        # que represente todo el precio de venta del inmueble.
        state[key].update(salida="pendiente", motivo="precio_completo_de_venta_no_verificado",
                          precio_usd=price, evidencia_precio=sorted(html[key]["senales"]),
                          indicadores_precio=sorted(html[key]["campos"]))
    for entry in validation["precio_nominal_pendiente_fuera_de_las_35"]:
        key = (entry["source"], entry["listing_id"])
        if rows.at[key, "price_usd"] != 1 or state[key]["salida"] != "pendiente":
            raise ValueError("El precio nominal debía permanecer pendiente.")
        state[key].update(motivo="precio_nominal_de_venta_no_verificado", precio_usd=1)

    sample = pd.read_csv(REVIEW, dtype={"listing_id_a": str, "listing_id_b": str}, keep_default_na=False)
    if sorted(sample["prioridad"].tolist()) != list(range(1, 28)) or sample.apply(pair_key, axis=1).nunique() != 27:
        raise ValueError("Se requieren los 27 pares documentales distintos.")
    reviewed = []
    for row in sample.sort_values("prioridad").to_dict("records"):
        number = row["prioridad"]
        a, b = pair_key(row)
        if a not in state or b not in state:
            raise ValueError("El par debe corresponder a dos anuncios de entrada.")
        review = {key: row[key] for key in ("prioridad", "nivel_palabras", "nivel_caracteres", "discrepancias",
                                             "galeria_referencias_compartidas", "evidencia_faltante",
                                             "galeria_referencias_reutilizadas_en_otras_fichas",
                                             "coseno_titulo_palabras", "coseno_titulo_caracteres",
                                             "coseno_descripcion_palabras", "coseno_descripcion_caracteres")}
        review["comparacion_publica"] = {
            field: [value_or_none(rows.at[key, field]) for key in (a, b)]
            for field in ("property_type", "price_usd", "construction_m2", "land_m2", "bedrooms", "bathrooms", "parking")
        }
        review.update(anuncios=[dict(zip(KEY, key)) for key in (a, b)], resultado=UNKNOWN)
        if number in APPROVED:
            if (a[1], b[1]) != APPROVED[number] or any(state[key]["salida"] in {"reservado", "excluido"} for key in (a, b)):
                raise ValueError(f"El par aprobado {number} cambió o reutiliza una reserva.")
            kept, reserved, score = choose_representative(rows, a, b, state)
            state[reserved].update(salida="reservado", motivo="reserva_documental_por_duplicado_probable",
                                   par=number, representante=dict(zip(KEY, kept)))
            review.update(resultado="duplicado_probable_no_confirmado", representante=dict(zip(KEY, kept)),
                          reservado=dict(zip(KEY, reserved)), puntajes_calidad=score)
        reviewed.append(review)

    release = release_view(rows, catalog)
    summary = {}
    outputs = {}
    covered = []
    for category in (*OUT, "excluido"):
        keys = [key for key in rows.index if state[key]["salida"] == category]
        covered.extend(keys)
        part = release.loc[keys].reset_index()[COLUMNS]
        summary[category] = {"filas": len(part), "cobertura": column_coverage(part),
                             "distribucion": [{"source": source, "tipo": kind, "filas": int(count)}
                                              for (source, kind), count in part.groupby(["source", "property_type"]).size().items()]}
        outputs[category] = part
    if len(covered) != len(state) or set(covered) != set(state):
        raise ValueError("El cierre no contabiliza cada clave una sola vez.")
    final = outputs["final"]
    if not final["price_usd"].gt(0).fillna(False).all() or any(
        state[key]["particion_anterior"] != "limpio" for key in final[KEY].itertuples(index=False, name=None)
    ):
        raise ValueError("El conjunto final contiene fichas sin precio o elegibilidad.")
    groups = model_groups(list(final[KEY].itertuples(index=False, name=None)), detection["grupos_potenciales"])
    if list(groups[KEY].itertuples(index=False, name=None)) != list(final[KEY].itertuples(index=False, name=None)):
        raise ValueError("El archivo de grupos y el dataset final no coinciden.")
    for key in rows.index:
        fields = [field for field in rows.columns if pd.notna(rows.at[key, field]) and pd.isna(release.at[key, field])]
        if fields:
            state[key]["campos_omitidos_en_exportacion"] = fields

    report = {"entradas_sha256": inputs, "salidas": summary, "revisiones_de_pares": reviewed,
              "correcciones_numericas": dict(Counter(alert["variable_propuesta"] for alert in corrections)),
              "grupos_por_tamano": dict(sorted(Counter(groups.groupby("grupo_preventivo").size().tolist()).items())),
              "registros": [{**dict(zip(KEY, key)), **value} for key, value in state.items()]}
    for category, path in OUT.items():
        outputs[category].to_csv(path, index=False, encoding="utf-8")
    groups.to_csv(PROCESSED / "grupos_preventivos.csv", index=False, encoding="utf-8")
    (INTERIM / "construccion_final_registro.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({key: value["filas"] for key, value in summary.items()}, ensure_ascii=False))


if __name__ == "__main__":
    main()

# Prompt de implementación y decisiones de cierre.
# # Fase 4.3 — Cierre definitivo de ingeniería de datos
#
# El equipo ha decidido cerrar la etapa de experimentación y comenzar Machine Learning. Se realizó una revisión documental asistida por IA de los 27 pares de `muestra_revision_manual.csv`, contrastándolos con el dataset.
#
# ## 1. Cierre de deduplicación
#
# Incorpora las siguientes conclusiones de la revisión:
#
# - Pares 1, 2, 5, 12, 13 y 21: duplicados probables, no confirmados físicamente.
# - Par 22: candidato especialmente sólido entre portales, correspondiente a los anuncios `151720666` de Plusvalía y `ac6d-a26e-19c499a-69362c485c11-787f` de iCasas. Coinciden precio, ubicación, descripción y características poco comunes.
# - Para el par 22, conserva en el dataset principal el registro con mayor calidad y completitud. Separa el otro como duplicado probable, conservando su trazabilidad y posibilidad de recuperación.
# - Conserva los demás anuncios elegibles cuando no exista evidencia suficiente para excluirlos.
# - Documenta individualmente la revisión de los 27 pares, utilizando la evidencia disponible. No inventes confirmaciones de identidad física ni validaciones humanas.
# - Mantén los grupos preventivos para controlar la fuga de información.
# - No realices nuevos experimentos de deduplicación.
#
# ## 2. Correcciones finales
#
# - Revisa y resuelve las 35 inconsistencias numéricas identificadas anteriormente, siguiendo la evidencia documentada.
# - Revisa los precios de USD 350 y USD 580 de los anuncios de iCasas:
#   - `3ddd-85fb-e508c5f0-556a994bce88-415a`
#   - `2e19-bedd-f9c987d6-7cb11414950-1273`
# - Si no existe evidencia suficiente de que representan precios completos de venta, sepáralos como pendientes.
# - Mantén separado el anuncio de USD 1.
# - Conserva los valores extremos plausibles.
# - No imputes, escales, codifiques ni realices Feature Selection todavía.
# - Mantén el esquema original de 27 columnas.
#
# ## 3. Dataset definitivo
#
# Implementa `src/cleaning/construir_dataset_final.py`.
#
# Genera:
#
# - `data/processed/dataset_final.csv`
# - `data/processed/grupos_preventivos.csv`
# - `data/interim/dataset_pendiente_final.csv`
# - `data/interim/duplicados_reservados.csv`
# - `data/interim/construccion_final_registro.json`
# - `docs/dataset_final.md`
# - `docs/diccionario_datos.md`
#
# Garantiza:
#
# - Integridad y trazabilidad de los 1.624 anuncios originales.
# - Identificadores únicos por `source + listing_id`.
# - Precio objetivo positivo y elegibilidad territorial.
# - Correspondencia exacta entre el dataset final y los grupos preventivos.
# - Identificadores individuales para anuncios sin relaciones.
# - Conservación de los originales.
# - Ausencia de datos personales en los archivos destinados al modelado y entrega.
# - Reporte de anuncios finales, pendientes, reservados y excluidos.
# - Documentación de valores faltantes, unidades y significado de las 27 variables.
#
# No presentes el número de anuncios finales como número confirmado de viviendas físicamente únicas.
#
# ## 4. Reorganización del proyecto
#
# El proyecto utilizará un notebook principal de Google Colab como informe académico y pipeline de Machine Learning.
#
# Revisa la estructura actual:
#
# - Conserva scripts, configuraciones, pruebas y documentación necesarios para reproducir la ingeniería de datos.
# - Conserva `notebooks/` para el notebook principal.
# - Elimina únicamente carpetas estructurales vacías que resulten redundantes con el nuevo enfoque.
# - Evalúa `models/`, `reports/`, `src/modeling/`, `src/evaluation/` y `src/preprocessing/`. Si contienen únicamente marcadores vacíos y no tienen referencias necesarias, pueden retirarse.
# - No elimines datos originales, registros históricos, scripts funcionales ni evidencias de las decisiones metodológicas.
# - No elimines el entorno virtual local.
# - Mantén los archivos restringidos y voluminosos fuera de Git.
#
# ## 5. Documentación académica
#
# Actualiza `README.md` y los documentos técnicos para utilizar una redacción académica y profesional desde la perspectiva del equipo.
#
# - Elimina referencias innecesarias al Chat Master, aprobaciones entre chats e instrucciones internas de trabajo.
# - Conserva `AGENTS.md` como archivo de instrucciones internas.
# - Conserva íntegro el registro histórico de prompts.
# - Verifica el requisito de incluir los prompts como comentarios en el código correspondiente.
# - Actualiza las instrucciones de reproducción.
# - Documenta las limitaciones de deduplicación, geolocalización y reutilización de datos.
#
# ## 6. Validación y entrega
#
# Añade pruebas unitarias y verifica la integridad de las salidas.
#
# Entrega un resumen compacto con:
#
# - Cantidad definitiva de anuncios.
# - Distribución por portal y tipo de vivienda.
# - Correcciones aplicadas.
# - Registros reservados, pendientes y excluidos.
# - Número y tamaños de grupos preventivos.
# - Archivos creados, modificados y carpetas retiradas.
# - Porcentajes de valores faltantes.
# - Comandos para mi ejecución personal.
#
# Prioriza simplicidad, rapidez, reproducibilidad y ahorro de tokens.
#
# No implementes todavía modelos predictivos. No hagas commit ni push automáticamente.
#
# El objetivo es cerrar ingeniería de datos en esta fase y comenzar inmediatamente el notebook de Machine Learning.
#
# Decisiones definitivas de reorganización aprobadas tras revisar el ZIP:
#
# - Elimina las carpetas models/, reports/, src/preprocessing/, src/modeling/ y src/evaluation/, incluyendo sus marcadores vacíos. Se ha comprobado que no contienen código funcional en el ZIP revisado. Verifica que esto siga siendo cierto en el estado actual.
# - Actualiza AGENTS.md, README.md, .gitignore y docs/arquitectura.md para reflejar la nueva estructura.
# - Todo el preprocesamiento, Feature Selection, entrenamiento, optimización, evaluación y visualizaciones se desarrollará en un notebook principal de Colab.
# - Conserva notebooks/, tests/, config/, docs/ y los scripts funcionales de ingeniería de datos.
# - Excluye del dataset final los duplicados probables cuya reserva se ha aprobado, conservando su registro auxiliar para trazabilidad.
# - No repitas las investigaciones anteriores ni abras nuevas fases de experimentación.
# - Simplifica la estructura y cierra definitivamente la ingeniería de datos.
#
# Estas decisiones están aprobadas. Procede con la implementación, pruebas y generación del dataset final. No hagas commit ni push automáticamente.
