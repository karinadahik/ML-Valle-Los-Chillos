"""Cliente preparatorio de Geoapify, con modo simulación por defecto.

No realiza solicitudes si ``dry_run=True``. La clave se obtiene únicamente de
``GEOAPIFY_API_KEY`` y nunca se incluye en representaciones, logs o caché.
"""

import hashlib
import json
import os
import re
import time
import unicodedata
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pandas as pd
import geopandas as gpd
from shapely.geometry import Point


API_URL = "https://api.geoapify.com/v1/geocode/search"
DEFAULT_MAX_REQUESTS = 200
DEFAULT_INTERVAL = 1.0
DEFAULT_RETRIES = 2
MAX_CONTROL_REQUESTS = 40
STUDY_FILTER = "rect:-78.53119677,-0.59064196,-78.23467679,-0.23008480|countrycode:ec"
SENSITIVE = re.compile(r"\b(?:usd|precio|telefono|celular|whatsapp|email|correo|contacto)\b", re.I)
STREET = re.compile(r"\b(?:calle|avenida|av\.?|avda\.?|pasaje|via|interseccion|esquina)\b", re.I)
RESIDENTIAL = re.compile(r"\b(?:urbanizacion|urb\.?|conjunto|ciudadela|cdla\.?|barrio|sector)\b", re.I)
QUITO_PARISHES = {"conocoto", "alangasi", "amaguana", "guangopolo", "la merced", "pintag"}

# Referencias independientes de los anuncios. Se basan en las capas locales
# municipales, OSM y la unión administrativa de la base cartográfica.
INDEPENDENT_CONTROLS = (
    {"id": "Q01", "query": "Andaluz, Conocoto, Quito, Pichincha, Ecuador", "expected": ["Conocoto"], "kind": "barrio"},
    {"id": "Q02", "query": "Miravalle 2, Conocoto, Quito, Pichincha, Ecuador", "expected": ["Conocoto"], "kind": "barrio"},
    {"id": "Q03", "query": "Catahuango, Amaguaña, Quito, Pichincha, Ecuador", "expected": ["Amaguaña"], "kind": "barrio"},
    {"id": "Q04", "query": "Yanahuayco, Amaguaña, Quito, Pichincha, Ecuador", "expected": ["Amaguaña"], "kind": "barrio"},
    {"id": "Q05", "query": "La Cocha, La Merced, Quito, Pichincha, Ecuador", "expected": ["La Merced", "Alangasí"], "kind": "toponimo_ambiguo"},
    {"id": "Q06", "query": "Tolontag, Píntag, Quito, Pichincha, Ecuador", "expected": ["Píntag"], "kind": "barrio"},
    {"id": "Q07", "query": "Urbanización Chiriboga, Valle de los Chillos, Pichincha, Ecuador", "expected": ["Alangasí", "Conocoto", "San Rafael"], "kind": "urbanizacion_ambigua"},
    {"id": "Q08", "query": "Avenida Ilaló, Valle de los Chillos, Pichincha, Ecuador", "expected": ["Alangasí", "Conocoto", "La Merced", "San Rafael"], "kind": "calle_ambigua"},
    {"id": "Q09", "query": "Avenida Ilaló y Avenida Mariana de Jesús, Conocoto, Quito, Ecuador", "expected": ["Conocoto"], "kind": "interseccion"},
    {"id": "Q10", "query": "San Luis y Simón Bolívar, Conocoto, Quito, Ecuador", "expected": ["Conocoto"], "kind": "interseccion"},
    {"id": "R01", "query": "Urbanización El Colibrí, Sangolquí, Rumiñahui, Pichincha, Ecuador", "expected": ["Sangolqui"], "kind": "urbanizacion"},
    {"id": "R02", "query": "Urbanización San Francisco, Valle de los Chillos, Pichincha, Ecuador", "expected": ["Alangasí", "Sangolqui"], "kind": "urbanizacion_ambigua"},
    {"id": "R03", "query": "Urbanización La Colina, Valle de los Chillos, Pichincha, Ecuador", "expected": ["Alangasí", "Sangolqui"], "kind": "urbanizacion_ambigua"},
    {"id": "R04", "query": "Urbanización Capelo, Valle de los Chillos, Pichincha, Ecuador", "expected": ["San Pedro de Taboada", "San Rafael"], "kind": "urbanizacion_ambigua"},
    {"id": "R05", "query": "Urbanización San Luis, Valle de los Chillos, Pichincha, Ecuador", "expected": ["San Rafael", "Sangolqui"], "kind": "urbanizacion_ambigua"},
    {"id": "R06", "query": "Urbanización Balcón del Río, Valle de los Chillos, Pichincha, Ecuador", "expected": ["Fajardo", "Sangolqui"], "kind": "urbanizacion_ambigua"},
    {"id": "R07", "query": "Urbanización Santa Clara, Sangolquí, Rumiñahui, Pichincha, Ecuador", "expected": ["Sangolqui"], "kind": "urbanizacion"},
    {"id": "R08", "query": "Barrio Selva Alegre, Sangolquí, Rumiñahui, Pichincha, Ecuador", "expected": ["Sangolqui"], "kind": "barrio"},
    {"id": "R09", "query": "Urbanización Comuna Cashapamba, Valle de los Chillos, Pichincha, Ecuador", "expected": ["Alangasí", "Sangolqui"], "kind": "urbanizacion_ambigua"},
    {"id": "R10", "query": "Autopista General Rumiñahui, Valle de los Chillos, Pichincha, Ecuador", "expected": ["Conocoto", "San Rafael"], "kind": "calle_ambigua"},
)

SECOND_PILOT_CONTROLS = tuple(
    control for control in INDEPENDENT_CONTROLS
    if control["id"] in {"R07", "Q06", "Q03", "R02", "R05", "R06", "R09", "Q04", "R08", "Q01"}
)
LOCAL_GPKG = Path(__file__).resolve().parents[2] / "data/geospatial/processed/valle_los_chillos_base_reproducible.gpkg"
SPECIFIC_TYPES = {"building", "amenity", "street", "suburb"}
KIND_TYPES = {
    "barrio": {"suburb", "district", "locality", "amenity"},
    "toponimo_ambiguo": {"suburb", "district", "locality", "amenity"},
    "urbanizacion": {"suburb", "district", "locality", "amenity", "building"},
    "urbanizacion_ambigua": {"suburb", "district", "locality", "amenity", "building"},
    "calle_ambigua": {"street", "amenity"},
    "interseccion": {"street", "amenity"},
}


def normalize_query(value):
    """Normaliza espacios y rechaza texto con campos comerciales o sensibles."""
    value = " ".join(str(value or "").split()).strip()
    if value.casefold() in {"nan", "none", "null"}:
        return ""
    if not value or SENSITIVE.search(value):
        return ""
    return value


def build_query(*, address="", location="", sector="", parish="", canton="",
                state="Pichincha", country="Ecuador"):
    """Construye una consulta mínima, sin descripción ni identificadores del anuncio."""
    parts = [normalize_query(value) for value in (address, location, sector, parish, canton, state, country)]
    parts = list(dict.fromkeys(part for part in parts if part))
    text = ", ".join(parts)
    return text if (STREET.search(text) or RESIDENTIAL.search(text)) else ""


def query_variants(control):
    """Genera variantes congelables sin usar coordenadas de los portales."""
    query = control["query"]
    name, _, context = query.partition(",")
    stripped = re.sub(r"^(?:urbanizacion|urbanización|barrio|sector)\s+", "", name, flags=re.I)
    result_type = "street" if "calle" in control["kind"] or "interseccion" in control["kind"] else "suburb"
    variants = [
        {"text": query, "filter": STUDY_FILTER, "type": result_type, "metodo": "base"},
        {"text": f"{stripped}{context}", "filter": STUDY_FILTER, "type": result_type, "metodo": "prefijo_retirado"},
    ]
    for parish in control["expected"]:
        variants.append({"text": f"{stripped}, {parish}, Pichincha, Ecuador",
                         "filter": STUDY_FILTER, "type": result_type, "metodo": "parroquia_especifica"})
    if control["kind"] == "interseccion":
        variants.append({"text": query, "filter": STUDY_FILTER, "type": "street",
                         "metodo": "red_vial_local_previa"})
    unique = []
    seen = set()
    for variant in variants:
        key = (variant["text"].casefold(), variant["filter"], variant["type"])
        if key not in seen:
            seen.add(key)
            unique.append(variant)
    return unique


def query_key(query):
    return hashlib.sha256(query.casefold().encode("utf-8")).hexdigest()


def prepare_queries(frame, *, public_fields=None):
    """Devuelve consultas deduplicadas y sus claves de anuncios.

    ``public_fields`` debe contener campos extraídos de una fuente pública
    estructurada. Nunca se incorporan precio, teléfono, descripción completa o
    identificadores del anuncio a la consulta.
    """
    public_fields = public_fields or {}
    rows = []
    for row in frame.to_dict("records"):
        key = (str(row.get("source", "")), str(row.get("listing_id", "")))
        extra = public_fields.get(key, {})
        query = build_query(
            address=extra.get("address", ""), location=row.get("location", ""),
            sector=row.get("sector", ""), parish=row.get("parish", ""),
            canton=extra.get("canton") or (
                "Quito" if str(row.get("parish", "")).casefold().strip() in QUITO_PARISHES else "Rumiñahui"
            ),
        )
        if query:
            rows.append({"source": key[0], "listing_id": key[1], "query": query,
                         "query_key": query_key(query), "metodo": extra.get("metodo", "dataset_publico"),
                         "_anuncio": key})
    result = pd.DataFrame(rows)
    if result.empty:
        return result
    grouped = result.groupby("query_key", sort=True, as_index=False)
    result = grouped.agg(
        source=("source", "first"), listing_id=("listing_id", "first"), query=("query", "first"),
        metodo=("metodo", "first"), anuncios=("_anuncio", list),
    )
    result["n_anuncios"] = result["anuncios"].map(len)
    return result


def _safe_result(result):
    """Conserva solo metadatos geográficos necesarios para auditoría."""
    rank = result.get("rank") or {}
    datasource = result.get("datasource") or {}
    return {
        "place_id": result.get("place_id"), "lat": result.get("lat"), "lon": result.get("lon"),
        "formatted": result.get("formatted"), "name": result.get("name"),
        "country": result.get("country"), "state": result.get("state"),
        "county": result.get("county"), "city": result.get("city"),
        "suburb": result.get("suburb"), "street": result.get("street"),
        "address_line1": result.get("address_line1"),
        "address_line2": result.get("address_line2"), "result_type": result.get("result_type"),
        "rank": {key: rank.get(key) for key in (
            "confidence", "confidence_city_level", "confidence_street_level",
            "confidence_building_level", "match_type")},
        "datasource": {key: datasource.get(key) for key in ("sourcename", "attribution", "license", "url")},
    }


class GeoapifyClient:
    def __init__(self, *, api_key=None, dry_run=True, max_requests=DEFAULT_MAX_REQUESTS,
                 interval=DEFAULT_INTERVAL, retries=DEFAULT_RETRIES, cache_path=None,
                 cache_authorized=False, transport=None, clock=time.monotonic, sleeper=time.sleep):
        self.api_key = api_key or os.environ.get("GEOAPIFY_API_KEY")
        self.dry_run = dry_run
        self.max_requests = int(max_requests)
        self.interval = float(interval)
        self.retries = int(retries)
        self.cache_path = Path(cache_path) if cache_path and cache_authorized else None
        self.transport = transport or self._request
        self.clock = clock
        self.sleeper = sleeper
        self.used = 0
        self.last_request = None
        self.cache = self._load_cache()

    def _load_cache(self):
        if not self.cache_path or not self.cache_path.is_file():
            return {}
        return json.loads(self.cache_path.read_text(encoding="utf-8"))

    def _save_cache(self):
        if self.cache_path:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            self.cache_path.write_text(json.dumps(self.cache, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def _request(self, params):
        request = Request(API_URL + "?" + urlencode(params), headers={"Accept": "application/json"})
        with urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))

    def geocode(self, query, *, filter_value=STUDY_FILTER, limit=5, result_type=None, bias=None):
        query = normalize_query(query)
        if not query:
            return {"status": "empty_query", "results": []}
        key = query_key("|".join((query, filter_value, result_type or "", bias or "")))
        if key in self.cache:
            return {"status": "cache", "results": self.cache[key]}
        if self.dry_run:
            return {"status": "simulated", "query_key": key, "results": []}
        if not self.api_key:
            raise RuntimeError("GEOAPIFY_API_KEY no está definida")
        if self.used >= self.max_requests:
            raise RuntimeError("Presupuesto de solicitudes agotado")
        params = {"text": query, "filter": filter_value, "limit": limit, "format": "json", "apiKey": self.api_key}
        if result_type:
            params["type"] = result_type
        if bias:
            params["bias"] = bias
        last_error = None
        for attempt in range(self.retries + 1):
            if self.last_request is not None:
                self.sleeper(max(0, self.interval - (self.clock() - self.last_request)))
            self.last_request = self.clock()
            self.used += 1
            try:
                payload = self.transport(params)
                results = [_safe_result(item) for item in payload.get("results", [])]
                self.cache[key] = results
                self._save_cache()
                return {"status": "ok", "query_key": key, "results": results}
            except HTTPError as error:
                last_error = error
                if error.code != 429 or attempt >= self.retries:
                    return {"status": f"http_{error.code}", "query_key": key, "results": []}
                self.sleeper(min(60, 2 ** attempt))
            except (URLError, TimeoutError, ValueError) as error:
                last_error = error
                if attempt >= self.retries:
                    return {"status": "error", "query_key": key, "error": type(error).__name__, "results": []}
                self.sleeper(2 ** attempt)
        return {"status": "error", "query_key": key, "error": type(last_error).__name__, "results": []}


def accept_result(result, *, allowed_types=("building", "amenity", "street", "suburb")):
    """Aplica un filtro descriptivo; nunca selecciona automáticamente el primer resultado."""
    if result.get("result_type") not in allowed_types:
        return False
    rank = result.get("rank") or {}
    return bool(result.get("place_id") and rank.get("match_type") in {"full_match", "match_by_building", "match_by_street"})


def run_independent_controls(client, controls=INDEPENDENT_CONTROLS):
    """Ejecuta únicamente controles independientes con el presupuesto configurado."""
    if len(controls) != 20:
        raise ValueError("El piloto requiere exactamente 20 controles independientes")
    if client.max_requests > MAX_CONTROL_REQUESTS:
        raise ValueError("El presupuesto de controles no puede superar 40 intentos")
    rows = []
    for control in controls:
        row = dict(control)
        row["control_id"] = control["id"]
        row["response"] = client.geocode(control["query"])
        rows.append(row)
    return rows


class PilotEvaluationError(RuntimeError):
    """Error con resultados completados preservados y sin reintento del control."""

    def __init__(self, message, completed):
        super().__init__(message)
        self.completed = completed


def run_and_evaluate_controls(client, controls=INDEPENDENT_CONTROLS, *, max_attempts=MAX_CONTROL_REQUESTS):
    """Ejecuta y evalúa secuencialmente, conservando el prefijo completado."""
    if not controls:
        raise ValueError("El piloto requiere controles")
    if client.max_requests > max_attempts:
        raise ValueError(f"El presupuesto de controles no puede superar {max_attempts} intentos")
    completed = []
    for control in controls:
        row = dict(control)
        row["control_id"] = control["id"]
        try:
            response = client.geocode(control["query"])
            row["response"] = response
            row["evaluation"] = evaluate_control(row, response)
            completed.append(row)
        except Exception as error:
            row["error"] = type(error).__name__
            completed.append(row)
            raise PilotEvaluationError(
                f"Falló el control {control['id']} después de {len(completed) - 1} controles completos",
                completed,
            ) from error
    return completed


def _text_key(value):
    value = unicodedata.normalize("NFKD", str(value or ""))
    return "".join(char for char in value if not unicodedata.combining(char)).casefold()


def _load_local_reference():
    return {
        "area": gpd.read_file(LOCAL_GPKG, layer="area_estudio"),
        "parroquias": gpd.read_file(LOCAL_GPKG, layer="parroquias"),
        "barrios": gpd.read_file(LOCAL_GPKG, layer="barrios_sectores"),
        "urbanizaciones": gpd.read_file(LOCAL_GPKG, layer="urbanizaciones"),
        "red_vial": gpd.read_file(LOCAL_GPKG, layer="red_vial"),
    }


def _candidate_local_checks(control, candidate, local):
    """Evalúa un candidato junto, sin mezclar campos de resultados distintos."""
    result_type = candidate.get("result_type")
    rank = candidate.get("rank") or {}
    requested = _text_key(control["query"].split(",", 1)[0])
    rendered = _text_key(" ".join(str(candidate.get(field) or "") for field in (
        "name", "formatted", "street", "suburb", "city", "county", "state"
    )))
    name_match = bool(requested and requested in rendered)
    type_match = result_type in KIND_TYPES.get(control["kind"], SPECIFIC_TYPES)
    confidence_value = rank.get("confidence")
    confidence_observed = isinstance(confidence_value, (int, float)) and confidence_value > 0
    match_type = rank.get("match_type")
    coordinates = None
    try:
        coordinates = Point(float(candidate["lon"]), float(candidate["lat"]))
    except (KeyError, TypeError, ValueError):
        pass
    in_area = False
    spatial_parishes = []
    local_entity_match = False
    if coordinates is not None:
        point = gpd.GeoDataFrame(geometry=[coordinates], crs=4326).to_crs(32717).geometry.iloc[0]
        in_area = bool(local["area"].geometry.iloc[0].contains(point))
        spatial_parishes = sorted({row.nombre for _, row in local["parroquias"].iterrows()
                                   if row.geometry.contains(point)})
        requested_name = control["query"].split(",", 1)[0]
        layers = (local["barrios"], local["urbanizaciones"], local["red_vial"])
        columns = ("nombre_barrio_sector", "nombre_urbanizacion", "name")
        for frame, column in zip(layers, columns):
            for _, row in frame.iterrows():
                if _text_key(requested_name.replace("Urbanización ", "").replace("Barrio ", "")) in _text_key(row.get(column, "")):
                    geometry = row.geometry.buffer(30) if row.geometry.geom_type == "LineString" else row.geometry
                    local_entity_match = bool(geometry.contains(point) or geometry.intersects(point))
                    if local_entity_match:
                        break
            if local_entity_match:
                break
    expected_parishes = {_text_key(value) for value in control["expected"]}
    parish_match = bool(expected_parishes & {_text_key(value) for value in spatial_parishes})
    accepted = all((name_match, type_match, parish_match, in_area, local_entity_match, confidence_observed))
    return {
        "name_match": name_match, "type_match": type_match, "parish_match": parish_match,
        "spatial_parishes": spatial_parishes, "in_area": in_area,
        "local_entity_match": local_entity_match, "confidence_observed": confidence_observed,
        "match_type": match_type, "confidence": confidence_value,
        "accepted_as_control_match": accepted,
    }


def evaluate_control(control, response):
    """Evalúa cada candidato conjuntamente, sin elegir el primer resultado."""
    results = response.get("results", [])
    types = [item.get("result_type") for item in results]
    requested = normalize_query(control["query"].split(",", 1)[0]).casefold()
    rendered = [" ".join(str(item.get(field) or "") for field in
                          ("name", "formatted", "street", "suburb", "city", "county", "state")).casefold()
                for item in results]
    local = _load_local_reference() if results and any("lat" in item and "lon" in item for item in results) else None
    candidate_checks = [
        _candidate_local_checks(control, item, local) if local else {
            "name_match": bool(requested and requested in text),
            "type_match": item.get("result_type") in KIND_TYPES.get(control["kind"], SPECIFIC_TYPES),
            "parish_match": False, "spatial_parishes": [], "in_area": False,
            "local_entity_match": False, "confidence_observed": bool((item.get("rank") or {}).get("confidence", 0) > 0),
            "match_type": (item.get("rank") or {}).get("match_type"),
            "confidence": (item.get("rank") or {}).get("confidence"),
            "accepted_as_control_match": False,
        }
        for item, text in zip(results, rendered)
    ]
    parish_match = any(item["parish_match"] for item in candidate_checks)
    place_match = any(item["name_match"] for item in candidate_checks)
    accepted = [item for item in candidate_checks if item["accepted_as_control_match"]]
    if not results:
        state = "sin_resultados"
    elif len(results) > 1:
        state = "multiples_candidatos"
    elif accepted:
        state = "coincidencia_conjunta"
    else:
        state = "candidato_incompatible"
    return {
        "control_id": control["id"], "consulta_exitosa": response.get("status") in {"ok", "cache"},
        "n_resultados": len(results), "ambiguo": len(results) != 1,
        "tipos": types, "resultado_especifico": any(
            item.get("result_type") in {"building", "amenity", "street", "suburb"} for item in results
        ),
        "coincidencia_parroquial_textual": parish_match if results else None,
        "coincidencia_lugar_solicitado": place_match if results else None,
        "estado_evaluacion": state,
        "candidatos_evaluados": candidate_checks,
        "coincidencia_conjunta": len(accepted) == 1,
        "sector_requiere_revision": True,
        "falso_positivo_potencial": bool(results) and not place_match,
        "referencia_esperada": control["expected"],
    }


if __name__ == "__main__":
    import argparse
    import sys

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--simular", action="store_true", help="No realiza solicitudes externas")
    parser.add_argument("--ejecutar-real", action="store_true", help="Ejecuta solo los 20 controles")
    parser.add_argument("--segundo-piloto", action="store_true", help="Usa los 10 controles representativos preparados")
    parser.add_argument("--confirmar-solicitudes", action="store_true")
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--cache-autorizada", action="store_true")
    parser.add_argument("--max-requests", type=int, default=DEFAULT_MAX_REQUESTS)
    parser.add_argument("--interval", type=float, default=DEFAULT_INTERVAL)
    args = parser.parse_args()
    if args.ejecutar_real:
        if not args.confirmar_solicitudes:
            raise SystemExit("Requiere --confirmar-solicitudes")
        controls = SECOND_PILOT_CONTROLS if args.segundo_piloto else INDEPENDENT_CONTROLS
        max_attempts = 30 if args.segundo_piloto else MAX_CONTROL_REQUESTS
        if args.max_requests > max_attempts:
            raise SystemExit(f"El piloto seleccionado admite como máximo {max_attempts} intentos")
        client = GeoapifyClient(dry_run=False, max_requests=args.max_requests, interval=max(1.0, args.interval),
                                cache_path=args.cache, cache_authorized=args.cache_autorizada)
        try:
            completed = run_and_evaluate_controls(client, controls, max_attempts=max_attempts)
        except PilotEvaluationError as error:
            print(json.dumps({"modo": "real", "error": str(error), "controles": error.completed,
                              "intentos": client.used}, ensure_ascii=False), file=sys.stderr)
            raise SystemExit(1) from error
        print(json.dumps({"modo": "real", "controles": completed, "intentos": client.used}, ensure_ascii=False))
    elif args.simular:
        client = GeoapifyClient(dry_run=True, max_requests=args.max_requests, interval=args.interval)
        print({"modo": "simulacion", "presupuesto": client.max_requests, "intervalo": client.interval,
               "solicitudes_realizadas": client.used,
               "controles": len(SECOND_PILOT_CONTROLS if args.segundo_piloto else INDEPENDENT_CONTROLS)})
    else:
        raise SystemExit("Use --simular o --ejecutar-real --confirmar-solicitudes")
