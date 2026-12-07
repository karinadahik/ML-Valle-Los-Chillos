import unittest

from src.scraping.extraer_icasas import inspect_inventory, resolve_duplicates, validate_listing
from src.scraping.inspeccionar_icasas import COLUMNS, icasas_area, icasas_number


class NumerosICasasTest(unittest.TestCase):
    def test_formato_local_de_texto(self):
        for text, expected in (
            ("218,23", 218.23),
            ("1.234", 1234),
            ("1.234,56", 1234.56),
            ("1.234.567,89", 1234567.89),
            ("200.000", 200000),
        ):
            with self.subTest(text=text):
                self.assertEqual(icasas_number(text), expected)

    def test_json_nativo_no_aplica_separadores(self):
        self.assertEqual(icasas_number(1.234), 1.234)
        self.assertEqual(icasas_number(218.23), 218.23)
        self.assertIs(type(icasas_number(100)), int)

    def test_rechaza_ambiguos_o_invalidos(self):
        for value in ("1234.56", "1,234.56", "12.34,56", "100–200", "USD 100", True, float("inf")):
            with self.subTest(value=value):
                self.assertIsNone(icasas_number(value))
        self.assertIsNone(icasas_area("0,00"))
        self.assertIsNone(icasas_area("-1.234,50"))


class ControlICasasTest(unittest.TestCase):
    def test_id_repetido_equivalente_y_conflictivo(self):
        row = dict.fromkeys(COLUMNS) | {"listing_id": "ab-12-cd-34-ef", "price_usd": 200000}
        for second, expected, decision in (
            (row.copy(), 1, "conservar_primera_equivalente"),
            (row | {"price_usd": 210000}, 2, "conservar_todas_por_conflicto"),
        ):
            rows, events, distinct = resolve_duplicates([(row, {"pagina": 14}), (second, {"pagina": 15})])
            self.assertEqual((len(rows), distinct), (expected, 1))
            self.assertEqual(events[0]["decision"], decision)
            self.assertEqual(events[0]["columnas_distintas"], [] if expected == 1 else ["price_usd"])

    def test_valida_localidad_individual(self):
        entry = {
            "item_category": "Casa", "item_category2": "venta", "currency": "USD",
            "price": 100000, "item_id": "ab-12-cd-34-ef", "item_category3": "La Merced/Quito/Pichincha",
        }
        self.assertIsNone(validate_listing(entry, "quito", ["merced"]))
        self.assertEqual(validate_listing(entry, "quito", ["conocoto"]), "localidad_individual_no_coincide_con_busqueda")

    def test_paginacion_completa_y_pagina_faltante(self):
        def entry(city, page, next_dom):
            return {"busqueda": city, "pagina": page, "anunciados": 0, "localidades": [], "siguiente_dom": next_dom}

        pages = [entry("quito", 1, True), entry("quito", 2, True), entry("quito", 3, False),
                 entry("ruminahui", 1, False)]
        report = {"busquedas": {}, "alertas": [], "errores": []}
        inspect_inventory(pages, "completo", report)
        self.assertFalse(report["errores"])
        inspect_inventory([pages[0], *pages[2:]], "completo", report)
        self.assertEqual(report["errores"][0]["motivo"], "paginacion_incompleta_o_repetida")
