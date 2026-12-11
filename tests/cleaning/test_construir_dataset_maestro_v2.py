import unittest

import pandas as pd

from src.cleaning.construir_dataset_maestro_v2 import (
    DIAGNOSTIC_COLUMNS,
    GEOGRAPHIC_COLUMNS,
    ORIGINAL_COLUMNS,
    enrich_dataset,
    experiment_manifest,
)


def geo_record():
    return {
        "canton_final": "Quito", "parroquia_final": "conocoto",
        "sector_final": "Barrio Uno", "sector_id": "b:1",
        "sector_confirmado": False, "sector_referencia": None,
        "urbanizacion_final": None, "confianza_sector": "alta",
        "confianza_parroquia": "alta", "estado_asignacion": "inferido",
        "metodo_asignacion": "nlp_territorial", "nivel_granularidad": "sector_analitico",
        "es_sector_confiable": True, "es_sector_aproximado": False,
        "estado_territorial": "elegible_textual",
        "candidatos_originales": {"nlp": "b:1", "nlp_nombre": "Barrio Uno", "espacial": []},
        "coordenada_diagnostica": {"estado": "sin_coordenada", "candidatos": []},
        "justificacion": {"relacion_espacial": "sin_candidato_espacial"},
        "evidencias_rechazadas": [],
    }


class DatasetMaestroV2Tests(unittest.TestCase):
    def setUp(self):
        self.frame = pd.DataFrame([{
            "price_usd": 100000, "property_type": "casa", "construction_m2": 100,
            "land_m2": 200, "bedrooms": 3, "bathrooms": 2, "parking": 1,
            "location": "Conocoto", "age_years": 5, "source": "Plusvalía",
            "url": "https://plusvalia.com/1", "extraction_date": "2026-01-01",
            "total_m2": 200, "unspecified_area_m2": None, "half_bathrooms": 0,
            "sector": None, "parish": None, "location_raw": "Conocoto",
            "title": "Casa", "description": "Casa", "listing_id": "1",
            "hoa_fee_usd": None, "floors": 2, "private_community": 0,
            "security": 1, "garden": 0, "property_condition": "bueno",
        }])

    def test_one_to_one_join_preserves_original_columns(self):
        result = enrich_dataset(self.frame, {("Plusvalía", "1"): geo_record()})
        self.assertEqual(len(result), 1)
        self.assertEqual(list(result.columns), [*ORIGINAL_COLUMNS, *GEOGRAPHIC_COLUMNS, *DIAGNOSTIC_COLUMNS])
        self.assertEqual(result.loc[0, "listing_id"], "1")
        self.assertFalse(result.loc[0, "espacial_uso_entrenamiento"])

    def test_manifest_excludes_diagnostic_and_identifier_fields(self):
        result = enrich_dataset(self.frame, {("Plusvalía", "1"): geo_record()})
        manifest = experiment_manifest(result)
        self.assertIn("sector_final", manifest["E2_sector_nlp"]["columnas"])
        self.assertNotIn("listing_id", manifest["E4_integracion_elegible"]["columnas"])
        self.assertIn("justificacion_geografica", manifest["excluidas_de_predictores"])


if __name__ == "__main__":
    unittest.main()
