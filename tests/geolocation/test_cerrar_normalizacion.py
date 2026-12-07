import unittest

from src.geolocation.cerrar_normalizacion import adjudicate, classify
from src.geolocation.normalizar_ubicaciones import load_catalog


class CierreTest(unittest.TestCase):
    def test_cruce_aislado_y_propuestas_discrepantes(self):
        option = {"origen": "osm", "valor": "Conocoto"}
        self.assertIsNone(adjudicate([option], "parish", [])[0])
        self.assertEqual(adjudicate([option, option | {"valor": "Alangasí"}], "parish", [])[1],
                         "propuestas_discrepantes")

    def test_dos_contextos_explicitos_y_rotulo_no_parroquial(self):
        evidence = [{"campo": field, "nombre": "La Colina", "contexto": "ubicacion_explicita",
                     "rotulo": "urbanizacion"} for field in ("html_plusvalia.title", "html_plusvalia.descriptionNormalized")]
        candidate = [{"origen": "textual", "valor": "La Colina"}]
        self.assertEqual(adjudicate(candidate, "sector", evidence)[0], "La Colina")
        self.assertIsNone(adjudicate(candidate, "parish", evidence)[0])

    def test_estados_sin_inferir_fuera_por_ausencia(self):
        catalog = load_catalog()
        self.assertEqual(classify({"location": "Los Chillos"}, set(), [], catalog), "desconocida")
        self.assertEqual(classify({"location_raw": "Cuenca"}, set(), [], catalog), "posible_fuera_del_ambito")
        self.assertEqual(classify({"parish": "Conocoto"}, {"parish"}, [], catalog), "contradictoria")
