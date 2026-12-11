from pathlib import Path

from streamlit.testing.v1 import AppTest


APP_PATH = Path(__file__).parents[1] / "app.py"


def test_app_initializes_and_exposes_all_e00_fields():
    app = AppTest.from_file(APP_PATH).run()

    assert not app.exception
    assert len(app.number_input) == 10
    assert len(app.selectbox) == 4
    assert len(app.checkbox) == 10
    assert len(app.form_submit_button) == 1


def test_app_predicts_with_complete_form():
    app = AppTest.from_file(APP_PATH).run()
    values = [180, 250, 250, 3, 2, 0, 2, 10, 0, 2]
    for widget, value in zip(app.number_input, values):
        widget.set_value(value)
    app.form_submit_button[0].click().run()

    assert not app.exception
    assert len(app.success) == 1
    assert "USD" in app.success[0].value


def test_app_predicts_with_unknown_values():
    app = AppTest.from_file(APP_PATH).run()
    app.checkbox[1].set_value(True)
    app.checkbox[8].set_value(True)
    app.selectbox[0].set_value("Desconocido")
    app.selectbox[3].set_value("Desconocido")
    app.form_submit_button[0].click().run()

    assert not app.exception
    assert len(app.success) == 1
