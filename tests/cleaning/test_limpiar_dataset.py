import unittest

from src.cleaning.limpiar_dataset import decide_territory, explicit_fee_waiver, price_evidence, text_flags


class CleaningRulesTests(unittest.TestCase):
    def test_zero_fee_requires_explicit_and_uncontradicted_absence(self):
        self.assertFalse(explicit_fee_waiver(text_flags("Casa con jardín")))
        self.assertTrue(explicit_fee_waiver(text_flags("Departamento sin pago de alícuota")))
        self.assertFalse(explicit_fee_waiver(text_flags("Sin alícuota", "Alícuota mensual de $45")))

    def test_only_sale_amount_in_usd_is_valid(self):
        prices = price_evidence([("alquiler", "USD", 400), ("venta", "USD", 95000),
                                 ("venta", "EUR", 100000), ("venta", "USD", 1)])
        self.assertEqual({value for kind, value in prices if kind == "precio_venta_usd"}, {95000})
        self.assertIn(("operacion", "alquiler"), prices)

    def test_filter_alone_does_not_establish_territorial_membership(self):
        self.assertEqual(decide_territory("desconocida", {("filtro_territorial", "Conocoto")}, set())[0], "pendiente")

    def test_in_scope_conflict_can_be_kept_without_assigning_a_parish(self):
        signals = {("estructurada", "Sangolquí"), ("ubicacion_explicita", "Cotogchoa")}
        self.assertEqual(decide_territory("contradictoria", signals, set())[0], "limpio")

    def test_ambiguous_special_case_vs_verified_outside(self):
        self.assertEqual(decide_territory("desconocida", {("taxonomia_general", "ruminahui")},
                                          text_flags("Norte de Quito"), special=True)[0], "pendiente")
        self.assertEqual(decide_territory("desconocida", {("taxonomia_fuera", "cuenca")}, set())[0], "excluido")
