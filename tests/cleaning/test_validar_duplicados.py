import unittest
from collections import Counter

import numpy as np

from src.cleaning.validar_duplicados import identity_evidence, independent_indices, media_key, review_numeric


class ValidacionDuplicadosTest(unittest.TestCase):
    def test_galeria_compartida_no_confirma_identidad(self):
        a, b = ("iCasas", "1"), ("iCasas", "2")
        result = identity_evidence(a, b, {a: {"x", "y"}, b: {"x", "y"}}, Counter(x=2, y=3))
        self.assertEqual(result["clasificacion"], "identidad_indeterminada")
        self.assertEqual(result["referencias_compartidas"], 2)
        self.assertEqual(result["compartidas_solo_en_estas_dos_fichas"], 1)

    def test_referencia_local_descarta_rastreo_y_dominios_ajenos(self):
        one = "https://img10.naventcdn.com/avisos/1/23/45/ejemplo.jpg?token=ignorado"
        two = "https://img11.naventcdn.com/avisos/1/23/45/ejemplo.jpg"
        self.assertIsNotNone(media_key(one, "Plusvalía"))
        self.assertEqual(media_key(one, "Plusvalía"), media_key(two, "Plusvalía"))
        self.assertIsNone(media_key("https://ejemplo.test/avisos/ejemplo.jpg", "Plusvalía"))

    def test_muestra_excluye_calibracion_y_es_reproducible(self):
        keys = [("Plusvalía", "1"), ("Plusvalía", "2"), ("iCasas", "1"), ("iCasas", "2")]
        left, right = np.triu_indices(4, k=1)
        forbidden = {(keys[0], keys[1]), (keys[0], keys[2])}
        first = independent_indices(left, right, range(len(left)), keys, forbidden, np.random.default_rng(4202), 2)
        second = independent_indices(left, right, range(len(left)), keys, forbidden, np.random.default_rng(4202), 2)
        self.assertEqual(first, second)
        self.assertTrue(set(first).isdisjoint({0, 1}))

    def test_alicuota_invalida_se_distingue_de_precio_no_verificado(self):
        alert = {"variable": "hoa_fee_usd", "referencia": "price_usd", "estado": "persiste",
                 "valor_actual": 130000, "referencia_actual": 100000}
        verified = review_numeric(alert, {("price_usd", 100000, "campo_estructurado")})
        uncertain = review_numeric(alert, {("price_usd", 100000, "regla_de_extraccion")})
        self.assertEqual(verified["variable_propuesta"], "hoa_fee_usd")
        self.assertIsNone(verified["valor_propuesto"])
        self.assertEqual(uncertain["accion_propuesta"], "separar_sin_precio_objetivo_verificado")

    def test_superficie_inconsistente_no_cambia_precio(self):
        alert = {"variable": "construction_m2", "referencia": "total_m2", "estado": "persiste",
                 "valor_actual": 130, "referencia_actual": 100}
        result = review_numeric(alert, {("construction_m2", 130, "campo_estructurado"),
                                        ("total_m2", 100, "campo_estructurado")})
        self.assertEqual(result["variable_propuesta"], "construction_m2")
        self.assertIsNone(result["valor_propuesto"])
