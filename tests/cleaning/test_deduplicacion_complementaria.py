import unittest

import numpy as np
import pandas as pd

from src.cleaning.deduplicacion_complementaria import char_scores, code_key, synthetic_pairs


class DeduplicacionComplementariaTest(unittest.TestCase):
    def test_codigos_excluyen_texto_libre_y_reconocen_grafia(self):
        self.assertIsNone(code_key("texto comercial con espacios 123"))
        self.assertIsNone(code_key("N-A"))
        self.assertIsNotNone(code_key("REF-123"))
        self.assertEqual(code_key("REF-123"), code_key("ref-123"))

    def test_ngramas_recuperan_variante_ortografica(self):
        values = pd.Series(["escalinata marmoleada", "escalinatta marmoleada"] + [None] * 10)
        scores, _ = char_scores(values, np.array([0, 0]), np.array([1, 2]))
        self.assertGreater(scores[0], .10)
        self.assertEqual(scores[1], 0)

    def test_controles_separan_positivos_y_negativos_sin_mutar_base(self):
        frame = pd.DataFrame([{"listing_id": "1", "title": "Casa cerca del parque",
                               "description": "Parque amplio contemplado desde el dormitorio secundario",
                               "price_usd": 100000, "construction_m2": 130, "bathrooms": 2}])
        controls, targets = synthetic_pairs(frame, np.random.default_rng(421))
        self.assertEqual(targets, [(0, 1, True), (0, 2, False)])
        self.assertNotEqual(controls.at[0, "price_usd"], controls.at[1, "price_usd"])
        self.assertEqual(controls.at[2, "bathrooms"], 3)
        self.assertEqual(frame.at[0, "listing_id"], "1")
