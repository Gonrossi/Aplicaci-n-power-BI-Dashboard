"""
CSV Dashboard - Fase 1 (carga y resumen) + Fase 2 (tipos de columna y filtros).
Ejecutar con:  streamlit run app.py
"""
import pandas as pd
import streamlit as st

from utils.columnas import clasificar_columnas, convertir_fechas
from utils.filtros import filtros_sidebar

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
            df = pd.read_csv(archivo, sep=None, engine="python", encoding=encoding)
            return convertir_fechas(df)  # Fase 2: detecta columnas de fecha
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

# ---- Fase 2: clasificación de columnas y filtros ----
tipos = clasificar_columnas(df)
df_filtrado = filtros_sidebar(df, tipos)

with st.expander("🧠 Tipos de columna detectados", expanded=True):
    c1, c2, c3, c4 = st.columns(4)
    c1.markdown("**🔢 Numéricas**\n\n" + ("\n".join(f"- {c}" for c in tipos["numericas"]) or "—"))
    c2.markdown("**🏷️ Categóricas**\n\n" + ("\n".join(f"- {c}" for c in tipos["categoricas"]) or "—"))
    c3.markdown("**📅 Fechas**\n\n" + ("\n".join(f"- {c}" for c in tipos["fechas"]) or "—"))
    c4.markdown("**📝 Otras (sin filtro)**\n\n" + ("\n".join(f"- {c}" for c in tipos["otras"]) or "—"))

# ---- Resumen básico (las "tarjetas" de arriba), ahora sobre los datos filtrados ----
st.subheader("Resumen")
col1, col2, col3 = st.columns(3)
col1.metric(
    "Registros", f"{len(df_filtrado):,}",
    delta=f"{len(df_filtrado) - len(df):,} por filtros" if len(df_filtrado) < len(df) else None,
)                                                                       # = COUNTROWS(Tabla) con filtros aplicados
col2.metric("Columnas", df.shape[1])
col3.metric("Valores nulos", f"{int(df_filtrado.isna().sum().sum()):,}")  # = suma de BLANK() en todas las columnas

if df_filtrado.empty:
    st.warning("Ningún registro cumple los filtros. Probá ampliarlos en la barra lateral.")
    st.stop()

# ---- Vista previa ----
st.subheader("Vista previa")
n_filas = st.slider("Filas a mostrar", min_value=5, max_value=100, value=10, step=5)
st.dataframe(df_filtrado.head(n_filas), width="stretch")

# ---- Detalle por columna (como el "Perfil de columna" de Power Query) ----
st.subheader("Detalle por columna")
detalle = pd.DataFrame({
    "Tipo detectado": df_filtrado.dtypes.astype(str),
    "Nulos": df_filtrado.isna().sum(),
    "% Nulos": (df_filtrado.isna().mean() * 100).round(1),
    "Valores distintos": df_filtrado.nunique(),
})
st.dataframe(detalle, width="stretch")
