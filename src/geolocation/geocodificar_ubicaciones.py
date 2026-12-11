"""Piloto local por nombres públicos, sin escribir ubicaciones en el dataset."""

import argparse
import json
import re
from collections import Counter, defaultdict
from hashlib import file_digest, sha256
from importlib.metadata import version

import pyogrio
from shapely import line_merge, prepare, union_all

from ..scraping.consolidar_plusvalia import read_source
from ..scraping.inspeccionar_icasas import node_text
from .auditar_geocodificacion import INPUT, ROAD, SIGNALS, OUTPUT as AUDIT, audit_html, geographical_context, scan_signals
from .normalizar_ubicaciones import INTERIM, ROOT, load_catalog, normalized


GEO = ROOT / "data" / "geospatial"
LIMITS = GEO / "parroquias_nacional_2026.gpkg"
OUTPUT = INTERIM / "geocodificacion_piloto_registro.json"
OPTIMIZED = INTERIM / "geocodificacion_optimizada_registro.json"
MARGIN = 30
CONTROL_SIZE = 10
CABECERAS = {"170150", "170550"}
LAYERS = {
    "lines": "calle",
    "points": "lugar",
    "multipolygons": "lugar",
}


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def name_key(value):
    value = re.sub(r"[^\w]+", " ", normalized(value)).strip()
    return re.sub(r"^(?:av|avda|avenida|calle|pasaje|via|barrio|urbanizacion|urb)\s+", "", value)


def extract_osm(pbf, limits):
    # GDAL filtra por la extensión en el CRS del PBF. Se conservan las
    # geometrías completas para detectar vías o barrios que salen del área.
    bounds = tuple(limits.to_crs(4326).total_bounds)
    study = union_all(limits.geometry)
    prepare(study)
    index = defaultdict(list)
    counts = Counter()
    invalid = Counter()
    for layer, kind in LAYERS.items():
        frame = pyogrio.read_dataframe(pbf, layer=layer, bbox=bounds, where="name IS NOT NULL").to_crs(limits.crs)
        for _, row in frame.iterrows():
            tags = row.get("other_tags")
            tags = tags if isinstance(tags, str) else ""
            if kind == "calle":
                use = isinstance(row.get("highway"), str) and row["highway"] not in {"proposed", "construction"}
                category = "calle"
            else:
                place = str(row.get("place", ""))
                residential = place in {"neighbourhood", "suburb", "quarter", "hamlet"} or bool(
                    re.search(r'"place"=>"(?:neighbourhood|suburb|quarter|hamlet)"|"landuse"=>"residential"', tags)
                )
                public = any(isinstance(row.get(tag), str) for tag in ("amenity", "leisure", "shop")) or bool(
                    re.search(r'"(?:amenity|leisure|shop|tourism)"=>', tags)
                )
                use = residential or public
                category = "barrio" if residential else "referencia_publica"
            geometry = row.geometry
            if not use or geometry is None or geometry.is_empty:
                continue
            if not geometry.is_valid:
                invalid[layer] += 1
                continue
            if not study.intersects(geometry):
                continue
            key = name_key(row["name"])
            if key:
                index[(category, key)].append(geometry)
                counts[category] += 1
    return index, dict(counts), dict(invalid)


def effective_names(text, index, *, structured=False, diagnostics=None):
    # Solo conserva coincidencias exactas con nombres ya publicados en
    # OSM. Se descartan números de portal, texto residual y cercanía.
    hits = set()
    value = normalized(text or "")
    if re.search(rf"\b(?:interseccion|cruce|esquina)\s+(?:de|entre|con)\b|\b{ROAD}\s+[^,.;]{{1,60}}\s+(?:y|con)\s+{ROAD}\s+", value):
        # Sin topología comprobada de cruces a nivel, dos vías nombradas
        # no se pueden sustituir por la primera vía reconocida.
        hits.add(("interseccion", "requiere_revision_topologica"))
    for category, cue in SIGNALS.items():
        osm_kind = "barrio" if category == "urbanizacion" else category
        for match in re.finditer(rf"\b{cue}(?!\w)\s*:?\s+", value):
            if geographical_context(value[:match.start()], structured) != "efectiva":
                continue
            tokens = re.match(r"[\w -]+", value[match.end():])
            if tokens is None:
                continue
            if diagnostics is not None:
                diagnostics.add("nombre_extraido")
            words = tokens[0].split()[:10]
            for size in range(len(words), 0, -1):
                key = (osm_kind, name_key(" ".join(words[:size])))
                if key in index:
                    hits.add(key)
                    break
    return hits


def resolve_feature(geometries, limits, allowed, *, grouped_roads=False):
    # Un nombre con geometrías disjuntas queda pendiente aunque estén
    # en la misma parroquia. Una vía solo cuenta si todo el tramo coincide.
    merged = union_all(geometries)
    if merged.geom_type == "MultiLineString":
        merged = line_merge(merged)
    if (merged.geom_type.startswith("Multi") or merged.geom_type == "GeometryCollection") and not grouped_roads:
        return None, "homonimo_o_geometria_discontinua"
    touching = limits[limits.geometry.intersects(merged)]
    if len(touching) != 1:
        return None, "fuera_o_cruza_limites"
    row = touching.iloc[0]
    if not row.geometry.buffer(-MARGIN).covers(merged):
        return None, "cerca_del_limite"
    if row.DPA_PARROQ in CABECERAS:
        return None, "cabecera_cantonal_sin_desglose"
    if normalized(row.DPA_DESPAR) not in allowed:
        return None, "fuera_del_catalogo"
    return allowed[normalized(row.DPA_DESPAR)], "coincidencia"


def choose_cases(frame, audit):
    target = {(r["source"], r["listing_id"]) for r in audit["anuncios"]
              if r["sin_parroquia"] and any(role == "efectiva" for _, role in r["senales"])}
    # Controles reproducibles por hash, con evidencia efectiva comparable.
    effective = {(r["source"], r["listing_id"]) for r in audit["anuncios"]
                 if any(role == "efectiva" for _, role in r["senales"])}
    controls = set()
    for source, group in frame.dropna(subset=["parish"]).groupby("source"):
        keys = [(source, identifier) for identifier in group.listing_id if (source, identifier) in effective]
        controls.update(sorted(keys, key=lambda key: sha256("|".join(key).encode()).hexdigest())[:CONTROL_SIZE])
    return target, controls


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--modo", choices=("piloto", "optimizado"), default="piloto")
    optimized = parser.parse_args(argv).modo == "optimizado"
    paths = sorted((GEO / "osm").glob("*.osm.pbf"))
    if len(paths) != 1 or pyogrio.list_drivers().get("OSM") is None:
        raise ValueError("Se requiere un PBF local y el controlador OSM de GDAL.")
    pbf = paths[0]
    limits = pyogrio.read_dataframe(LIMITS)
    if limits.crs is None or limits.crs.to_epsg() != 32717 or not limits.geometry.is_valid.all() or (
        limits.geometry.is_empty.any() or not limits.geom_type.isin(["Polygon", "MultiPolygon"]).all()
        or limits.DPA_PARROQ.duplicated().any()
    ):
        raise ValueError("Revisar CRS, polígonos e identificadores de la cartografía.")
    audit = json.loads(AUDIT.read_text(encoding="utf-8"))
    frame, source_hash = read_source(INPUT, id_pattern=r"[0-9a-fA-F-]+")
    if source_hash != audit["sha256_entrada"]:
        raise ValueError("La auditoría debe corresponder al dataset actual.")
    target, controls = choose_cases(frame, audit)
    prior_targets = target.copy()
    if optimized:
        target = set(frame.loc[frame.parish.isna(), ["source", "listing_id"]].itertuples(index=False, name=None))
        represented = {normalized(row.DPA_DESPAR) for row in limits.itertuples() if row.DPA_PARROQ not in CABECERAS}
        controls = set()
        for (_, parish), group in frame.dropna(subset=["parish"]).groupby(["source", "parish"]):
            if normalized(parish) in represented:
                keys = list(group[["source", "listing_id"]].itertuples(index=False, name=None))
                controls.update(sorted(keys, key=lambda key: sha256("|".join(key).encode()).hexdigest())[:5])
    previous = {(r.source, r.listing_id): r.parish for r in frame.itertuples(index=False)
                if (r.source, r.listing_id) in controls}
    index, counts, invalid = extract_osm(pbf, limits)
    catalog = load_catalog()
    allowed = {key: name for key, (name, kind) in catalog[0].items() if kind == "parroquia"}

    def inspect_text(fields):
        flags = set()
        names = set()
        for value, structured in fields:
            signals = scan_signals(value, structured)
            if signals:
                flags.add("referencia_detectada")
            if any(role == "efectiva" for _, role in signals):
                flags.add("referencia_efectiva")
                names.update(effective_names(value, index, structured=structured, diagnostics=flags))
        return flags, names

    def plusvalia(card, posting, *_):
        if optimized:
            address = ((posting.get("postingLocation") or {}).get("address") or {}).get("name")
            return inspect_text([
                (address, True), (posting.get("title"), False),
                (posting.get("descriptionNormalized"), False),
                (node_text(card, 'h2[data-qa="POSTING_CARD_DESCRIPTION"]'), False),
            ])
        return set(), effective_names(posting.get("title"), index) | effective_names(posting.get("descriptionNormalized"), index)

    def icasas(card, listing, *_):
        if optimized:
            from ..scraping.inspeccionar_icasas import meta_content

            return inspect_text([
                (meta_content(card, 'meta[itemprop="streetAddress"]'), True),
                (node_text(card, "h2.title"), False), (node_text(card, "p.description"), False),
            ])
        return set(), effective_names(node_text(card, "h2.title"), index) | effective_names(node_text(card, "p.description"), index)

    results, inventory, _, errors = audit_html({key: {"registradas": set()} for key in target | controls},
                                              catalog, inspectors=(plusvalia, icasas))
    evaluated = {}
    cases = []
    for key in sorted(target | controls):
        flags = results.get(key, {}).get("campos", set())
        matches = []
        for signal in sorted(results.get(key, {}).get("senales", ())):
            if signal[0] == "interseccion":
                matches.append({"tipo": signal[0], "parroquia": None, "estado": signal[1]})
                continue
            if signal not in evaluated:
                evaluated[signal] = resolve_feature(index[signal], limits, allowed,
                                                    grouped_roads=optimized and signal[0] == "calle")
            parish, state = evaluated[signal]
            # El registro conserva categorías y decisiones, sin copiar
            # el nombre de la vía ni la ubicación puntual al anuncio.
            matches.append({"tipo": signal[0], "parroquia": parish, "estado": state})
        candidates = {m["parroquia"] for m in matches if m["parroquia"]}
        proposal = next(iter(candidates)) if len(candidates) == 1 and all(m["parroquia"] for m in matches) else None
        state = "contradiccion" if len(candidates) > 1 else "resuelto" if proposal else "no_resuelto"
        reason = state
        if state == "no_resuelto":
            if key not in results:
                reason = "sin_cruce_html"
            elif matches:
                reason = "rechazo_geometrico_o_topologico"
            elif "nombre_extraido" in flags:
                reason = "nombre_sin_coincidencia"
            elif "referencia_efectiva" in flags:
                reason = "fallo_extraccion"
            elif "referencia_detectada" in flags:
                reason = "solo_cercania_o_ambigua"
            else:
                reason = "sin_referencia"
        cases.append({"source": key[0], "listing_id": key[1], "grupo": "objetivo" if key in target else "control",
                      "estado": state, "motivo": reason, "parroquia_previa": previous.get(key),
                      "propuesta": proposal, "evidencia": matches})
    objective = [r for r in cases if r["grupo"] == "objetivo"]
    resolved_controls = [r for r in cases if r["grupo"] == "control" and r["propuesta"]]
    report = {
        "asignaciones_aplicadas": 0,
        "archivos": {p.relative_to(ROOT).as_posix(): digest(p) for p in (pbf, LIMITS)},
        "sha256_dataset": source_hash, "licencias_declaradas": {"parroquias": "CC BY 4.0", "OSM": "ODbL"},
        "versiones": {p: version(p) for p in ("geopandas", "shapely", "pyproj", "pyogrio")} |
                     {"GDAL": list(pyogrio.__gdal_version__)},
        "cartografia": {"poligonos": len(limits), "crs": str(limits.crs), "por_canton": limits.DPA_DESCAN.value_counts().to_dict(),
                        "ediciones": sorted(set(limits.DPA_ANIO)), "codigos_cabeceras_excluidos": sorted(CABECERAS),
                        "parroquias_master_sin_poligono_utilizable": sorted(set(allowed.values()) - {
                            allowed[normalized(r.DPA_DESPAR)] for r in limits.itertuples()
                            if r.DPA_PARROQ not in CABECERAS and normalized(r.DPA_DESPAR) in allowed})},
        "elementos_osm": counts, "html": len(inventory), "errores": errors,
        "objetivos": dict(Counter(r["estado"] for r in objective)), "controles": len(controls),
        "controles_resueltos": len(resolved_controls),
        "controles_concordantes": sum(r["propuesta"] == r["parroquia_previa"] for r in resolved_controls),
        "controles_discordantes": sum(r["propuesta"] != r["parroquia_previa"] for r in resolved_controls),
        "parroquias_actuales": int(frame.parish.count()),
        "parroquias_potenciales": int(frame.parish.count()) + sum(bool(r["propuesta"]) for r in objective),
        "casos": cases,
    }
    destination = OPTIMIZED if optimized else OUTPUT
    if optimized:
        old = json.loads(OUTPUT.read_text(encoding="utf-8"))
        common = [r for r in objective if (r["source"], r["listing_id"]) in prior_targets]
        report.update(
            descartes_osm_invalidos=invalid,
            motivos_objetivos=dict(Counter(r["motivo"] for r in objective)),
            motivos_controles=dict(Counter(r["motivo"] for r in cases if r["grupo"] == "control")),
            motivos_geometricos=dict(Counter(e["estado"] for r in cases for e in r["evidencia"] if not e["parroquia"])),
            comparacion={"objetivos_previos": old["objetivos"], "controles_previos": old["controles"],
                         "controles_resueltos_previos": old["controles_resueltos"],
                         "controles_concordantes_previos": old["controles_concordantes"],
                         "sin_evidencia_previa": sum(not r["evidencia"] for r in old["casos"] if r["grupo"] == "objetivo"),
                         "misma_cohorte_actual": dict(Counter(r["motivo"] for r in common))},
            revision_151124093=next(r for r in objective if r["listing_id"] == "151124093"),
        )
    destination.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "casos"}, ensure_ascii=False))
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
