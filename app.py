"""Demostración local del modelo inmobiliario RF E00 log1p."""
from pathlib import Path
import joblib
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
MODEL_PATH = ROOT / "data" / "interim" / "fase_4b_2" / "modelo_rf_e00_log1p_streamlit.joblib"

@st.cache_resource
def load_artifact():
    if not MODEL_PATH.is_file():
        raise FileNotFoundError(f"No existe el modelo exportado: {MODEL_PATH}")
    return joblib.load(MODEL_PATH)

def categorical_options(artifact, column):
    pipeline = artifact["pipeline"].regressor_
    transformer = pipeline.named_steps["preprocesamiento"].named_transformers_["categoricas"]
    categories = transformer.named_steps["onehot"].categories_
    numeric = {"construction_m2", "land_m2", "total_m2", "bedrooms", "bathrooms", "half_bathrooms", "parking", "age_years", "hoa_fee_usd", "floors"}
    categorical_columns = [name for name in artifact["features"] if name not in numeric]
    values = list(categories[categorical_columns.index(column)].astype(str))
    return values if "Desconocido" in values else values + ["Desconocido"]

def optional_number(label, *, minimum=0.0, integer=False, help_text=None):
    unknown = st.checkbox(f"{label}: desconocido", value=False, key=f"unknown_{label}", help=help_text)
    if unknown:
        return None
    if integer:
        return st.number_input(label, min_value=int(minimum), value=int(minimum), step=1, key=f"value_{label}")
    return st.number_input(label, min_value=float(minimum), value=float(minimum), step=1.0, key=f"value_{label}")

st.set_page_config(page_title="Predicción inmobiliaria | Valle de Los Chillos", page_icon="🏠")
st.title("Predicción de precio de oferta inmobiliaria")
st.caption("Demostración local — casas del Valle de Los Chillos")

try:
    artifact = load_artifact()
except Exception as exc:
    st.error(str(exc))
    st.stop()

st.info("La estimación utiliza exclusivamente características físicas y descriptivas E00. No incorpora sectores geográficos pendientes de autorización.")

with st.form("formulario_prediccion"):
    st.subheader("Características de la casa")
    col1, col2 = st.columns(2)
    with col1:
        construction_m2 = optional_number("Construcción (m²)", help_text="Superficie de construcción publicada.")
        land_m2 = optional_number("Terreno (m²)")
        total_m2 = optional_number("Superficie total (m²)")
        bedrooms = optional_number("Habitaciones", minimum=0, integer=True)
        bathrooms = optional_number("Baños", minimum=0, integer=True)
        half_bathrooms = optional_number("Medios baños", minimum=0, integer=True)
        parking = optional_number("Estacionamientos", minimum=0, integer=True)
    with col2:
        age_years = optional_number("Antigüedad (años)", minimum=0, integer=True)
        hoa_fee_usd = optional_number("Alícuota (USD)", minimum=0.0)
        floors = optional_number("Plantas", minimum=0, integer=True)
        property_condition = st.selectbox("Estado de la propiedad", categorical_options(artifact, "property_condition"))
        private_community = st.selectbox("Urbanización privada", categorical_options(artifact, "private_community"))
        security = st.selectbox("Seguridad", categorical_options(artifact, "security"))
        garden = st.selectbox("Jardín", categorical_options(artifact, "garden"))
    submitted = st.form_submit_button("Estimar precio")

if submitted:
    values = {"construction_m2": construction_m2, "land_m2": land_m2, "total_m2": total_m2, "bedrooms": bedrooms, "bathrooms": bathrooms, "half_bathrooms": half_bathrooms, "parking": parking, "age_years": age_years, "hoa_fee_usd": hoa_fee_usd, "floors": floors, "property_condition": property_condition, "private_community": private_community, "security": security, "garden": garden}
    numeric_values = ["construction_m2", "land_m2", "total_m2", "bedrooms", "bathrooms", "half_bathrooms", "parking", "age_years", "hoa_fee_usd", "floors"]
    invalid = [name for name in numeric_values if values[name] is not None and values[name] < 0]
    if invalid:
        st.error(f"Valores no válidos: {', '.join(invalid)}")
    else:
        row = pd.DataFrame([values], columns=artifact["features"])
        prediction = float(artifact["pipeline"].predict(row)[0])
        st.success(f"Precio estimado de oferta: **USD {prediction:,.0f}**")
        st.caption("La transformación logarítmica se invierte una sola vez dentro del pipeline persistido.")

st.divider()
st.subheader("Modelo y referencia académica")
st.write("Random Forest E00 con transformación log1p, ajustado sobre 1.115 casas de Training.")
st.write("MAE CV: USD 49.514 · MAE Test: USD 54.686 · R² Test: 0,352 · MdAPE Test: 17,04 %")
st.warning("La predicción es una estimación de precio de oferta. No es un avalúo profesional ni garantiza un precio efectivo de compraventa. El modelo no proporciona intervalos de confianza.")
