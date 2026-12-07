import unittest

from src.geolocation.diagnostico_geografico import diagnose_record, potential, review_material
from src.geolocation.normalizar_ubicaciones import load_catalog, normalize_record


class NormalizacionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_catalog()

    def normalize(self, **fields):
        return normalize_record(fields, self.catalog)

    def test_variantes_ortograficas_y_fuente_intacta(self):
        raw = "  SANGOLQUI ,  Rumiñahui "
        result, record = self.normalize(location_raw=raw, parish="sangolqui", location="SANGOLQUI")
        self.assertEqual(result, {"location": "Sangolquí", "parish": "Sangolquí", "sector": None})
        self.assertEqual(record["valores_anteriores"]["location_raw"], raw)
        self.assertTrue(all(change["confianza"] == "alta" for change in record["asignaciones"]))

    def test_evitar_coincidencias_parciales(self):
        _, record = self.normalize(description="Ubicada en Conocotobamba y Mirasierra2.")
        self.assertEqual(record["candidatos"], [])

    def test_cercania_no_compite_con_ubicacion(self):
        result, record = self.normalize(
            location_raw="Conocoto", description="Ubicada en Conocoto, cerca del sector La Armenia. A 5 minutos de Sangolquí."
        )
        self.assertEqual(result["parish"], "Conocoto")
        self.assertIsNone(result["sector"])
        self.assertEqual(record["contradicciones"], [])
        self.assertEqual({e["nombre"] for e in record["evidencia"] if e["contexto"] == "cercania"},
                         {"La Armenia", "Sangolquí"})

    def test_contradiccion_preserva_todos_los_valores(self):
        result, record = self.normalize(location_raw="Conocoto", parish="Sangolquí", location="Los Chillos")
        self.assertEqual(result["parish"], "Sangolquí")
        self.assertEqual(result["location"], "Los Chillos")
        self.assertEqual(record["asignaciones"], [])
        self.assertEqual(record["estado"], "contradiccion")

    def test_tipo_contradictorio(self):
        _, record = self.normalize(location_raw="Parroquia La Armenia")
        self.assertEqual(record["contradicciones"][0]["motivo"], "tipo_declarado_distinto_del_catalogo")

    def test_texto_explicito_solo_tiene_confianza_media(self):
        result, record = self.normalize(title="Casa en Alangasí", description="Ubicada en Alangasí.")
        self.assertIsNone(result["parish"])
        self.assertEqual(record["confianza"], "media")
        self.assertEqual(record["asignaciones"], [])

    def test_sector_no_infiere_parroquia(self):
        result, _ = self.normalize(location_raw="La Colina", location="Los Chillos")
        self.assertEqual(result["sector"], "La Colina")
        self.assertIsNone(result["parish"])
        self.assertEqual(result["location"], "Los Chillos")

    def test_ubicacion_desconocida_se_conserva(self):
        result, record = self.normalize(location="Ubicación sin clasificar")
        self.assertEqual(result["location"], "Ubicación sin clasificar")
        self.assertEqual(record["estado"], "sin_candidato")
        self.assertEqual(record["confianza"], "baja")


class DiagnosticoGeograficoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_catalog()

    def diagnose(self, baseline=None, **fields):
        row = {"source": "Plusvalía", "listing_id": "151064531"} | fields
        previous = dict.fromkeys(("location", "sector", "parish")) | (baseline or {})
        return diagnose_record(row, previous, self.catalog)

    def test_expresiones_de_ubicacion(self):
        for field, text, expected in (
            ("parish", "Casa en Conocoto", "Conocoto"),
            ("parish", "Venta en Sangolqui", "Sangolquí"),
            ("sector", "Ubicada en La Armenia", "La Armenia"),
            ("parish", "Departamento en el sector Conocoto", "Conocoto"),
        ):
            with self.subTest(text=text):
                state = self.diagnose(title=text)["por_campo"][field]
                self.assertEqual((state["candidato_unico"], state["confianza"]), (expected, "media"))

    def test_parroquia_formal_erronea_y_sector_coloquial(self):
        formal = self.diagnose(title="Parroquia La Armenia")["por_campo"]["parish"]
        self.assertEqual(formal["estado"], "contradiccion")
        colloquial = self.diagnose(location_raw="Sector Conocoto")["por_campo"]["parish"]
        self.assertEqual(colloquial["estado"], "candidato_unico")
        self.assertEqual(colloquial["candidato_unico"], "Conocoto")

    def test_cercania_negacion_y_confianza_por_campo(self):
        result = self.diagnose(
            location_raw="Conocoto",
            description="Ubicada en La Armenia; cerca del sector La Colina; no está ubicada en Sangolquí.",
        )
        self.assertEqual(result["por_campo"]["parish"]["confianza"], "alta")
        self.assertEqual(result["por_campo"]["sector"]["confianza"], "media")
        contexts = {item["nombre"]: item["contexto"] for item in result["evidencia"]}
        self.assertEqual(contexts["La Colina"], "cercania")
        self.assertEqual(contexts["Sangolquí"], "negada")

    def test_mencion_aislada_no_equivale_a_contradiccion(self):
        result = self.diagnose(
            {"parish": "Sangolquí"}, location_raw="Sangolquí",
            title="Sangolquí", description="Cotogchoa. Sangolquí.",
        )
        self.assertEqual(result["por_campo"]["parish"]["estado"], "ambiguo")
        self.assertIsNone(result["por_campo"]["parish"]["candidato_unico"])
        self.assertEqual(result["valores_fase_2_1"]["parish"], "Sangolquí")
        conflicting = self.diagnose(
            location_raw="Sangolquí", description="Ubicada en Cotogchoa.",
        )
        self.assertEqual(conflicting["por_campo"]["parish"]["estado"], "contradiccion")

    def test_url_geografica_es_debil_y_sin_parametros(self):
        result = self.diagnose(
            url="https://www.plusvalia.com/propiedades/clasificado/veclcain-venta-la-armenia-151064531.html?zona=conocoto#sangolqui"
        )
        self.assertEqual(result["por_campo"]["sector"]["estado"], "solo_indicios")
        self.assertEqual([item["nombre"] for item in result["evidencia"]], ["La Armenia"])
        foreign = self.diagnose(
            url="https://ejemplo.com/propiedades/clasificado/veclcain-la-armenia-151064531.html"
        )
        self.assertFalse(foreign["evidencia"])

    def test_cobertura_y_relaciones_no_convierten_evidencia_en_asignacion(self):
        row = self.diagnose(location_raw="Conocoto", description="Ubicada en La Armenia")
        measures = potential([row])
        self.assertEqual(measures["parish"]["candidatos_unicos_alta"], 1)
        self.assertEqual(measures["sector"]["candidatos_unicos_media"], 1)
        self.assertTrue(all(value is None for value in row["valores_fase_2_1"].values()))
        _, pairs, special = review_material([row])
        self.assertEqual(pairs[0]["estado"], "pendiente_verificacion_oficial")
        self.assertEqual(special[0]["listing_id"], "151064531")
