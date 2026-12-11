import unittest

from src.geolocation.catalogo_ampliado import lookup, normalize_name


class CatalogoAmpliadoTest(unittest.TestCase):
    def test_normaliza_tildes_y_espacios(self):
        self.assertEqual(normalize_name("  San   Rafael "), "san rafael")
        self.assertEqual(normalize_name("Sangolquí"), "sangolqui")

    def test_lookup_exacto_y_alias(self):
        catalog = {"entidades": [
            {"nombre_normalizado": "sangolqui", "aliases": ["sangolqui"], "parroquias_candidatas": []},
        ]}
        self.assertEqual(len(lookup("Sangolquí", catalog)), 1)

    def test_homonimos_no_se_resuelven_sin_contexto(self):
        catalog = {"entidades": [
            {"nombre_normalizado": "central", "aliases": ["central"], "parroquias_candidatas": ["Conocoto"]},
            {"nombre_normalizado": "central", "aliases": ["central"], "parroquias_candidatas": ["Sangolquí"]},
        ]}
        self.assertEqual(len(lookup("Central", catalog)), 2)
        self.assertEqual(len(lookup("Central", catalog, context="Conocoto")), 1)

    def test_no_confunde_sector_censal_con_sector(self):
        catalog = {"entidades": [
            {"nombre_normalizado": "1701", "aliases": ["1701"], "tipo": "sector_censal", "parroquias_candidatas": []},
        ]}
        self.assertEqual(lookup("1701", catalog)[0]["tipo"], "sector_censal")


if __name__ == "__main__":
    unittest.main()
