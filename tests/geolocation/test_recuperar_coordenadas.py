import unittest

from src.geolocation.recuperar_coordenadas import (
    coordinate_status,
    parse_coordinate,
    reconcile_labels,
)


class CoordinateTests(unittest.TestCase):
    def test_valid_coordinate(self):
        self.assertEqual(parse_coordinate("-0.30", "-78.45"), (-0.3, -78.45))

    def test_invalid_coordinate(self):
        self.assertIsNone(parse_coordinate("-91", "-78.45"))
        self.assertIsNone(parse_coordinate("texto", "-78.45"))

    def test_repeated_coordinate_is_diagnostic(self):
        self.assertEqual(
            coordinate_status(in_area=True, repeated=True), "repetida_requiere_revision"
        )

    def test_unknown_visibility_is_not_authorized(self):
        self.assertEqual(
            coordinate_status(in_area=True, repeated=False), "publica_visibilidad_pendiente"
        )

    def test_outside_area_is_rejected_for_spatial_assignment(self):
        self.assertEqual(
            coordinate_status(in_area=False, repeated=False), "fuera_area"
        )

    def test_hidden_coordinate_is_not_utilizable(self):
        self.assertEqual(
            coordinate_status(in_area=True, repeated=False, visibility="oculta"),
            "no_utilizable",
        )

    def test_text_spatial_agreement_and_conflict_are_separate(self):
        self.assertEqual(
            reconcile_labels("La Colina", ["La Colina"], "Sangolqui", "Sangolqui"),
            {"sector": "coincidente", "parroquia": "coincidente"},
        )
        self.assertEqual(
            reconcile_labels("La Armenia", ["La Armenia 1"], "Conocoto", "Conocoto")["sector"],
            "granularidad_o_anidamiento",
        )
        self.assertEqual(
            reconcile_labels("La Armenia", ["Capelo"], "Conocoto", "Sangolqui")["parroquia"],
            "conflicto_parroquial_revisar",
        )
