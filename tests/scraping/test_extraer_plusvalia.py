import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from src.scraping.extraer_plusvalia import (
    PARISHES,
    SECTORS,
    catalog_matches,
    clean_text,
    explicit_features,
    input_paths,
    positive_area,
    text_fragments,
)


class SuperficiesTest(unittest.TestCase):
    def test_separadores_de_miles_y_decimales(self):
        for raw, expected in (
            ("2.000", 2000),
            ("2,000", 2000),
            ("1.234,56", 1234.56),
            ("1,234.56", 1234.56),
            ("1 234,56", 1234.56),
            ("123,45", 123.45),
            ("123.45", 123.45),
        ):
            with self.subTest(raw=raw):
                text = f"{raw} m² de terreno"
                self.assertEqual(text_fragments(text), [text])
                self.assertEqual(clean_text(text), text)
                self.assertEqual(explicit_features([text], {})["land_m2"], expected)

    def test_separador_con_espacio_del_html(self):
        text = "Casa amplia. 2. 000 m² de Terreno"
        self.assertEqual(text_fragments(text), ["Casa amplia.", "2.000 m² de Terreno"])
        self.assertEqual(explicit_features(text_fragments(text), {})["land_m2"], 2000)

    def test_superficies_no_positivas_o_ambiguas(self):
        for raw in ("0", "000", "-2", "0,00", "2.00.0", "1,2.3", "100 a 200"):
            with self.subTest(raw=raw):
                self.assertIsNone(positive_area(raw))
                self.assertIsNone(explicit_features([f"{raw} m² de terreno"], {})["land_m2"])
        self.assertIsNone(explicit_features(["200 m² de terreno", "300 m² de terreno"], {})["land_m2"])
        self.assertIsNone(explicit_features(["Proyecto en un terreno de 14.400 m2"], {})["land_m2"])

    def test_texto_con_contacto_y_superficie(self):
        self.assertEqual(clean_text("Contacto: 0999999999; 2.000 m² de terreno"), "2.000 m² de terreno")


class CatalogoTest(unittest.TestCase):
    def test_ubicaciones_anidadas(self):
        self.assertEqual(
            catalog_matches(["Ubicada en un barrio, San Pedro de Taboada"], PARISHES, "parroquia"),
            {"San Pedro de Taboada"},
        )
        self.assertEqual(
            catalog_matches(["Dentro de la urbanización La Colina"], SECTORS, "sector"),
            {"La Colina"},
        )
        self.assertFalse(catalog_matches(["Cerca de la urbanización La Colina"], SECTORS, "sector"))

    def test_inventario_piloto_conserva_las_dos_primeras_paginas(self):
        self.assertEqual([page for page, _ in input_paths(2)], [1, 2])


class PaginacionTest(unittest.TestCase):
    def write_page(self, folder, page, total, *, name=None, current=None):
        paging = {
            "total": total, "limit": 30, "totalPages": (total + 29) // 30,
            "currentPage": page if current is None else current,
        }
        state = json.dumps({"listStore": {"paging": paging}})
        suffix = "" if page == 1 else f" - Pagina {page}"
        path = folder / (name or f"Busqueda{suffix} - Plusvalía.html")
        path.write_text(
            f'<script id="preloadedData">window.__PRELOADED_STATE__ = {state};</script>',
            encoding="utf-8",
        )

    def test_inventarios_completos(self):
        for total, count in ((15, 1), (261, 9), (304, 11)):
            with self.subTest(count=count), TemporaryDirectory() as directory:
                folder = Path(directory)
                for page in range(count, 0, -1):
                    self.write_page(folder, page, total)
                self.assertEqual([page for page, _ in input_paths(None, folder)], list(range(1, count + 1)))

    def test_inventario_vacio_de_una_pagina(self):
        with TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "No hay HTML"):
                input_paths(None, Path(directory))

    def test_paginas_intermedias_y_finales_faltantes(self):
        for total, count in ((261, 9), (304, 11)):
            for missing in (1, 4, count):
                with self.subTest(count=count, missing=missing), TemporaryDirectory() as directory:
                    folder = Path(directory)
                    for page in range(1, count + 1):
                        if page != missing:
                            self.write_page(folder, page, total)
                    with self.assertRaisesRegex(ValueError, rf"faltantes: \[{missing}\]"):
                        input_paths(None, folder)

    def test_pagina_repetida(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            self.write_page(folder, 1, 15)
            self.write_page(folder, 1, 15, name="Otra copia - Pagina 1 - Plusvalía.html")
            with self.assertRaisesRegex(ValueError, "más de un HTML"):
                input_paths(None, folder)

    def test_pagina_interna_distinta_del_nombre(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            self.write_page(folder, 1, 31)
            self.write_page(folder, 2, 31, current=1)
            with self.assertRaisesRegex(ValueError, "paginación interna no coinciden"):
                input_paths(None, folder)
