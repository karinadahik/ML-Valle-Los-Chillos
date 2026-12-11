"""Fase 2C: resolver nombres y contexto por ID, en memoria y sin usar precios."""
import csv
import json
import re
from collections import Counter, defaultdict
from difflib import get_close_matches

import geopandas as gpd
from bs4 import BeautifulSoup

from .catalogo_ampliado import DEFAULT_OUTPUT, GPKG, ROOT, normalize_name as norm
from ..scraping.inspeccionar_plusvalia import read_state
from ..scraping.inspeccionar_icasas import CARD, analytics


REFERENCE_WORDS = re.compile(
    r"\b(?:empresa|poder judicial|e\.s\.p\.e|hospital|hospitalaria|parque|mall|shopping|"
    r"centro comercial|iglesia|colegio|escuela)\b", re.I
)
INVALID_NAME = re.compile(r"^(?:sin\s+nombre|s\.?\s*n\.?)(?:[-_ ]?\d+)?$|^\d+$", re.I)


def classify_entity_name(value):
    """Classifica el texto antes de convertirlo en candidato sectorial."""
    text = " ".join(str(value or "").split()).strip()
    if not text or INVALID_NAME.fullmatch(text):
        return "invalida"
    if REFERENCE_WORDS.search(text):
        return "referencia"
    return "entidad"


def relation(geom, polygon):
    if geom.geom_type == "Point":
        return float(polygon.contains(geom))
    overlap = geom.intersection(polygon)
    if geom.area:
        return overlap.area / geom.area
    return overlap.difference(polygon.boundary).length / geom.length if geom.length else 0


def role(prefix, structured=False):
    if re.search(r"\b(no|excepto)\b.{0,30}$|\b(vista|mall|shopping|centro comercial)\b.{0,22}$", prefix):
        return "descartada"
    if re.search(r"\b(cerca|junto|alrededores|minutos|proximo|frente)\b.{0,24}$", prefix):
        return "aproximada"
    if structured or re.search(r"\b(en|sector|barrio|urbanizacion|conjunto|avenida|calle|av|urb)\s*(?:el|la)?$", prefix):
        return "explicita"
    return "mencion"


class Index:
    def __init__(self):
        self.names = defaultdict(set)
        self.labels = {}
        self.parishes = {}
        self.original = set()
        self.parish_names = {}
        barrios = gpd.read_file(GPKG, layer="barrios_sectores")
        parroquias = gpd.read_file(GPKG, layer="parroquias")
        self.admin = set(parroquias.nombre.map(norm))
        for row in parroquias.itertuples():
            self.parish_names[norm(row.nombre)] = norm(row.nombre)
        ids = {}
        layers = {k: gpd.read_file(GPKG, layer=k) for k in ("urbanizaciones","red_vial","localidades")}
        for i, row in barrios.iterrows():
            uid = "b:" + str(row.identificador_original)
            ids[i] = uid
            self.labels[uid] = row.nombre_barrio_sector
            self.parishes[uid] = {norm(p.nombre) for p in parroquias.itertuples() if relation(row.geometry,p.geometry) >= .05}
        self.links = defaultdict(set)
        for e in json.loads(DEFAULT_OUTPUT.read_text())["entidades"]:
            kind, key = e["tipo"], e["nombre_normalizado"]
            if classify_entity_name(e["nombre_original"]) != "entidad":
                continue
            if kind == "sector":
                uid = "s:" + key
                self.original.add(key)
                self.labels[uid] = e["nombre_original"]
                self.parishes[uid] = set()
                self.names[key].add(uid)
                continue
            if kind in ("parroquia","sector_censal"):
                continue
            ref = e["geometria"]
            i = ref["fila"]
            if kind == "barrio":
                self.names[key].add(ids[i])
                self.names[re.sub(r"^(?:barrio|sector) ", "", key)].add(ids[i])
                continue
            row = layers[ref["capa"]].iloc[i]
            if kind == "localidad" and row.get("place") not in ("neighbourhood","quarter","suburb","hamlet"):
                continue
            for j in barrios.sindex.query(row.geometry,predicate="intersects"):
                share = relation(row.geometry,barrios.geometry.iloc[j])
                if share >= (.05 if kind=="calle_avenida" else .8):
                    for alias in e["aliases"]:
                        self.links[kind,alias].add(ids[j])
        self.keys = set(self.names) | {key for _,key in self.links}
        self.typos = {}

    def eligible_candidate(self, uid):
        """Evita convertir referencias o identificadores sin nombre en sectores."""
        labels = getattr(self, "labels", {})
        if not labels:
            return True
        return classify_entity_name(labels.get(uid, "")) == "entidad"

    def resolve_parish(self, fields, declared=None):
        """Resuelve parroquia separadamente del candidato sectorial."""
        candidates = set()
        evidence = []
        if declared and norm(declared) in self.parish_names:
            candidates.add(self.parish_names[norm(declared)])
            evidence.append(("parish", norm(declared), "declarada"))
        for field, raw in fields:
            text = norm(raw)
            for name in self.parish_names:
                if re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", text):
                    prefix = text[:text.find(name)]
                    mode = role(prefix, field in ("location", "location_raw", "parish"))
                    if mode not in ("descartada", "mencion"):
                        candidates.add(name)
                        evidence.append((field, name, mode))
        if len(candidates) != 1:
            return (None, "sin_evidencia" if not candidates else "ambiguo", "nula"), evidence
        explicit = any(mode in ("declarada", "explicita") for _, _, mode in evidence)
        return (next(iter(candidates)), "declarado" if declared else "inferido", "alta" if explicit else "media"), evidence

    def resolve_geography(self, fields, declared_parish=None):
        sector, sector_evidence = self.resolve(fields, norm(declared_parish or ""))
        parish, parish_evidence = self.resolve_parish(fields, declared_parish)
        return {
            "sector": {"identificador": sector[0], "estado": sector[1], "confianza": sector[2]},
            "parroquia": {"nombre_normalizado": parish[0], "estado": parish[1], "confianza": parish[2]},
            "evidencia_sector": sector_evidence,
            "evidencia_parroquia": parish_evidence,
        }

    def resolve(self, fields, parish):
        observations = []
        evidence = []
        for field, raw in fields:
            for clause in re.split(r"[;!?\n]|\.(?:\s|$)",raw):
                words = norm(clause).split()
                j = 0
                while j < len(words):
                    prefix = " ".join(words[max(0,j-8):j])
                    mode = role(prefix, field in ("sector","location","location_raw"))
                    for size in range(min(10,len(words)-j),0,-1):
                        key = " ".join(words[j:j+size])
                        fuzzy = False
                        if key not in self.keys and size==1 and len(key)>=7 and prefix.endswith(("sector","barrio")):
                            if key not in self.typos:
                                self.typos[key] = get_close_matches(key,self.names,n=2,cutoff=.89)
                            choices = self.typos[key]
                            if len(choices)==1:
                                key, fuzzy = choices[0], True
                        if key in self.admin or key in {"central","principal","conjunto","privado","residencial","casa","terreno","quito","los chillos"} or key not in self.keys:
                            continue
                        candidates = set(self.names.get(key,()))
                        for kind, cue in (("calle_avenida",r"\b(av|avenida|calle)$"),("urbanizacion",r"\b(urb|urbanizacion|conjunto)$"),("localidad",r"\b(barrio|sector)$")):
                            if re.search(cue,prefix) or key.startswith(("urbanizacion ","conjunto ","avenida ")):
                                candidates.update(self.links.get((kind,key),()))
                        candidates = {uid for uid in candidates if self.eligible_candidate(uid)}
                        if not candidates:
                            continue
                        if mode not in ("mencion","descartada"):
                            compatible = {u for u in candidates if not parish or not self.parishes[u] or parish in self.parishes[u]}
                            observations.append(compatible)
                            evidence.append((field,key,mode,fuzzy,len(candidates)))
                        j += size-1
                        break
                    j += 1
        return decide(observations,evidence), evidence


def decide(groups,evidence):
    if not groups:
        return None,"sin_evidencia","nula"
    common = set.intersection(*groups)
    if len(common)!=1:
        return None,"ambiguo" if common else "incompatible","nula"
    uid = next(iter(common))
    direct = any(e[2]=="explicita" and not e[3] and e[4]==1 for e in evidence)
    if direct:
        return uid,"declarado" if any(e[0]=="sector" for e in evidence) else "inferido","alta"
    if all(e[2]=="explicita" and not e[3] for e in evidence):
        return uid,"inferido","media"
    corroborated = len({e[1] for e in evidence})>1
    return uid,"aproximado","alta" if corroborated else "baja" if all(e[3] for e in evidence) else "media"


def public_texts():
    values = defaultdict(list)
    for path in sorted((ROOT/"data/raw_html").rglob("*.html")):
        soup = BeautifulSoup(path.read_bytes(),"html.parser")
        if "icasas" in path.parts:
            state = analytics([s.string for s in soup.select("script") if s.string])
            for card in soup.select(CARD):
                values["iCasas",state[card["id"]]["item_id"]].extend(n.get_text(" ",strip=True) for n in card.select("h2.title,p.description"))
        else:
            for item in read_state(soup):
                values["Plusvalía",str(item["postingId"])].extend(item.get(k) or "" for k in ("title","descriptionNormalized"))
    return values


def main():
    index, html = Index(), public_texts()
    states, sectors = Counter(), Counter()
    parish_states = Counter()
    with (ROOT/"data/interim/dataset_consolidado.csv").open() as stream:
        for r in csv.DictReader(stream):
            fields = [(k,r[k]) for k in ("sector","location","location_raw","title","description")]
            fields.extend(("html",v) for v in html[r["source"],r["listing_id"]])
            geography = index.resolve_geography(fields, r["parish"])
            uid = geography["sector"]["identificador"]
            state = geography["sector"]["estado"]
            confidence = geography["sector"]["confianza"]
            states[state,confidence] += 1
            parish_states[geography["parroquia"]["estado"], geography["parroquia"]["confianza"]] += 1
            if uid:
                sectors[index.labels[uid]] += 1
    print(states)
    print(parish_states)
    print(sectors)


if __name__ == "__main__":
    main()
