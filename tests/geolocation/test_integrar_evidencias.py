import unittest
import json
import tempfile
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import geopandas as gpd

from src.geolocation.integrar_evidencias import _spatial_relation, scenario_records


def record(key, confidence="alta", state="inferido", spatial=None):
    return {
        "source": "Plusvalía", "listing_id": key, "sector_id": "b:" + key,
        "sector_final": "Barrio " + key, "confianza_sector": confidence,
        "estado_asignacion": state,
        "candidatos_originales": {"nlp": "b:" + key, "espacial": spatial or []},
    }


class IntegrationEvidenceTests(unittest.TestCase):
    def test_full_flow_preserves_one_row_per_listing(self):
        from src.geolocation.integrar_evidencias import integrate_records

        class FakeIndex:
            labels = {"b:1": "Barrio Uno"}

            def resolve_geography(self, fields, declared_parish=None):
                return {
                    "sector": {"identificador": "b:1", "confianza": "alta", "estado": "inferido"},
                    "parroquia": {"nombre_normalizado": "conocoto", "confianza": "alta", "estado": "declarado"},
                }

        frame = pd.DataFrame([
            {"source": "Plusvalía", "listing_id": "1", "sector": None, "location": "Conocoto",
             "location_raw": None, "title": "Barrio Uno", "description": ""},
            {"source": "iCasas", "listing_id": "2", "sector": None, "location": "Los Chillos",
             "location_raw": None, "title": "", "description": ""},
        ])
        empty = gpd.GeoDataFrame(columns=["source", "listing_id", "lat", "lon"], geometry=[], crs="EPSG:4326")
        with tempfile.TemporaryDirectory() as directory:
            catalog = Path(directory) / "catalog.json"
            catalog.write_text(json.dumps({"entidades": []}), encoding="utf-8")
            with patch("src.geolocation.integrar_evidencias.Index", FakeIndex), \
                 patch("src.geolocation.integrar_evidencias._parish_meta", return_value={"conocoto": {"canton": "Quito"}}), \
                 patch("src.geolocation.integrar_evidencias._spatial_index", return_value=gpd.GeoDataFrame()), \
                 patch("src.geolocation.integrar_evidencias.public_texts", return_value={}), \
                 patch("src.geolocation.integrar_evidencias.extract_html_coordinates", return_value={}), \
                 patch("src.geolocation.integrar_evidencias.coordinate_frame", return_value=empty):
                records = integrate_records(frame, catalog_path=catalog)
        self.assertEqual([(r["source"], r["listing_id"]) for r in records],
                         [("Plusvalía", "1"), ("iCasas", "2")])
        self.assertEqual(len({(r["source"], r["listing_id"]) for r in records}), 2)

    def test_spatial_and_textual_same_identifier_is_coincident(self):
        spatial = {"candidatos": [{"sector_id": "b:42", "nombre": "Barrio 42", "parroquia": "Conocoto"}]}
        self.assertEqual(_spatial_relation("b:42", "conocoto", spatial), "coincidente")

    def test_parish_conflict_is_preserved(self):
        spatial = {"candidatos": [{"sector_id": "b:42", "nombre": "Barrio 42", "parroquia": "Sangolquí"}]}
        self.assertIn("conflicto_parroquial", _spatial_relation("b:42", "conocoto", spatial))

    def test_spatial_only_is_not_selected_by_textual_scenarios(self):
        row = record("1")
        row["sector_id"] = None
        row["sector_final"] = None
        row["candidatos_originales"] = {"nlp": None, "espacial": [{"sector_id": "b:9"}]}
        self.assertEqual(scenario_records([row], "flexible"), [])

    def test_confidence_and_assignment_state_are_independent(self):
        row = record("2", confidence="alta", state="aproximado")
        self.assertEqual(row["estado_asignacion"], "aproximado")
        self.assertEqual(scenario_records([row], "conservador")[0]["confianza_sector"], "alta")

    def test_no_sector_can_remain_unresolved(self):
        row = record("3")
        row["sector_id"] = None
        row["sector_final"] = None
        row["estado_asignacion"] = "no_resuelto"
        self.assertEqual(scenario_records([row], "flexible"), [])


if __name__ == "__main__":
    unittest.main()
