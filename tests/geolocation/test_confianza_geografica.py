import unittest

from src.geolocation.confianza_geografica import classify_geography


class ConfianzaGeograficaTest(unittest.TestCase):
    def setUp(self):
        self.diagnosis = {"por_campo": {
            "sector": {"estado": "candidato_unico", "candidato_unico": "Mirasierra", "candidatos": ["Mirasierra"]},
            "parish": {"estado": "candidato_unico", "candidato_unico": "Conocoto", "candidatos": ["Conocoto"]},
        }}

    def test_strict_solo_confirma_campos_registrados(self):
        out = classify_geography({"sector": "", "parish": "Conocoto"}, self.diagnosis)
        self.assertEqual(out["sector"], "nula")
        self.assertEqual(out["parroquia"], "alta")

    def test_moderada_acepta_candidato_unico_como_inferido(self):
        out = classify_geography({"sector": "", "parish": ""}, self.diagnosis, strategy="moderate")
        self.assertEqual(out["sector"], "media")
        self.assertEqual(out["sector_estado"], "inferido")

    def test_contradiccion_es_nula(self):
        diagnosis = {"por_campo": {"sector": {"estado": "contradiccion", "candidatos": ["A", "B"]}, "parish": {"estado": "sin_candidato", "candidatos": []}}}
        out = classify_geography({"sector": "", "parish": ""}, diagnosis, strategy="flexible")
        self.assertEqual(out["sector"], "nula")


if __name__ == "__main__":
    unittest.main()
