import unittest

from src.cleaning.auditar_calidad import assess_alert, invalid_number


class CalidadTest(unittest.TestCase):
    def test_dominio_no_confunde_cero_con_ausencia(self):
        self.assertFalse(invalid_number("parking", 0))
        self.assertTrue(invalid_number("construction_m2", 0))
        self.assertTrue(invalid_number("garden", 2))

    def test_extremo_publicado_se_conserva(self):
        result = assess_alert("extremo_iqr", "price_usd", 9e6, {("price_usd", 9e6, "campo_estructurado")})
        self.assertEqual(result["accion"], "conservar")

    def test_discrepancia_estructurada_y_texto_solo(self):
        direct = assess_alert("extremo_iqr", "construction_m2", 900, {("construction_m2", 90, "campo_estructurado")})
        self.assertEqual(direct["valor_propuesto"], 90)
        text = assess_alert("extremo_iqr", "land_m2", 900, {("land_m2", 90, "regla_de_extraccion")})
        self.assertEqual(text["accion"], "revisar")
