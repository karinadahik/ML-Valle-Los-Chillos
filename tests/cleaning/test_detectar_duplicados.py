import unittest

import numpy as np
import pandas as pd

from src.cleaning.detectar_duplicados import AREAS, COUNTS, compare, numeric_comparison, potential_groups


class DuplicadosTest(unittest.TestCase):
    def test_nulo_no_es_coincidencia_ni_contradiccion(self):
        match, conflict = numeric_comparison(pd.DataFrame({"area": [100, None, 101]}),
                                             "area", np.array([0, 0]), np.array([1, 2]), 3)
        self.assertEqual(match.tolist(), [False, True])
        self.assertEqual(conflict.tolist(), [False, False])

    def test_precio_y_huella_sin_texto_solo_generan_confianza_baja(self):
        data = dict.fromkeys(AREAS + COUNTS, [None, None, None])
        data.update(property_type=["casa"] * 3, location=[None] * 3, sector=[None] * 3, parish=[None] * 3,
                    title=[None] * 3, description=[None] * 3, price_usd=[100000] * 3,
                    construction_m2=[120, 120, None], bedrooms=[3, 3, None], bathrooms=[2, 2, None],
                    hoa_fee_usd=[None] * 3, age_years=[None] * 3)
        _, _, levels, _, _, _ = compare(pd.DataFrame(data))
        self.assertEqual(levels.tolist(), [1, 0, 0])

    def test_cadena_no_equivale_a_grupo_con_respaldo_par_a_par(self):
        left, right = np.triu_indices(3, k=1)
        membership, groups = potential_groups(3, left, right, np.array([3, 1, 2]))
        self.assertEqual(len(set(membership.values())), 1)
        self.assertEqual(groups[0][1:], ([0, 1, 2], False))

    def test_triangulo_completo_se_distingue_de_una_cadena(self):
        left, right = np.triu_indices(3, k=1)
        _, groups = potential_groups(3, left, right, np.array([3, 2, 2]))
        self.assertTrue(groups[0][2])
