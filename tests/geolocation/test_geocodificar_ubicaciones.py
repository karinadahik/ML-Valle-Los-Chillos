import unittest

import geopandas as gpd
from shapely.geometry import LineString, Point, box

from src.geolocation.geocodificar_ubicaciones import effective_names, resolve_feature


class PilotoGeograficoTest(unittest.TestCase):
    def setUp(self):
        self.limits = gpd.GeoDataFrame(
            {"DPA_PARROQ": ["170156", "170550"], "DPA_DESPAR": ["Conocoto", "Sangolquí"]},
            geometry=[box(0, 0, 200, 200), box(200, 0, 400, 200)], crs=32717,
        )
        self.allowed = {"conocoto": "Conocoto", "sangolqui": "Sangolquí"}

    def test_interior_y_borde(self):
        self.assertEqual(resolve_feature([Point(100, 100)], self.limits, self.allowed),
                         ("Conocoto", "coincidencia"))
        self.assertEqual(resolve_feature([Point(190, 100)], self.limits, self.allowed)[1], "cerca_del_limite")

    def test_no_asigna_cabecera(self):
        self.assertEqual(resolve_feature([Point(300, 100)], self.limits, self.allowed)[1],
                         "cabecera_cantonal_sin_desglose")

    def test_rechaza_cruce_y_homonimo(self):
        self.assertEqual(resolve_feature([LineString([(100, 100), (300, 100)])], self.limits,
                                         self.allowed)[1], "fuera_o_cruza_limites")
        self.assertEqual(resolve_feature([Point(100, 100), Point(110, 100)], self.limits,
                                         self.allowed)[1], "homonimo_o_geometria_discontinua")

    def test_reconoce_referencia_publica_sin_extraer_numero(self):
        index = {("calle", "ilalo"): []}
        self.assertEqual(effective_names("Casa ubicada en avenida Ilaló 123.", index), {("calle", "ilalo")})
        self.assertFalse(effective_names("Cerca de la avenida Ilaló.", index))

    def test_segmentos_disjuntos_solo_si_comparten_poligono(self):
        segments = [LineString([(50, 50), (70, 50)]), LineString([(100, 50), (120, 50)])]
        self.assertEqual(resolve_feature(segments, self.limits, self.allowed, grouped_roads=True),
                         ("Conocoto", "coincidencia"))
        segments.append(LineString([(280, 50), (300, 50)]))
        self.assertEqual(resolve_feature(segments, self.limits, self.allowed, grouped_roads=True)[1],
                         "fuera_o_cruza_limites")

    def test_direccion_se_procesa_sin_exportar_numero(self):
        index = {("calle", "ilalo"): []}
        flags = set()
        self.assertEqual(effective_names("Avenida Ilaló 123", index, structured=True, diagnostics=flags),
                         {("calle", "ilalo")})
        self.assertFalse(effective_names("Cerca de avenida Ilaló", index, structured=True))
        self.assertEqual(flags, {"nombre_extraido"})
