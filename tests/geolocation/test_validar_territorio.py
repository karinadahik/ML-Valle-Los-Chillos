import unittest

from src.geolocation.normalizar_ubicaciones import load_catalog
from src.geolocation.validar_territorio import assess_case, plusvalia_evidence, reference_notes, select_cases


class ValidacionTerritorialTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_catalog()

    def case(self, sector, posting):
        record = {
            "source": "Plusvalía", "listing_id": "151064531",
            "valores_fase_2_1": {"location": None, "sector": sector, "parish": None},
            "evidencia": [],
        }
        evidence = plusvalia_evidence(None, posting, self.catalog)
        return assess_case(record, {"parish": ["prueba"]}, [{"archivo": "prueba.html", "evidencia": evidence}])

    def test_referencia_municipal_no_asigna_parroquia(self):
        case = self.case("La Armenia", {"postingLocation": {"location": {"name": "La Armenia"}}})
        self.assertEqual(case["referencias_contextuales"][0]["parish"], "Conocoto")
        self.assertIsNone(case["campos"]["parish"]["valor_propuesto"])

    def test_la_colina_alta_no_es_alias_de_la_colina(self):
        self.assertEqual(reference_notes("La Colina")[0]["estado"], "alcance_distinto_no_equivalente")

    def test_ubicacion_individual_estructurada_y_cercania(self):
        case = self.case("La Colina", {
            "postingLocation": {"location": {"name": "Sangolqui"}},
            "descriptionNormalized": "Casa en Sangolquí, cerca de Cotogchoa.",
        })
        self.assertEqual(case["campos"]["parish"]["estado"], "verificada_en_ficha")
        self.assertEqual(case["campos"]["parish"]["valor_propuesto"], "Sangolquí")

    def test_taxonomia_y_texto_efectivo_en_conflicto(self):
        case = self.case(None, {
            "postingLocation": {"location": {"name": "Sangolquí"}},
            "descriptionNormalized": "Casa en Cotogchoa, Sangolquí.",
        })
        self.assertEqual(case["campos"]["parish"]["estado"], "contradictoria")
        self.assertIsNone(case["campos"]["parish"]["valor_propuesto"])

    def test_seleccion_conserva_los_motivos_superpuestos(self):
        record = {
            "source": "Plusvalía", "listing_id": "151064531",
            "valores_fase_2_1": {"sector": "Mirasierra", "parish": None},
            "por_campo": {"parish": {"candidato_unico": "Alangasí", "confianza": "media"}},
        }
        _, scopes = select_cases([record])[("Plusvalía", "151064531")]
        self.assertEqual(scopes["parish"], [
            "sector_registrado_sin_parroquia", "candidato_medio_fase_2_2", "caso_prioritario",
        ])
