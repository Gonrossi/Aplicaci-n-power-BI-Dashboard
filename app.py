"""
CSV Dashboard: subís cualquier CSV y genera un dashboard interactivo.

Fase 1: carga y resumen · Fase 2: tipos y filtros · Fase 3: KPIs y gráficos
Fase 4: exportación y layout final.

Ejecutar con:  streamlit run app.py
"""
from pathlib import Path

import pandas as pd
import streamlit as st

from utils.columnas import clasificar_columnas, convertir_fechas
from utils.exportar import FORMATOS, a_csv, resumen_columnas
from utils.filtros import filtros_sidebar
from utils.graficos import (AGREGACIONES, barras_categoria, formato_numero, grafico_cruce,
                            histograma, linea_temporal, sugerir_promedios, tarjetas_kpi)

EJEMPLO = Path(__file__).parent / "data" / "ventas_ejemplo.csv"

st.set_page_config(page_title="CSV Dashboard", page_icon="📊", layout="wide")


@st.cache_data
def cargar_csv(contenido: bytes) -> pd.DataFrame:
    """Lee el CSV probando separadores y encodings comunes (el paso 'Origen' de Power Query).

    Recibe los bytes del archivo: así la caché sirve igual para un archivo subido
    que para el de ejemplo.
    """
    import io
    for encoding in ("utf-8", "latin-1"):
        try:
            df = pd.read_csv(io.BytesIO(contenido), sep=None, engine="python", encoding=encoding)
            return convertir_fechas(df)  # detecta columnas de fecha (Fase 2)
        except UnicodeDecodeError:
            continue
    raise ValueError("No se pudo leer el archivo. ¿Es un CSV válido?")


# ================================================================ Carga del archivo
with st.sidebar:
    st.title("📊 CSV Dashboard")
    archivo = st.file_uploader("Subí un archivo CSV", type=["csv"])
    usar_ejemplo = st.toggle("Usar datos de ejemplo", value=archivo is None,
                             help="500 ventas ficticias para probar la app sin tener un CSV.")

if archivo is not None and not usar_ejemplo:
    contenido, nombre = archivo.getvalue(), archivo.name
elif usar_ejemplo:
    contenido, nombre = EJEMPLO.read_bytes(), EJEMPLO.name
else:
    st.title("📊 CSV Dashboard")
    st.info("👈 Subí un CSV en la barra lateral, o activá **Usar datos de ejemplo**.")
    st.stop()

try:
    df = cargar_csv(contenido)
except Exception as error:
    st.error(f"Error al leer el archivo: {error}")
    st.stop()

tipos = clasificar_columnas(df)
df_filtrado = filtros_sidebar(df, tipos)

# ================================================================ Encabezado
st.title("📊 CSV Dashboard")
st.caption(f"Archivo: **{nombre}**")

c1, c2, c3, c4 = st.columns(4)
c1.metric("Registros", formato_numero(len(df_filtrado)),
          delta=f"{formato_numero(len(df_filtrado) - len(df))} por filtros" if len(df_filtrado) < len(df) else None)
c2.metric("Columnas", df.shape[1])
c3.metric("Valores nulos", formato_numero(int(df_filtrado.isna().sum().sum())))
c4.metric("% del total", f"{len(df_filtrado) / len(df):.0%}".replace(".", ","))

if df_filtrado.empty:
    st.warning("Ningún registro cumple los filtros. Probá ampliarlos en la barra lateral.")
    st.stop()

tab_dash, tab_cruce, tab_datos, tab_export = st.tabs(
    ["📈 Dashboard", "🔀 Cruzar columnas", "🗂️ Datos", "⬇️ Exportar"])

# ================================================================ Dashboard
with tab_dash:
    with st.expander("⚙️ Configurar KPIs"):
        kpis = st.multiselect("Columnas a mostrar como KPI", tipos["numericas"],
                              default=tipos["numericas"][:8], key="kpis")
        como_promedio = st.multiselect(
            "Mostrar como promedio en vez de total", kpis,
            default=[c for c in sugerir_promedios(df, tipos["numericas"]) if c in kpis],
            help="Para columnas donde sumar no tiene sentido, como puntajes o porcentajes.",
            key="kpis_promedio")
    tarjetas_kpi(df_filtrado, kpis, como_promedio)

    izquierda, derecha = st.columns(2)
    with izquierda:
        if tipos["categoricas"]:
            with st.container(border=True):
                cat = st.selectbox("Registros por categoría", tipos["categoricas"], key="graf_cat")
                barras_categoria(df_filtrado, cat)
    with derecha:
        if tipos["numericas"]:
            with st.container(border=True):
                num = st.selectbox("Distribución de", tipos["numericas"], key="graf_hist")
                histograma(df_filtrado, num)

    if tipos["fechas"]:
        with st.container(border=True):
            c_fecha, c_valor, c_agg = st.columns([2, 2, 1])
            fecha = c_fecha.selectbox("Evolución en el tiempo por", tipos["fechas"], key="graf_fecha")
            valor = c_valor.selectbox("Valor", ["(cantidad de registros)"] + tipos["numericas"], key="graf_valor")
            agg = c_agg.selectbox("Cálculo", ["Suma", "Promedio"], key="graf_agg",
                                  disabled=valor == "(cantidad de registros)")
            linea_temporal(df_filtrado, fecha, None if valor.startswith("(") else valor, AGREGACIONES[agg])

# ================================================================ Cruce de columnas
with tab_cruce:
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

# ================================================================ Datos
with tab_datos:
    izquierda, derecha = st.columns([3, 2])
    with izquierda:
        st.subheader("Vista previa")
        n_filas = st.slider("Filas a mostrar", min_value=5, max_value=100, value=10, step=5)
        st.dataframe(df_filtrado.head(n_filas), width="stretch", hide_index=True)
    with derecha:
        st.subheader("Tipos detectados")
        for titulo, clave in [("🔢 Numéricas", "numericas"), ("🏷️ Categóricas", "categoricas"),
                              ("📅 Fechas", "fechas"), ("📝 Otras (sin filtro)", "otras")]:
            st.markdown(f"**{titulo}:** " + (", ".join(f"`{c}`" for c in tipos[clave]) or "—"))
    st.subheader("Resumen por columna")
    resumen = resumen_columnas(df_filtrado, tipos)
    st.dataframe(resumen, width="stretch", hide_index=True)

# ================================================================ Exportar
with tab_export:
    st.write("Descargá los datos con los filtros que tengas aplicados en la barra lateral.")
    formato = st.radio("Formato", list(FORMATOS), horizontal=True,
                       help="Si lo vas a abrir con Excel en español, usá el separador ;")
    base = Path(nombre).stem
    izquierda, derecha = st.columns(2)
    with izquierda, st.container(border=True):
        st.markdown(f"**Datos filtrados**  \n{formato_numero(len(df_filtrado))} registros × {df.shape[1]} columnas")
        st.download_button("⬇️ Descargar datos filtrados", a_csv(df_filtrado, formato),
                           file_name=f"{base}_filtrado.csv", mime="text/csv", width="stretch")
    with derecha, st.container(border=True):
        st.markdown(f"**Resumen por columna**  \nTipo, nulos, distintos, suma, promedio, mín y máx")
        st.download_button("⬇️ Descargar resumen", a_csv(resumen, formato),
                           file_name=f"{base}_resumen.csv", mime="text/csv", width="stretch")
