import unittest
from unittest.mock import patch

import pandas as pd

from src.geolocation.geoapify_cliente import (
    GeoapifyClient,
    INDEPENDENT_CONTROLS,
    SECOND_PILOT_CONTROLS,
    STUDY_FILTER,
    accept_result,
    build_query,
    evaluate_control,
    PilotEvaluationError,
    prepare_queries,
    query_variants,
    run_independent_controls,
    run_and_evaluate_controls,
)


class GeoapifyClientTests(unittest.TestCase):
    def test_query_contains_only_geographic_context(self):
        query = build_query(address="Av. Ilaló", parish="Alangasí")
        self.assertIn("Av. Ilaló", query)
        self.assertNotIn("precio", query.lower())

    def test_generic_location_is_not_queryable(self):
        self.assertEqual(build_query(location="Los Chillos"), "")

    def test_equivalent_queries_are_deduplicated(self):
        frame = pd.DataFrame([
            {"source": "A", "listing_id": "1", "location": "Av. Ilalo", "parish": "Alangasi"},
            {"source": "B", "listing_id": "2", "location": "Av. Ilalo", "parish": "Alangasi"},
        ])
        result = prepare_queries(frame)
        self.assertEqual(len(result), 1)
        self.assertEqual(set(result.iloc[0]["anuncios"]), {("A", "1"), ("B", "2")})

    def test_dry_run_never_calls_transport(self):
        called = []
        client = GeoapifyClient(dry_run=True, transport=lambda params: called.append(params))
        result = client.geocode("Av. Ilalo, Alangasi, Ecuador")
        self.assertEqual(result["status"], "simulated")
        self.assertEqual(called, [])
        self.assertEqual(client.used, 0)

    def test_budget_is_strict(self):
        client = GeoapifyClient(dry_run=False, api_key="test", max_requests=0)
        with self.assertRaises(RuntimeError):
            client.geocode("Av. Ilalo, Alangasi, Ecuador")

    def test_first_result_is_not_accepted_by_type_alone(self):
        self.assertFalse(accept_result({"result_type": "city", "place_id": "x", "rank": {"confidence": 1}}))
        self.assertTrue(accept_result({"result_type": "building", "place_id": "x",
                                       "rank": {"match_type": "full_match"}}))

    def test_simulated_response_transport_is_sanitized(self):
        def transport(_params):
            return {"results": [{"place_id": "x", "lat": -0.3, "lon": -78.45,
                                  "result_type": "building", "rank": {"match_type": "full_match"},
                                  "datasource": {"license": "ODbL"}, "private_field": "discard"}]}

        client = GeoapifyClient(dry_run=False, api_key="test", max_requests=1,
                                interval=0, transport=transport)
        result = client.geocode("Av. Ilalo, Alangasi, Ecuador")
        self.assertEqual(result["status"], "ok")
        self.assertNotIn("private_field", result["results"][0])
        self.assertEqual(client.used, 1)

    def test_controls_and_study_filter_are_fixed(self):
        self.assertEqual(len(INDEPENDENT_CONTROLS), 20)
        self.assertIn("countrycode:ec", STUDY_FILTER)
        self.assertIn("rect:", STUDY_FILTER)

    def test_controls_use_simulation_without_requests(self):
        client = GeoapifyClient(dry_run=True, max_requests=40)
        result = run_independent_controls(client)
        self.assertEqual(len(result), 20)
        self.assertEqual(client.used, 0)
        evaluations = [evaluate_control(row, row["response"]) for row in result]
        self.assertEqual([item["control_id"] for item in evaluations],
                         [control["id"] for control in INDEPENDENT_CONTROLS])

    def test_full_pilot_flow_with_simulated_http_responses(self):
        calls = []

        def transport(params):
            calls.append(params)
            return {"results": [{
                "place_id": "control-place", "name": "Andaluz", "formatted": "Andaluz, Ecuador",
                "result_type": "suburb", "rank": {"match_type": "full_match", "confidence": 0.9},
                "datasource": {"sourcename": "test", "license": "ODbL"},
            }]}

        client = GeoapifyClient(dry_run=False, api_key="test", max_requests=40,
                                retries=0, interval=0, transport=transport)
        completed = run_and_evaluate_controls(client)
        self.assertEqual(len(completed), 20)
        self.assertEqual(len(calls), 20)
        self.assertEqual(client.used, 20)
        self.assertEqual([row["id"] for row in completed], [control["id"] for control in INDEPENDENT_CONTROLS])
        self.assertTrue(all("evaluation" in row for row in completed))

    def test_evaluation_error_preserves_results_and_does_not_repeat(self):
        calls = []

        def transport(_params):
            calls.append(1)
            return {"results": []}

        client = GeoapifyClient(dry_run=False, api_key="test", max_requests=40,
                                retries=0, interval=0, transport=transport)
        real_evaluator = evaluate_control

        def fail_on_second(control, response):
            if control["id"] == INDEPENDENT_CONTROLS[1]["id"]:
                raise ValueError("simulated evaluator failure")
            return real_evaluator(control, response)

        with patch("src.geolocation.geoapify_cliente.evaluate_control", side_effect=fail_on_second):
            with self.assertRaises(PilotEvaluationError) as raised:
                run_and_evaluate_controls(client)
        self.assertEqual(len(raised.exception.completed), 2)
        self.assertEqual(client.used, 2)
        self.assertEqual(len(calls), 2)
        self.assertEqual(raised.exception.completed[-1]["id"], INDEPENDENT_CONTROLS[1]["id"])

    def test_control_evaluation_keeps_sector_unresolved(self):
        control = INDEPENDENT_CONTROLS[0]
        evaluation = evaluate_control(control, {"status": "ok", "results": [
            {"result_type": "city", "place_id": "x"}
        ]})
        self.assertFalse(evaluation["resultado_especifico"])
        self.assertTrue(evaluation["sector_requiere_revision"])
        self.assertFalse(evaluation["coincidencia_lugar_solicitado"])

    def test_zero_and_multiple_results_are_distinct(self):
        control = INDEPENDENT_CONTROLS[0]
        zero = evaluate_control(control, {"status": "ok", "results": []})
        many = evaluate_control(control, {"status": "ok", "results": [
            {"result_type": "city", "place_id": "a"},
            {"result_type": "city", "place_id": "b"},
        ]})
        self.assertEqual(zero["estado_evaluacion"], "sin_resultados")
        self.assertEqual(many["estado_evaluacion"], "multiples_candidatos")

    def test_wrong_high_confidence_place_is_rejected_jointly(self):
        control = next(item for item in INDEPENDENT_CONTROLS if item["id"] == "R07")
        result = evaluate_control(control, {"status": "ok", "results": [{
            "name": "Terranova", "formatted": "Terranova, Ecuador", "result_type": "suburb",
            "place_id": "wrong", "lat": -0.3069491, "lon": -78.5018999,
            "rank": {"confidence": 1, "match_type": "full_match"},
        }]})
        self.assertEqual(result["estado_evaluacion"], "candidato_incompatible")
        self.assertFalse(result["coincidencia_conjunta"])

    def test_local_positive_control_requires_same_candidate(self):
        from src.geolocation.geoapify_cliente import _load_local_reference

        local = _load_local_reference()
        row = local["barrios"]
        row = row[row["nombre_barrio_sector"].astype(str).str.casefold() == "yanahuayco"].iloc[0]
        point = __import__("geopandas").GeoDataFrame(geometry=[row.geometry.centroid], crs=32717).to_crs(4326).geometry.iloc[0]
        control = next(item for item in INDEPENDENT_CONTROLS if item["id"] == "Q04")
        result = evaluate_control(control, {"status": "ok", "results": [{
            "name": "Yanahuayco", "formatted": "Yanahuayco, Amaguaña, Ecuador", "result_type": "suburb",
            "place_id": "yanahuayco", "lat": point.y, "lon": point.x,
            "rank": {"confidence": 0.9, "match_type": "full_match"},
        }]})
        self.assertEqual(result["estado_evaluacion"], "coincidencia_conjunta")

    def test_second_pilot_is_ten_controls_and_variants_are_deduplicated(self):
        self.assertEqual(len(SECOND_PILOT_CONTROLS), 10)
        variants = query_variants(SECOND_PILOT_CONTROLS[0])
        self.assertEqual(len({(item["text"], item["type"]) for item in variants}), len(variants))
        self.assertTrue(all("portal" not in item["metodo"] for item in variants))
