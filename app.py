"""
CSV Dashboard - Fase 1: carga de archivo, vista previa y resumen básico.
Ejecutar con:  streamlit run app.py
"""
import pandas as pd
import streamlit as st

# Configuración general de la página (título de la pestaña y ancho completo)
st.set_page_config(page_title="CSV Dashboard", page_icon="📊", layout="wide")

st.title("📊 CSV Dashboard")
st.write("Subí un archivo CSV y te muestro una vista previa y un resumen de los datos.")


@st.cache_data
def cargar_csv(archivo) -> pd.DataFrame:
    """Lee el CSV probando separadores y encodings comunes.

    Equivale al paso 'Origen' de Power Query: detecta el delimitador
    automáticamente (coma, punto y coma, tab) y prueba UTF-8 y Latin-1,
    que es lo típico en archivos exportados desde Excel en español.
    """
    for encoding in ("utf-8", "latin-1"):
        try:
            archivo.seek(0)  # volver al inicio del archivo antes de cada intento
            return pd.read_csv(archivo, sep=None, engine="python", encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("No se pudo leer el archivo. ¿Es un CSV válido?")


archivo = st.file_uploader("Elegí un archivo CSV", type=["csv"])

if archivo is None:
    st.info("👆 Esperando un archivo. Podés probar con data/ventas_ejemplo.csv")
    st.stop()  # corta la ejecución acá hasta que haya archivo

try:
    df = cargar_csv(archivo)
except Exception as error:
    st.error(f"Error al leer el archivo: {error}")
    st.stop()

# ---- Resumen básico (las "tarjetas" de arriba) ----
st.subheader("Resumen")
col1, col2, col3 = st.columns(3)
col1.metric("Registros", f"{len(df):,}")                      # = COUNTROWS(Tabla)
col2.metric("Columnas", df.shape[1])
col3.metric("Valores nulos", f"{int(df.isna().sum().sum()):,}")  # = suma de BLANK() en todas las columnas

# ---- Vista previa ----
st.subheader("Vista previa")
n_filas = st.slider("Filas a mostrar", min_value=5, max_value=100, value=10, step=5)
st.dataframe(df.head(n_filas), width="stretch")

# ---- Detalle por columna (como el "Perfil de columna" de Power Query) ----
st.subheader("Detalle por columna")
detalle = pd.DataFrame({
    "Tipo detectado": df.dtypes.astype(str),
    "Nulos": df.isna().sum(),
    "% Nulos": (df.isna().mean() * 100).round(1),
    "Valores distintos": df.nunique(),
})
st.dataframe(detalle, width="stretch")
