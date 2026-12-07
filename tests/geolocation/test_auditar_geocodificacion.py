import unittest

from bs4 import BeautifulSoup

from src.geolocation.auditar_geocodificacion import icasas_signals, plusvalia_signals, scan_signals, summarize
from src.geolocation.normalizar_ubicaciones import load_catalog


class AuditoriaGeocodificacionTest(unittest.TestCase):
    def test_distingue_ubicacion_y_referencia_de_cercania(self):
        result = scan_signals(
            "Casa ubicada en la avenida Ilaló, cerca del parque Metropolitano, a dos cuadras de la calle Zamora."
        )
        self.assertIn(("calle", "efectiva"), result)
        self.assertIn(("calle", "cercania"), result)
        self.assertIn(("referencia_publica", "cercania"), result)
        self.assertNotIn(("referencia_publica", "efectiva"), result)
        self.assertEqual(scan_signals("Cerca de la calle Zamora", structured=True), {("calle", "cercania")})

    def test_interseccion_y_categorias_sin_nombres_exportables(self):
        result = scan_signals("Av. Ilaló y calle Zamora, barrio El Tingo y urbanización Los Pinos", structured=True)
        self.assertTrue({("interseccion", "efectiva"), ("barrio", "efectiva"), ("urbanizacion", "efectiva")} <= result)
        self.assertNotIn("Ilaló", repr(result))

    def test_frases_genericas_o_negadas(self):
        self.assertFalse(scan_signals("Calle principal, urbanización privada y parque infantil."))
        self.assertEqual(scan_signals("No está ubicada en la calle Zamora."), {("calle", "ambigua")})

    def test_plusvalia_separa_direccion_visibilidad_y_precision(self):
        posting = {"postingLocation": {
            "address": {"name": "calle Zamora 123", "visibility": "EXACT"},
            "postingGeolocation": {"geolocation": {"latitude": "oculta", "longitude": "oculta"}, "visibility": None},
        }}
        flags, context = plusvalia_signals(None, posting, set(), load_catalog())
        self.assertTrue({"direccion_estructurada", "par_campos_coordenadas", "visibilidad_geo_nula",
                         "marca_direccion_exact"} <= flags)
        self.assertNotIn("precision_geo_campo", flags)
        self.assertNotIn("Zamora", repr((flags, context)))
        self.assertNotIn("oculta", repr((flags, context)))

    def test_icasas_cuenta_toponimo_adicional_y_presencia_de_coordenadas(self):
        card = BeautifulSoup(
            '<li><span itemprop="address"><meta itemprop="streetAddress" content="barrio El Tingo">'
            '<meta itemprop="addressLocality" content="Conocoto"></span>'
            '<span itemprop="geo"><meta itemprop="latitude" content="oculta">'
            '<meta itemprop="longitude" content="oculta"></span></li>', "html.parser",
        ).li
        flags, _ = icasas_signals(card, {"item_category3": "Conocoto/Quito/Pichincha"}, {"Conocoto"}, load_catalog())
        self.assertTrue({"direccion_estructurada", "par_campos_coordenadas"} <= flags)
        self.assertNotIn("toponimo_estructurado_adicional", flags)
        flags, _ = icasas_signals(card, {"item_category3": "Conocoto/Quito/Pichincha"}, set(), load_catalog())
        self.assertIn("toponimo_estructurado_adicional", flags)

    def test_ausencia_de_senales_y_falta_de_cruce_son_distintas(self):
        key = ("Plusvalía", "1")
        result = summarize([key, ("Plusvalía", "2")], {key: {"campos": set(), "senales": set()}})
        self.assertEqual(result["cruzados"], 1)
        self.assertEqual(result["sin_cruce"], 1)
        self.assertEqual(result["sin_senales_nombradas_ni_direccion_ni_coord"], 1)
