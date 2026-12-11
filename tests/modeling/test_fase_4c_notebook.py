"""Pruebas estructurales del flujo V2 centralizado en el notebook."""

import json
import ast
from pathlib import Path


ROOT = Path(__file__).parents[2]
NOTEBOOK = ROOT / "notebooks" / "proyecto_ml.ipynb"


def _v2_cells():
    notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    return notebook["cells"][50:]


def test_notebook_v2_cells_are_valid_python_or_markdown():
    for cell in _v2_cells():
        if cell["cell_type"] == "code":
            ast.parse("".join(cell["source"]))


def test_notebook_contains_frozen_partition_and_no_test_evaluation():
    source = "\n".join("".join(c["source"]) for c in _v2_cells())
    assert "particion_casas_v2.json" in source
    assert "folds_training_v2.csv" in source
    assert "test_v2" in source
    assert "RF_LINEAR_V2" in source
    assert "MLP_CONFIG_V2" in source


def test_notebook_keeps_geographic_experiments_blocked():
    source = "\n".join("".join(c["source"]) for c in _v2_cells())
    assert "E1–E4 permanecen bloqueadas" in source
    assert "no evalúa test" in source.lower()
