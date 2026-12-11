import unittest

import pandas as pd

from src.cleaning.construir_dataset_final import WITHHELD, choose_representative, model_groups, release_view
from src.scraping.consolidar_plusvalia import COLUMNS, KEY


class ConstruccionFinalTest(unittest.TestCase):
    def test_protege_elegibilidad_y_prefiere_completitud(self):
        one, two = ("Plusvalía", "123"), ("iCasas", "abc")
        rows = pd.DataFrame([{**dict.fromkeys(COLUMNS), **dict(zip(KEY, one)), "price_usd": 10},
                             {**dict.fromkeys(COLUMNS), **dict(zip(KEY, two)), "price_usd": 10, "bathrooms": 2}]).set_index(KEY)
        state = {one: {"salida": "final"}, two: {"salida": "pendiente"}}
        self.assertEqual(choose_representative(rows, one, two, state)[:2], (one, two))
        state[two]["salida"] = "final"
        self.assertEqual(choose_representative(rows, one, two, state)[:2], (two, one))

    def test_grupos_mantienen_claves_y_solitarios_estables(self):
        one, two, solo = ("Plusvalía", "123"), ("iCasas", "abc"), ("iCasas", "def")
        prior = [{"grupo": "G001", "miembros": [dict(zip(KEY, key)) for key in (one, two)]}]
        groups = model_groups([one, two, solo], prior)
        self.assertEqual(groups["grupo_preventivo"].tolist()[:2], ["G001", "G001"])
        self.assertEqual(groups.at[2, "grupo_preventivo"], model_groups([solo], prior).at[0, "grupo_preventivo"])

    def test_exportacion_solo_admite_toponimos_catalogados(self):
        frame = pd.DataFrame([{**dict.fromkeys(WITHHELD, "texto no publicable"),
                               "location": "ubicación no catalogada", "sector": "La Armenia", "parish": "Conocoto"}])
        catalog = ({"conocoto": ("Conocoto", "parroquia"), "la armenia": ("La Armenia", "sector")}, {}, None)
        exported = release_view(frame, catalog)
        self.assertTrue(exported[list(WITHHELD)].isna().all().all())
        self.assertTrue(pd.isna(exported.at[0, "location"]))
        self.assertEqual(exported.at[0, "sector"], "La Armenia")
