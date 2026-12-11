import unittest
from shapely.geometry import box, LineString
from src.geolocation.nlp_territorial import Index, classify_entity_name, relation


class ResolverTests(unittest.TestCase):
    def test_names_without_geographic_value_are_rejected(self):
        self.assertEqual(classify_entity_name("SIN NOMBRE18"), "invalida")
        self.assertEqual(classify_entity_name("Empresa Eléctrica"), "referencia")
        self.assertEqual(classify_entity_name("Hacienda Santa Clara"), "entidad")

    def test_reference_labels_cannot_become_sector_candidates(self):
        self.idx = Index.__new__(Index)
        self.idx.labels = {"bad": "SIN NOMBRE18", "reference": "PODER JUDICIAL", "good": "La Colina"}
        self.assertFalse(self.idx.eligible_candidate("bad"))
        self.assertFalse(self.idx.eligible_candidate("reference"))
        self.assertTrue(self.idx.eligible_candidate("good"))

    def setUp(self):
        self.idx = Index.__new__(Index)
        self.idx.names = {"la armenia":{"a"}, "armenia 2":{"b"}, "miraflores":{"a","c"}, "mirasierra":{"m"}}
        self.idx.links = {("calle_avenida","larga"):{"a","c"}, ("calle_avenida","corta"):{"a"}}
        self.idx.keys = set(self.idx.names) | {"larga","corta"}
        self.idx.admin = set()
        self.idx.typos = {}
        self.idx.parishes = {"a":{"p"}, "b":{"p"}, "c":{"q"}, "m":{"p"}}

    def test_context(self):
        cases = [
            ("casa en Miraflores","","ambiguo"), ("casa en Miraflores","p","inferido"),
            ("no esta en La Armenia","","sin_evidencia"), ("vista al sector La Armenia","","sin_evidencia"),
            ("centro comercial sector La Armenia","","sin_evidencia"),
            ("a cinco minutos de Mirasierra","p","aproximado"), ("casa en Mirasierra","q","incompatible"),
            ("sector Mirasiera","p","aproximado"), ("calle larga y calle corta","","inferido"),
            ("casa en Armenia 2","p","inferido")]
        for text, parish, expected in cases:
            with self.subTest(text=text,parish=parish):
                self.assertEqual(self.idx.resolve([("title",text)],parish)[0][1],expected)

    def test_geometry(self):
        polygon = box(0,0,1,1)
        self.assertEqual(relation(LineString([(0,0),(1,0)]),polygon),0)
        self.assertEqual(relation(box(.1,.1,.5,.5),polygon),1)
