"""
CSV Dashboard: subís cualquier CSV (o Excel) y genera un dashboard interactivo.

Fase 1: carga y resumen · Fase 2: tipos y filtros · Fase 3: KPIs y gráficos
Fase 4: exportación y layout · Fase 5: auditoría, calidad de datos, hallazgos y rediseño.

Ejecutar con:  streamlit run app.py
"""
import hashlib
from pathlib import Path

import pandas as pd
import streamlit as st

from utils import calidad, hallazgos
from utils.carga import EXTENSIONES, ErrorDeCarga, leer_archivo
from utils.columnas import COLOR_TIPO, ICONO_TIPO, NOMBRE_TIPO, clasificar_columnas, tipo_de
from utils.exportar import FORMATOS, a_csv, a_excel, resumen_columnas
from utils.filtros import filtros_sidebar
from utils.graficos import (AGREGACIONES, SIN_VALOR, barras_categoria, formato_numero, formato_pct,
                            grafico_cruce, histograma, linea_temporal, mapa_correlaciones, ordenar_cruce,
                            sugerir_promedios, tarjetas_kpi, tipos_de_grafico)
from utils.hallazgos import md

RAIZ = Path(__file__).parent
EJEMPLO = RAIZ / "data" / "ventas_ejemplo.csv"

st.set_page_config(page_title="CSV Dashboard", page_icon=":material/insights:", layout="wide")

# Un poco de CSS solo para lo que el tema no cubre: el encabezado con degradé.
# Es contenido fijo (nunca datos del usuario), por eso es seguro usar HTML.
st.html("""
<style>
.hero {background: linear-gradient(120deg, #4f46e5 0%, #7c3aed 55%, #db2777 100%);
       border-radius: 1.25rem; padding: 2.2rem 2.4rem; color: #fff; margin-bottom: .5rem;
       box-shadow: 0 18px 40px -18px rgba(79,70,229,.55);}
.hero h1 {color: #fff; margin: 0 0 .35rem 0; font-size: 2.3rem; line-height: 1.15;}
.hero p {color: rgba(255,255,255,.88); margin: 0; font-size: 1.05rem; max-width: 46rem;}
.hero .chip {display: inline-block; background: rgba(255,255,255,.18); border: 1px solid rgba(255,255,255,.28);
             padding: .2rem .7rem; border-radius: 999px; font-size: .8rem; margin-bottom: .9rem;}
.paso {font-size: 2rem; line-height: 1;}
[data-testid="stMetric"] {transition: transform .15s ease, box-shadow .15s ease;}
[data-testid="stMetric"]:hover {transform: translateY(-2px); box-shadow: 0 10px 24px -14px rgba(79,70,229,.45);}
</style>
""")


@st.cache_data(show_spinner="Leyendo el archivo…", max_entries=5)
def cargar(contenido: bytes, nombre: str):
    """Lee y limpia el archivo. La caché evita releerlo en cada clic (como el modo Importar de Power BI)."""
    return leer_archivo(contenido, nombre)


@st.cache_data(show_spinner=False, max_entries=5)
def preparar(contenido: bytes, nombre: str):
    """Clasifica columnas y analiza calidad del archivo completo (una sola vez por archivo)."""
    df = cargar(contenido, nombre).df
    tipos = clasificar_columnas(df)
    return tipos, calidad.analizar(df, tipos)


def elegir_principal(datos: pd.DataFrame, columnas: list[str]) -> str | None:
    """La medida "estrella" para hallazgos y gráficos: un nombre típico (total, importe, ventas…)
    o, si no hay, la de mayor suma."""
    for palabra in ("total", "importe", "monto", "venta", "ingreso", "facturac", "revenue", "amount", "sales"):
        for col in columnas:
            if palabra in col.lower():
                return col
    return max(columnas, key=lambda c: abs(datos[c].sum()), default=None)


def usar_ejemplo():
    st.session_state.usar_ejemplo = True


# ================================================================ Barra lateral: carga
with st.sidebar:
    st.markdown("## :material/insights: CSV Dashboard")
    archivo = st.file_uploader("Subí tu archivo", type=EXTENSIONES,
                               help="CSV con cualquier separador (, ; tab |), Excel o Parquet.")
    st.toggle("Usar datos de ejemplo", key="usar_ejemplo",
              help="500 ventas ficticias para probar la app sin tener un archivo.")

if archivo is not None and not st.session_state.usar_ejemplo:
    contenido, nombre = archivo.getvalue(), archivo.name
elif st.session_state.usar_ejemplo:
    contenido, nombre = EJEMPLO.read_bytes(), EJEMPLO.name
else:
    # ============================================================ Pantalla de bienvenida
    st.html("""
    <div class="hero">
      <span class="chip">Streamlit · Pandas · Plotly</span>
      <h1>Tu dashboard, a partir de cualquier CSV</h1>
      <p>Subí un archivo y en segundos tenés KPIs, gráficos interactivos, filtros, hallazgos automáticos
         y un control de calidad de datos. Sin Power BI, sin DAX, sin configurar nada.</p>
    </div>
    """)
    st.space("small")
    pasos = [(":material/upload_file:", "1. Subí", "CSV, Excel o Parquet. Detecta solo el separador, "
              "el encoding, los números con coma y las fechas."),
             (":material/auto_awesome:", "2. Explorá", "KPIs con tendencia, gráficos que se arman solos, "
              "cruces entre columnas y hallazgos en lenguaje natural."),
             (":material/download:", "3. Exportá", "Descargá los datos filtrados y el resumen en Excel o CSV, "
              "listos para seguir trabajando.")]
    for col, (icono, titulo, texto) in zip(st.columns(3), pasos):
        with col.container(border=True, height="stretch"):
            st.markdown(f"### {icono} {titulo}")
            st.caption(texto)
    st.space("small")
    _, centro, _ = st.columns([1, 2, 1])
    centro.button("Probar con datos de ejemplo", icon=":material/rocket_launch:", type="primary",
                  width="stretch", on_click=usar_ejemplo)
    centro.caption("o subí tu propio archivo desde la barra lateral :material/arrow_back:",
                   text_alignment="center")
    st.stop()

try:
    resultado = cargar(contenido, nombre)
except ErrorDeCarga as error:
    st.error(str(error), icon=":material/error:")
    st.stop()
except Exception as error:  # red de seguridad: nunca mostrar un traceback al usuario
    st.error(f"Algo salió mal al leer el archivo ({type(error).__name__}).", icon=":material/error:")
    st.stop()

df = resultado.df
tipos, (puntaje, alertas) = preparar(contenido, nombre)
prefijo = hashlib.md5(contenido).hexdigest()[:8] + "_"  # estado de widgets propio de cada archivo
df_filtrado, filtros_activos = filtros_sidebar(df, tipos, prefijo)

for aviso in resultado.avisos:
    st.toast(aviso, icon=":material/info:")

# ================================================================ Encabezado
titulo, insignias = st.columns([3, 2], vertical_alignment="bottom")
with titulo:
    st.title("Dashboard")
    st.caption(f":material/description: {md(nombre)}")
with insignias, st.container(horizontal=True, horizontal_alignment="right"):
    st.badge(f"{formato_numero(len(df))} filas", icon=":material/table_rows:", color="gray")
    st.badge(f"{df.shape[1]} columnas", icon=":material/view_column:", color="gray")
    if filtros_activos:
        st.badge(f"{filtros_activos} filtro{'s' if filtros_activos > 1 else ''}", icon=":material/filter_alt:",
                 color="primary")

c1, c2, c3, c4 = st.columns(4)
c1.metric("Registros", formato_numero(len(df_filtrado)), border=True, height="stretch",
          delta=f"-{formato_numero(len(df) - len(df_filtrado))} por filtros" if len(df_filtrado) < len(df) else None,
          delta_color="off")
c2.metric("% del total", formato_pct(len(df_filtrado) / len(df)), border=True, height="stretch")
c3.metric("Valores vacíos", formato_numero(int(df_filtrado.isna().sum().sum())), border=True, height="stretch",
          help="Cantidad de celdas sin dato en los registros filtrados.")
c4.metric("Calidad de datos", f"{puntaje}/100", border=True, height="stretch",
          delta="Buena" if puntaje >= 85 else "Regular" if puntaje >= 65 else "Baja",
          delta_color="normal" if puntaje >= 85 else "off" if puntaje >= 65 else "inverse",
          delta_arrow="off", help="Mirá el detalle en la pestaña Calidad.")

if df_filtrado.empty:
    st.warning("Ningún registro cumple los filtros. Probá ampliarlos o tocá **Limpiar filtros**.",
               icon=":material/filter_alt_off:")
    st.stop()

tab_resumen, tab_cruce, tab_calidad, tab_datos, tab_export = st.tabs([
    ":material/dashboard: Resumen", ":material/compare_arrows: Cruzar columnas",
    ":material/verified: Calidad", ":material/table_view: Datos", ":material/download: Exportar"])

col_fecha = tipos["fechas"][0] if tipos["fechas"] else None

# ================================================================ Resumen
with tab_resumen:
    with st.expander("Configurar KPIs", icon=":material/tune:"):
        kpis = st.multiselect("Columnas a mostrar como KPI", tipos["numericas"],
                              default=tipos["numericas"][:8], key=f"{prefijo}kpis")
        como_promedio = st.multiselect(
            "Mostrar como promedio en vez de total", kpis,
            default=[c for c in sugerir_promedios(df, tipos["numericas"]) if c in kpis],
            help="Para columnas donde sumar no tiene sentido, como puntajes, precios o porcentajes.",
            key=f"{prefijo}kpis_promedio")

    # Hallazgos automáticos sobre la primera columna que se suma.
    principal = elegir_principal(df_filtrado, [c for c in kpis if c not in como_promedio]) or (kpis[0] if kpis else None)
    try:
        lista = hallazgos.generar(df_filtrado, tipos, principal, promedio=principal in como_promedio)
    except Exception:  # los hallazgos son un extra: si una regla falla con datos raros, no frenan la app
        lista = []
    if lista:
        with st.container(border=True):
            st.markdown("##### :material/auto_awesome: Hallazgos principales")
            for icono, frase in lista:
                st.markdown(f"{icono} {frase}")

    tarjetas_kpi(df_filtrado, kpis, como_promedio, col_fecha)

    if col_fecha:
        with st.container(border=True):
            st.markdown("##### :material/show_chart: Evolución en el tiempo")
            c_fecha, c_valor, c_agg = st.columns([2, 2, 1])
            fecha = c_fecha.selectbox("Fecha", tipos["fechas"], key=f"{prefijo}graf_fecha")
            valor = c_valor.selectbox("Valor", [SIN_VALOR] + tipos["numericas"], key=f"{prefijo}graf_valor",
                                      index=1 + tipos["numericas"].index(principal) if principal else 0)
            agg = c_agg.selectbox("Cálculo", ["Suma", "Promedio"], key=f"{prefijo}graf_agg", disabled=valor == SIN_VALOR)
            linea_temporal(df_filtrado, fecha, None if valor == SIN_VALOR else valor, AGREGACIONES[agg])

    izquierda, derecha = st.columns(2)
    with izquierda:
        if tipos["categoricas"]:
            with st.container(border=True, height="stretch"):
                st.markdown("##### :material/bar_chart: Ranking por categoría")
                c_cat, c_med = st.columns(2)
                cat = c_cat.selectbox("Categoría", tipos["categoricas"], key=f"{prefijo}graf_cat")
                medida = c_med.selectbox("Medida", [SIN_VALOR] + tipos["numericas"], key=f"{prefijo}graf_cat_valor",
                                         index=1 + tipos["numericas"].index(principal) if principal else 0)
                c_top, c_agg_cat = st.columns([3, 2], vertical_alignment="bottom")
                top = c_top.segmented_control("Mostrar", [5, 10, 20], default=10, key=f"{prefijo}graf_top",
                                              format_func=lambda n: f"Top {n}", required=True)
                agg_cat = c_agg_cat.selectbox("Cálculo", ["Suma", "Promedio"], key=f"{prefijo}graf_cat_agg",
                                              disabled=medida == SIN_VALOR, label_visibility="collapsed")
                barras_categoria(df_filtrado, cat, medida, AGREGACIONES[agg_cat], top)
    with derecha:
        if tipos["numericas"]:
            with st.container(border=True, height="stretch"):
                st.markdown("##### :material/equalizer: Distribución")
                num = st.selectbox("Columna", tipos["numericas"], key=f"{prefijo}graf_hist")
                histograma(df_filtrado, num)

# ================================================================ Cruce de columnas
with tab_cruce:
    graficables = tipos["categoricas"] + tipos["fechas"] + tipos["numericas"]
    if len(graficables) >= 2:
        with st.container(border=True):
            st.markdown("##### :material/compare_arrows: Cruzá dos columnas")
            st.caption("Elegí dos columnas y la app elige sola el gráfico adecuado (como arrastrar dos campos "
                       "a un visual de Power BI).")
            c_x, c_y, c_agg2 = st.columns([2, 2, 1])
            eje_x = c_x.selectbox("Columna 1", graficables, index=0, key=f"{prefijo}cruce_x")
            opciones_y = [c for c in graficables if c != eje_x]
            # Por defecto proponemos categoría × primer número (ej. región × total)
            sugerida = next((c for c in tipos["numericas"] if c != eje_x), opciones_y[0])
            eje_y = c_y.selectbox("Columna 2", opciones_y, index=opciones_y.index(sugerida), key=f"{prefijo}cruce_y")
            _, _, tx, ty = ordenar_cruce(eje_x, eje_y, tipos)
            usa_agregacion = ty == "numericas" and tx in ("categoricas", "fechas")
            agg2 = c_agg2.selectbox("Cálculo", list(AGREGACIONES), key=f"{prefijo}cruce_agg", disabled=not usa_agregacion)
            tipo_grafico = st.pills("Tipo de gráfico", tipos_de_grafico(tx, ty), key=f"{prefijo}cruce_tipo_{tx}_{ty}",
                                    default=(tipos_de_grafico(tx, ty) or [None])[0])
            grafico_cruce(df_filtrado, eje_x, eje_y, tipos, AGREGACIONES[agg2], tipo_grafico)
    else:
        st.info("Se necesitan al menos dos columnas numéricas, categóricas o de fecha para cruzar.")

    if len(tipos["numericas"]) >= 2:
        with st.container(border=True):
            st.markdown("##### :material/hub: Mapa de correlaciones")
            st.caption("Qué tan relacionadas están las columnas numéricas entre sí: 1 = suben juntas, "
                       "-1 = una sube y la otra baja, 0 = sin relación.")
            par = mapa_correlaciones(df_filtrado, tipos["numericas"])
            if par:
                a, b, r = par
                st.caption(f"La relación más fuerte es entre **{md(a)}** y **{md(b)}** "
                           f"({formato_numero(r)}). Ojo: correlación no implica causalidad.")

# ================================================================ Calidad de datos
with tab_calidad:
    izquierda, derecha = st.columns([1, 2])
    with izquierda, st.container(border=True):
        st.markdown("##### :material/verified: Puntaje de calidad")
        st.markdown(f"# {puntaje}/100")
        st.progress(puntaje / 100)
        st.caption("60% completitud (celdas con dato), 20% filas sin duplicar y 20% columnas útiles. "
                   "Se calcula sobre el archivo completo, sin filtros.")
        nulos_pct = df.isna().mean().mean()
        st.markdown(f"- **Completitud:** {formato_pct(1 - nulos_pct, 1)}\n"
                    f"- **Filas duplicadas:** {formato_numero(int(df.duplicated().sum()))}\n"
                    f"- **Alertas:** {len(alertas)}")
    with derecha:
        if not alertas:
            st.success("No encontramos problemas en los datos. ¡Impecable!", icon=":material/check_circle:")
        estilos = {"error": (st.error, ":material/error:"), "aviso": (st.warning, ":material/warning:"),
                   "info": (st.info, ":material/info:")}
        for alerta in alertas[:20]:
            funcion, icono = estilos[alerta.nivel]
            funcion(f"**{alerta.titulo}.** {alerta.detalle}", icon=icono)
        if len(alertas) > 20:
            st.caption(f"Y {len(alertas) - 20} alertas más.")


# ================================================================ Datos
@st.dialog("Detalle de columna", width="large")
def detalle_columna(col: str):
    tipo = tipo_de(col, tipos)
    serie = df_filtrado[col]
    st.markdown(f"### {md(col)}")
    st.badge(NOMBRE_TIPO[tipo], icon=ICONO_TIPO[tipo], color=COLOR_TIPO[tipo])
    m1, m2, m3 = st.columns(3)
    m1.metric("Con dato", formato_numero(int(serie.notna().sum())), border=True)
    m2.metric("Vacíos", formato_numero(int(serie.isna().sum())), border=True)
    m3.metric("Distintos", formato_numero(int(serie.nunique())), border=True)
    if tipo == "numericas":
        m1.metric("Promedio", formato_numero(serie.mean()), border=True)
        m2.metric("Mediana", formato_numero(serie.median()), border=True)
        m3.metric("Desvío", formato_numero(serie.std()), border=True)
        histograma(df_filtrado, col)
    elif tipo == "fechas" and serie.notna().any():
        m1.metric("Desde", serie.min().strftime("%d/%m/%Y"), border=True)
        m2.metric("Hasta", serie.max().strftime("%d/%m/%Y"), border=True)
        linea_temporal(df_filtrado, col, None, key="detalle_linea")
    else:
        frecuentes = serie.astype(str).where(serie.notna(), "(vacío)").value_counts().head(10)
        st.dataframe(frecuentes.rename("Registros").rename_axis("Valor").reset_index(), hide_index=True,
                     width="stretch")


with tab_datos:
    with st.container(border=True):
        st.markdown("##### :material/category: Columnas detectadas")
        st.caption("Tocá una columna para ver su detalle.")
        with st.container(horizontal=True):
            for col in df.columns:
                tipo = tipo_de(col, tipos)
                if st.button(col, icon=ICONO_TIPO[tipo], key=f"{prefijo}det_{col}", type="tertiary",
                             help=NOMBRE_TIPO[tipo]):
                    detalle_columna(col)
        st.caption("  ".join(f"{ICONO_TIPO[t]} {NOMBRE_TIPO[t]}: {len(tipos[t])}" for t in tipos))

    with st.container(border=True):
        cabecera, control = st.columns([3, 1], vertical_alignment="bottom")
        cabecera.markdown("##### :material/table_view: Vista previa")
        n_filas = control.selectbox("Filas", [10, 50, 100, 500], key=f"{prefijo}n_filas")
        configuracion = {c: st.column_config.DateColumn(c, format="DD/MM/YYYY") for c in tipos["fechas"]}
        configuracion |= {c: st.column_config.NumberColumn(c, format="localized") for c in tipos["numericas"]}
        st.dataframe(df_filtrado.head(n_filas), width="stretch", hide_index=True, column_config=configuracion)

    with st.container(border=True):
        st.markdown("##### :material/summarize: Resumen por columna")
        resumen = resumen_columnas(df_filtrado, tipos)
        st.dataframe(resumen, width="stretch", hide_index=True, column_config={
            "pct_nulos": st.column_config.ProgressColumn("% nulos", format="%.1f%%", min_value=0, max_value=100),
        })

# ================================================================ Exportar
with tab_export:
    st.markdown("##### :material/download: Descargas")
    st.caption("Todo se descarga con los filtros que tengas aplicados en la barra lateral.")
    formato = st.segmented_control("Formato", list(FORMATOS), default=list(FORMATOS)[0], required=True,
                                   key=f"{prefijo}formato_export",
                                   help="Si vas a abrir un CSV con Excel en español, usá el de separador ;")
    base = Path(nombre).stem
    excel = formato.startswith("Excel")
    extension, mime = (("xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet") if excel
                       else ("csv", "text/csv"))

    # Las descargas se generan recién al hacer clic (no en cada interacción): la app queda más rápida.
    def _datos():
        return a_excel({"Datos filtrados": df_filtrado}) if excel else a_csv(df_filtrado, formato)

    def _resumen():
        return a_excel({"Resumen": resumen}) if excel else a_csv(resumen, formato)

    def _completo():
        return a_excel({"Datos filtrados": df_filtrado, "Resumen": resumen,
                        "Calidad": pd.DataFrame([{"nivel": a.nivel, "alerta": a.titulo,
                                                  "detalle": a.detalle.replace("**", "").replace("\\", "")}
                                                 for a in alertas])})

    tarjetas = [
        (":material/table: Datos filtrados",
         f"{formato_numero(len(df_filtrado))} registros × {df.shape[1]} columnas", _datos,
         f"{base}_filtrado.{extension}", mime),
        (":material/summarize: Resumen por columna", "Tipo, nulos, distintos, suma, promedio, mín y máx",
         _resumen, f"{base}_resumen.{extension}", mime),
        (":material/folder_zip: Reporte completo (Excel)", "Datos, resumen y alertas de calidad en 3 hojas",
         _completo, f"{base}_reporte.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    ]
    for contenedor, (titulo_t, detalle, generar, archivo_salida, tipo_mime) in zip(st.columns(3), tarjetas):
        with contenedor.container(border=True, height="stretch"):
            st.markdown(f"**{titulo_t}**")
            st.caption(detalle)
            st.download_button("Descargar", generar, file_name=archivo_salida, mime=tipo_mime,
                               icon=":material/download:", width="stretch", type="primary",
                               key=f"descarga_{archivo_salida}", on_click="ignore")
