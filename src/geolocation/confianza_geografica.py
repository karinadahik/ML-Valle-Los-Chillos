"""Clasificación contextual de confianza, sin escribir asignaciones al dataset."""

from __future__ import annotations


def _level(state, present, *, allow_weak=False):
    if state.get("estado") == "contradiccion":
        return "nula"
    if present:
        return "alta"
    if state.get("estado") == "candidato_unico":
        return "media"
    if allow_weak and state.get("estado") == "solo_indicios" and len(state.get("candidatos", [])) == 1:
        return "baja"
    return "nula"


def classify_geography(row, diagnosis, *, strategy="strict"):
    """Devuelve confianza separada para parroquia y sector.

    ``strict`` acepta solo campos registrados; ``moderate`` acepta candidatos
    únicos; ``flexible`` añade un candidato único débil. La salida conserva
    si el valor está confirmado, inferido o aproximado.
    """
    if strategy not in {"strict", "moderate", "flexible"}:
        raise ValueError("estrategia desconocida")
    allow_weak = strategy == "flexible"
    moderate = strategy in {"moderate", "flexible"}
    sector_state = diagnosis["por_campo"]["sector"]
    parish_state = diagnosis["por_campo"]["parish"]
    sector = _level(sector_state, bool(row.get("sector")), allow_weak=allow_weak and moderate)
    parish = _level(parish_state, bool(row.get("parish")), allow_weak=allow_weak and moderate)
    if not moderate:
        sector = "alta" if row.get("sector") else "nula"
        parish = "alta" if row.get("parish") else "nula"
    return {
        "sector": sector,
        "parroquia": parish,
        "sector_candidato": sector_state.get("candidato_unico") if sector != "nula" else None,
        "parroquia_candidato": parish_state.get("candidato_unico") if parish != "nula" else None,
        "sector_estado": "confirmado" if row.get("sector") else "inferido" if sector == "media" else "aproximado" if sector == "baja" else "no_resuelto",
        "parroquia_estado": "confirmado" if row.get("parish") else "inferido" if parish == "media" else "aproximado" if parish == "baja" else "no_resuelto",
    }
