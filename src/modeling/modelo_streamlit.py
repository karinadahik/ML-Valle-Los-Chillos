"""Transformación de entradas compartida por el pipeline exportado y Streamlit."""

from __future__ import annotations

import pandas as pd


NUMERIC_COLUMNS = [
    "construction_m2", "land_m2", "total_m2", "bedrooms", "bathrooms",
    "half_bathrooms", "parking", "age_years", "hoa_fee_usd", "floors",
]


def coerce_v2(frame):
    """Aplica la misma coerción de tipos usada durante el entrenamiento V2."""
    result = frame.copy()
    for column in NUMERIC_COLUMNS:
        if column in result:
            result[column] = pd.to_numeric(result[column], errors="coerce")
    for column in result.columns:
        if column not in NUMERIC_COLUMNS:
            result[column] = result[column].astype("string").fillna("Desconocido")
    return result
