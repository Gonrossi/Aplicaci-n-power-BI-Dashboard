"""
CSV Dashboard - Fase 1 (carga y resumen) + Fase 2 (tipos y filtros) + Fase 3 (dashboard).
Ejecutar con:  streamlit run app.py
"""
import pandas as pd
import streamlit as st

from utils.columnas import clasificar_columnas, convertir_fechas
from utils.filtros import filtros_sidebar
from utils.graficos import (AGREGACIONES, barras_categoria, grafico_cruce, histograma,
                            linea_temporal, tarjetas_kpi)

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

# ---- Fase 3: KPIs ----
st.subheader("KPIs")
tarjetas_kpi(df_filtrado, tipos["numericas"])

# ---- Fase 3: gráficos automáticos ----
st.subheader("Gráficos automáticos")
izquierda, derecha = st.columns(2)

with izquierda:
    if tipos["categoricas"]:
        cat = st.selectbox("Registros por categoría", tipos["categoricas"], key="graf_cat")
        barras_categoria(df_filtrado, cat)

with derecha:
    if tipos["numericas"]:
        num = st.selectbox("Distribución de", tipos["numericas"], key="graf_hist")
        histograma(df_filtrado, num)

if tipos["fechas"]:
    c_fecha, c_valor, c_agg = st.columns([2, 2, 1])
    fecha = c_fecha.selectbox("Evolución en el tiempo por", tipos["fechas"], key="graf_fecha")
    valor = c_valor.selectbox("Valor", ["(cantidad de registros)"] + tipos["numericas"], key="graf_valor")
    agg = c_agg.radio("Cálculo", ["Suma", "Promedio"], horizontal=True, key="graf_agg",
                      disabled=valor == "(cantidad de registros)")
    linea_temporal(df_filtrado, fecha, None if valor.startswith("(") else valor, AGREGACIONES[agg])

# ---- Fase 3: cruce de dos columnas ----
st.subheader("Cruzá dos columnas")
graficables = tipos["categoricas"] + tipos["fechas"] + tipos["numericas"]
if len(graficables) >= 2:
    c_x, c_y, c_agg2 = st.columns([2, 2, 1])
    eje_x = c_x.selectbox("Columna 1", graficables, index=0, key="cruce_x")
    opciones_y = [c for c in graficables if c != eje_x]
    # Por defecto proponemos categoría × primer número (ej. región × cantidad)
    sugerida = next((c for c in tipos["numericas"] if c != eje_x), opciones_y[0])
    eje_y = c_y.selectbox("Columna 2", opciones_y, index=opciones_y.index(sugerida), key="cruce_y")
    agg2 = c_agg2.selectbox("Cálculo", list(AGREGACIONES), key="cruce_agg")
    grafico_cruce(df_filtrado, eje_x, eje_y, tipos, AGREGACIONES[agg2])
else:
    st.info("Se necesitan al menos dos columnas numéricas, categóricas o de fecha para cruzar.")

st.divider()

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
