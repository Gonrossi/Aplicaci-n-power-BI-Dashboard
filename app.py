"""
Vistazo: subís cualquier CSV (o Excel) y genera un dashboard interactivo.

Fase 1: carga y resumen · Fase 2: tipos y filtros · Fase 3: KPIs y gráficos
Fase 4: exportación y layout · Fase 5: auditoría, calidad de datos, hallazgos y rediseño.
Fase 6: clic para filtrar, pronóstico, pestaña Análisis (Pareto, cascada, calendario, árbol, matriz) y reporte HTML.
Fase 7: menú ilustrado, sección Ventas (meta, podio, vitrina, flujo…), paletas de colores y logo propio.
Fase 8: preparar los datos (tipos a mano, columnas calculadas, pasos guardados) y sección Comparar.
Fase 9: preguntas en español, sumar otras tablas y aviso al navegador de que la app ya está en español.
Fase 10: marca propia (nombre, logo y colores; ver utils/marca.py y la carpeta marca/).

Ejecutar con:  streamlit run app.py
"""
import hashlib
import json
import sys
from base64 import b64encode
from io import BytesIO
from pathlib import Path
from threading import Lock

import pandas as pd
import streamlit as st
from PIL import Image


@st.cache_resource(show_spinner=False)
def _candado():
    """Uno solo para todas las personas conectadas: que dos no recarguen los módulos a la vez."""
    return Lock()


def _refrescar_modulos(carpeta: Path):
    """Si cambió algún archivo de utils/, lo vuelve a cargar.

    Python guarda en memoria los módulos que ya importó. Cuando se publica una versión nueva, la app online
    corría este archivo nuevo con los utils/ viejos y se rompía hasta reiniciarla a mano.
    """
    huella = tuple(sorted((a.name, a.stat().st_mtime_ns, a.stat().st_size) for a in carpeta.glob("*.py")))
    with _candado():
        paquete = sys.modules.get("utils")
        if paquete is not None and getattr(paquete, "_huella", None) != huella:
            for modulo in [m for m in sys.modules if m == "utils" or m.startswith("utils.")]:
                sys.modules.pop(modulo, None)
        import utils
        utils._huella = huella


_refrescar_modulos(Path(__file__).parent / "utils")

from utils import analisis, calidad, combinar, comparar, estilo, hallazgos, marca, paletas, preguntas, preparar, ventas  # noqa: E402
from utils.carga import EXTENSIONES, ErrorDeCarga, detectar_fila, leer_archivo, listar_hojas  # noqa: E402
from utils.columnas import (COLOR_TIPO,  # noqa: E402
                            ICONO_TIPO, NOMBRE_TIPO, es_link_imagen,
                            tipo_de)
from utils.exportar import FORMATOS, a_csv, a_excel, resumen_columnas  # noqa: E402
from utils.filtros import VACIO, filtros_sidebar  # noqa: E402
from utils.graficos import (AGREGACIONES,  # noqa: E402
                            SIN_VALOR, barras_categoria, con_articulo, formato_numero, formato_pct,
                            dona_categoria, grafico_cruce, histograma, linea_temporal, mapa_correlaciones, ordenar_cruce,
                            seccion, sugerir_promedios, tarjetas_kpi, tipos_de_grafico)
from utils.hallazgos import md  # noqa: E402
from utils.reporte import generar_html  # noqa: E402

RAIZ = Path(__file__).parent
EJEMPLO = RAIZ / "data" / "ventas_ejemplo.csv"
EJEMPLO_VENDEDORES = RAIZ / "data" / "vendedores_ejemplo.csv"  # para probar "Sumar otra tabla"

st.set_page_config(page_title=f"{marca.NOMBRE} · {marca.LEMA}", page_icon=marca.ICONO_PNG, layout="wide")
st.logo(marca.logo(paletas.es_oscuro()), size="large", icon_image=marca.ICONO_PNG)

estilo.aplicar()  # CSS propio: degradés, tarjetas y pestañas (ver utils/estilo.py)
st.session_state["_reporte"] = []  # acá se juntan los gráficos de esta corrida para el reporte HTML


@st.cache_data(show_spinner="Leyendo el archivo…", max_entries=5)
def cargar(contenido: bytes, nombre: str, hoja: str | None, fila: int):
    """Lee y limpia el archivo. La caché evita releerlo en cada clic (como el modo Importar de Power BI)."""
    return leer_archivo(contenido, nombre, hoja, fila)


# Mirar las hojas y buscar los títulos también tarda en un Excel grande: se hace una vez por archivo.
hojas_del_archivo = st.cache_data(show_spinner="Mirando las hojas…", max_entries=5)(listar_hojas)
fila_detectada = st.cache_data(show_spinner="Buscando la tabla…", max_entries=20)(detectar_fila)


def elegir_tabla(contenido: bytes, nombre: str) -> tuple[str | None, int]:
    """Qué hoja leer y en qué fila están los títulos (el "Navegador" de Power Query, pero ya resuelto)."""
    clave = f"{hashlib.md5(contenido).hexdigest()[:8]}_{nombre}_"
    hojas, sugerida = hojas_del_archivo(contenido, nombre)
    hoja = hojas[sugerida] if hojas else None
    if len(hojas) > 1:
        hoja = st.selectbox("Hoja del Excel", hojas, index=sugerida, key=f"{clave}hoja",
                            help="Cada hoja se analiza por separado, con sus propios filtros.")
    fila = fila_detectada(contenido, nombre, hoja)
    if not nombre.lower().endswith(".parquet"):
        clave_fila = f"{clave}fila_{hoja}"
        with st.expander(f"Títulos en la fila {st.session_state.get(clave_fila, fila + 1)}",
                         icon=":material/table_rows:", key=f"{clave_fila}_panel"):
            fila = st.number_input("Fila de los títulos", min_value=1, value=fila + 1, key=clave_fila,
                                   help="La detectamos solos. Cambiala si los nombres de las columnas no son los correctos.") - 1
    return hoja, fila


@st.cache_data(show_spinner=False, max_entries=5)
def preparar_tabla(contenido: bytes, nombre: str, hoja: str | None, fila: int, pasos: str, firma: str, _uniones: list):
    """Suma las otras tablas, aplica los pasos (en JSON), clasifica las columnas y analiza la calidad.

    Se rehace solo si algo cambia. `_uniones` no entra en la caché (sería lento): la representa `firma`.
    """
    combinado = combinar.aplicar(cargar(contenido, nombre, hoja, fila).df, _uniones, nombre)
    listo = preparar.aplicar(combinado.df, json.loads(pasos))
    listo.promedios += [c for c in combinado.promedios if c not in listo.promedios]
    return (combinado, listo, calidad.analizar(listo.df, listo.tipos),
            paletas.orden_categorias(listo.df, listo.tipos["categoricas"]))


@st.cache_data(show_spinner=False, max_entries=5)
def preparar_logo(contenido: bytes) -> str | None:
    """Achica el logo y lo convierte en una dirección `data:`. None si el archivo no es una imagen válida."""
    try:
        imagen = Image.open(BytesIO(contenido))
        imagen.thumbnail((480, 200))
        salida = BytesIO()
        imagen.convert("RGBA").save(salida, format="PNG")
    except Exception:  # Pillow tira errores distintos según qué tenga de malo el archivo
        return None
    return "data:image/png;base64," + b64encode(salida.getvalue()).decode("ascii")


@st.cache_resource(show_spinner=False, max_entries=5)
def diccionario_de(clave: str, _df: pd.DataFrame, _tipos: dict):
    """Los nombres y valores que se pueden usar en una pregunta. Se arma una vez por tabla: `clave` la identifica."""
    return preguntas.armar_diccionario(_df, _tipos)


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


def filtrar_por_clic(df: pd.DataFrame, col: str, clave_grafico: str, prefijo: str):
    """Filtrado cruzado: al tocar una barra, se aplica ese valor como filtro de la barra lateral.

    Es lo que hace Power BI cuando hacés clic en un visual y el resto de la página se filtra.
    Escribimos directo en el estado de los widgets de filtro, así el filtro queda visible y se
    puede sacar con "Limpiar filtros".
    """
    puntos = st.session_state[clave_grafico].selection.points
    if not puntos:
        return
    etiqueta = str(puntos[0].get("y") if puntos[0].get("y") is not None else puntos[0].get("label"))
    if etiqueta == "Otros":
        st.toast("\"Otros\" agrupa varias categorías: elegí una barra con nombre.", icon=":material/info:")
        return
    if etiqueta == "(vacío)":
        valor = VACIO
    else:  # volvemos del texto del gráfico al valor original de la columna (puede ser número)
        valor = next((v for v in df[col].dropna().unique() if str(v) == etiqueta), None)
        if valor is None:
            return
    aplicar_filtro(col, valor, etiqueta, prefijo)


def aplicar_filtro(col: str, valor, etiqueta: str, prefijo: str):
    """Deja un único valor elegido en el filtro de esa categoría (y suma el filtro si no estaba a la vista)."""
    clave_columnas = f"{prefijo}columnas_filtro"
    elegidas = list(st.session_state.get(clave_columnas, []))
    if col not in elegidas:
        st.session_state[clave_columnas] = elegidas + [col]
    st.session_state[f"{prefijo}cat_{col}"] = [valor]
    st.toast(f"Filtrado por {col}: {etiqueta}. Lo sacás con «Limpiar filtros».", icon=":material/filter_alt:")


# ================================================================ Barra lateral: carga
with st.sidebar:
    archivo = st.file_uploader("Subí tu archivo", type=EXTENSIONES,
                               help="CSV con cualquier separador (, ; tab |), Excel o Parquet.")
    zona_tabla = st.container()  # acá van la hoja y la fila de títulos, cuando ya hay un archivo
    st.toggle("Usar datos de ejemplo", key="usar_ejemplo",
              help="500 ventas ficticias para probar la app sin tener un archivo.")
    st.pills("Colores", list(paletas.PALETAS), key="paleta", default=paletas.PREDETERMINADA, required=True,
             format_func=lambda p: f"{paletas.PALETAS[p]['icono']} {p}",
             help="Cambia los colores de toda la app y de los gráficos, como un tema de Power BI.")
    with st.expander("Tu marca", icon=":material/storefront:"):
        titulo_propio = st.text_input("Título del tablero", key="titulo_propio", max_chars=60,
                                      placeholder="Ej.: Ventas de mi negocio")
        archivo_logo = st.file_uploader("Logo", type=["png", "jpg", "jpeg", "webp"], key="logo")
        logo = preparar_logo(archivo_logo.getvalue()) if archivo_logo else None
        if archivo_logo and logo is None:
            st.caption(":material/error: No pudimos leer esa imagen. Probá con un PNG o JPG.")

if archivo is not None and not st.session_state.usar_ejemplo:
    contenido, nombre = archivo.getvalue(), archivo.name
elif st.session_state.usar_ejemplo:
    contenido, nombre = EJEMPLO.read_bytes(), EJEMPLO.name
else:
    # ============================================================ Pantalla de bienvenida
    estilo.bienvenida()
    st.space("medium")
    pasos = [("Datos", "Subí tu archivo", "CSV, Excel o Parquet. Detecta solo el separador, los números con coma "
              "y las fechas."),
             ("Ventas", "Mirá tus ventas", "Meta del mes, podio de vendedores, vitrina de productos y flujo entre "
              "categorías."),
             ("Análisis", "Entendé por qué", "Pareto, cascada, pronóstico y hallazgos escritos en lenguaje simple."),
             ("Exportar", "Compartilo", "Reporte interactivo en HTML, Excel o CSV, con tu logo y tus colores en pantalla.")]
    for col, (dibujo, titulo, texto) in zip(st.columns(4), pasos):
        with col:
            estilo.paso(dibujo, titulo, texto)
    st.space("medium")
    _, centro, _ = st.columns([1, 2, 1])
    centro.button("Probar con datos de ejemplo", icon=":material/rocket_launch:", type="primary",
                  width="stretch", on_click=usar_ejemplo)
    centro.caption("o subí tu propio archivo desde la barra lateral :material/arrow_back:",
                   text_alignment="center")
    st.stop()

try:
    hoja, fila = None, 0
    if not st.session_state.usar_ejemplo:
        with zona_tabla:
            hoja, fila = elegir_tabla(contenido, nombre)
    resultado = cargar(contenido, nombre, hoja, fila)
except ErrorDeCarga as error:
    st.error(str(error), icon=":material/error:")
    st.stop()
except Exception as error:  # red de seguridad: nunca mostrar un traceback al usuario
    st.error(f"Algo salió mal al leer el archivo ({type(error).__name__}).", icon=":material/error:")
    st.stop()

# Estado de widgets propio de cada tabla: al cambiar de hoja no quedan filtros de la anterior.
prefijo_archivo = hashlib.md5(contenido + f"{hoja}|{fila}".encode()).hexdigest()[:8] + "_"
# Las tablas que se sumaron en "Sumar otra tabla". Al cambiar, los filtros arrancan de nuevo: un rango de fechas
# de enero escondería las filas de febrero que se acaban de agregar.
clave_uniones = f"{prefijo_archivo}uniones"
uniones = st.session_state.setdefault(clave_uniones, [])
firma_uniones = combinar.firma(uniones)
prefijo = f"{prefijo_archivo}{firma_uniones}_" if uniones else prefijo_archivo
# Los pasos de "Preparar los datos" de esta tabla. Se guardan en la sesión y se aplican en cada corrida.
clave_pasos = f"{prefijo_archivo}pasos"
pasos = st.session_state.setdefault(clave_pasos, [])
combinado, listo, (puntaje, alertas), st.session_state["_orden_categorias"] = preparar_tabla(
    contenido, nombre, hoja, fila, json.dumps(pasos), firma_uniones, uniones)
df, tipos = listo.df, listo.tipos
varias_hojas = hoja is not None and len(hojas_del_archivo(contenido, nombre)[0]) > 1
nombre_tabla = f"{nombre} · {hoja}" if varias_hojas else nombre
df_filtrado, filtros_activos = filtros_sidebar(df, tipos, prefijo)

for aviso in resultado.avisos:
    st.toast(aviso, icon=":material/info:")

# ================================================================ Encabezado
chips = [f"{formato_numero(len(df))} filas", f"{df.shape[1]} columnas",
         f"{len(tipos['numericas'])} numéricas · {len(tipos['categoricas'])} categóricas · {len(tipos['fechas'])} fechas"]
if uniones:
    chips.append(f"🔗 {len(uniones)} tabla{'s' if len(uniones) > 1 else ''} sumada{'s' if len(uniones) > 1 else ''}")
if filtros_activos:
    chips.append(f"🔎 {filtros_activos} filtro{'s' if filtros_activos > 1 else ''} activo{'s' if filtros_activos > 1 else ''}")
# La medida "estrella": manda en las tarjetas de arriba, en Ventas y en los hallazgos.
promedios_sugeridos = sugerir_promedios(df, tipos["numericas"])
promedios_sugeridos += [c for c in listo.promedios if c in tipos["numericas"] and c not in promedios_sugeridos]
estrella = elegir_principal(df, [c for c in tipos["numericas"] if c not in promedios_sugeridos])
hay_ventas = ventas.es_venta(estrella)
estilo.encabezado(nombre_tabla, chips, titulo_propio or ("Tablero de ventas" if hay_ventas else "Tablero de datos"), logo)
st.space("small")

if df_filtrado.empty:
    st.warning("Ningún registro cumple los filtros. Probá ampliarlos o tocá **Limpiar filtros**.",
               icon=":material/filter_alt_off:")
    st.stop()

with st.container(key="top"):  # lo más importante primero: se tiene que entender en 5 segundos
    c1, c2, c3, c4 = st.columns(4)
    parcial = len(df_filtrado) < len(df)
    if estrella:
        total, total_archivo = df_filtrado[estrella].sum(), df[estrella].sum()
        c1.metric("Ventas" if hay_ventas else f"Total · {estrella}", formato_numero(total), height="stretch",
                  delta=f"{formato_pct(total / total_archivo)} del total" if parcial and total_archivo > 0 else None,
                  delta_color="off", delta_arrow="off", help=f"Suma de la columna {md(estrella)}.")
        c2.metric("Ticket promedio" if hay_ventas else f"Promedio · {estrella}",
                  formato_numero(df_filtrado[estrella].mean()), height="stretch",
                  help=f"Promedio de {md(estrella)} por registro.")
    else:
        c1.metric("Columnas", formato_numero(df.shape[1]), height="stretch")
        c2.metric("Calidad de datos", f"{puntaje}/100", height="stretch")
    c3.metric("Operaciones" if hay_ventas else "Registros", formato_numero(len(df_filtrado)), height="stretch",
              delta=f"{formato_pct(len(df_filtrado) / len(df))} del archivo" if parcial else None,
              delta_color="off", delta_arrow="off", help="Cantidad de filas con los filtros actuales.")
    lider = None
    if tipos["categoricas"]:
        cat_lider = ventas.sugerir_vitrina(df, tipos["categoricas"])
        grupos = df_filtrado.groupby(cat_lider)
        aportes = grupos[estrella].sum() if estrella else grupos.size()
        lider = (str(aportes.idxmax()), cat_lider) if not aportes.empty and aportes.max() > 0 else None
    c4.metric("Lo que más pesa", lider[0] if lider else "—", height="stretch",
              help=f"El valor de {md(lider[1])} con mayor aporte." if lider else None)

# El menú queda en la dirección de la página (?menu=Ventas): se puede compartir el link a una sección.
tab_resumen, tab_ventas, tab_analisis, tab_comparar, tab_cruce, tab_calidad, tab_datos, tab_export = st.tabs(
    [nombre_menu for nombre_menu, _ in estilo.MENU], key="menu", bind="query-params")

col_fecha = tipos["fechas"][0] if tipos["fechas"] else None

# ================================================================ Resumen
with tab_resumen:
    with estilo.tarjeta("card_pregunta"):
        preguntas.tarjeta(df_filtrado, tipos, estrella, promedios_sugeridos, hay_ventas, f"{prefijo}pregunta",
                          lambda: diccionario_de(f"{prefijo}{json.dumps(pasos)}", df, tipos))

    with st.expander("Configurar KPIs", icon=":material/tune:"):
        kpis = st.multiselect("Columnas a mostrar como KPI", tipos["numericas"],
                              default=tipos["numericas"][:8], key=f"{prefijo}kpis")
        como_promedio = st.multiselect(
            "Mostrar como promedio en vez de total", kpis,
            default=[c for c in promedios_sugeridos if c in kpis],
            help="Para columnas donde sumar no tiene sentido, como puntajes, precios o porcentajes.",
            key=f"{prefijo}kpis_promedio")

    # Hallazgos automáticos sobre la primera columna que se suma.
    principal = elegir_principal(df_filtrado, [c for c in kpis if c not in como_promedio]) or (kpis[0] if kpis else None)
    try:
        lista = hallazgos.generar(df_filtrado, tipos, principal, promedio=principal in como_promedio)
    except Exception:  # los hallazgos son un extra: si una regla falla con datos raros, no frenan la app
        lista = []
    if lista:
        st.markdown("##### :material/auto_awesome: Hallazgos principales")
        for inicio in range(0, len(lista), 3):  # filas de 3 tarjetas de igual alto
            for i, columna in enumerate(st.columns(3), start=inicio):
                if i < len(lista):
                    icono, frase = lista[i]
                    with columna, st.container(key=f"hallazgo_{i}", height="stretch"):
                        st.markdown(f"{icono} {frase}")
        st.space("small")

    kpis_reporte = []
    with estilo.tarjeta("kpis"):
        kpis_reporte = tarjetas_kpi(df_filtrado, kpis, como_promedio, col_fecha)

    if col_fecha:
        with estilo.tarjeta("card_1"):
            st.markdown("##### :material/show_chart: Evolución en el tiempo")
            c_fecha, c_valor, c_agg = st.columns([2, 2, 1])
            fecha = c_fecha.selectbox("Fecha", tipos["fechas"], key=f"{prefijo}graf_fecha")
            valor = c_valor.selectbox("Valor", [SIN_VALOR] + tipos["numericas"], key=f"{prefijo}graf_valor",
                                      index=1 + tipos["numericas"].index(principal) if principal else 0)
            agg = c_agg.selectbox("Cálculo", ["Suma", "Promedio"], key=f"{prefijo}graf_agg", disabled=valor == SIN_VALOR)
            extras = st.pills("Análisis", ["Pronóstico", "Anomalías"], selection_mode="multi",
                              default=["Pronóstico"], key=f"{prefijo}graf_extras", label_visibility="collapsed",
                              format_func=lambda o: {"Pronóstico": "🔮 Pronóstico", "Anomalías": "⚠️ Marcar anomalías"}[o])
            seccion("Evolución en el tiempo")
            info = linea_temporal(df_filtrado, fecha, None if valor == SIN_VALOR else valor, AGREGACIONES[agg],
                                  pronostico=3 if "Pronóstico" in extras else 0, anomalias="Anomalías" in extras)
            notas = []
            if "pronostico" in info:
                futuro = info["pronostico"]
                notas.append(f"🔮 Si sigue la tendencia, {con_articulo(info['etiqueta'], 'el próximo', 'la próxima')} rondaría "
                             f"**{formato_numero(futuro['valor'].iloc[0])}** (entre {formato_numero(futuro['bajo'].iloc[0])} "
                             f"y {formato_numero(futuro['alto'].iloc[0])}). Es una tendencia lineal, no una predicción exacta.")
            elif "Pronóstico" in extras:
                notas.append("🔮 Hacen falta al menos 6 períodos para proyectar la tendencia.")
            if "anomalias" in info:
                n = len(info["anomalias"])
                notas.append(f"⚠️ {n} período{'s' if n != 1 else ''} fuera de lo habitual (marcados en amarillo)." if n
                             else "⚠️ No hay períodos fuera de lo habitual: la serie se comporta de forma estable.")
            for nota in notas:
                st.caption(nota)

    if tipos["categoricas"]:
        with estilo.tarjeta("card_2"):
            st.markdown("##### :material/bar_chart: Ranking y participación por categoría")
            c_cat, c_med, c_agg_cat, c_top = st.columns([2, 2, 1, 2], vertical_alignment="bottom")
            cat = c_cat.selectbox("Categoría", tipos["categoricas"], key=f"{prefijo}graf_cat")
            medida = c_med.selectbox("Medida", [SIN_VALOR] + tipos["numericas"], key=f"{prefijo}graf_cat_valor",
                                     index=1 + tipos["numericas"].index(principal) if principal else 0)
            agg_cat = c_agg_cat.selectbox("Cálculo", ["Suma", "Promedio"], key=f"{prefijo}graf_cat_agg",
                                          disabled=medida == SIN_VALOR)
            top = c_top.segmented_control("Mostrar", [5, 10, 20], default=10, key=f"{prefijo}graf_top",
                                          format_func=lambda n: f"Top {n}", required=True)
            barras, dona = st.columns([3, 2])
            clave_barras = f"{prefijo}barras_{cat}"
            with barras:
                seccion(f"Ranking por {cat}")
                barras_categoria(df_filtrado, cat, medida, AGREGACIONES[agg_cat], top, key=clave_barras,
                                 al_seleccionar=lambda: filtrar_por_clic(df, cat, clave_barras, prefijo))
                st.caption(":material/touch_app: Tocá una barra para filtrar todo el dashboard por esa categoría.")
            with dona:
                seccion(f"Participación por {cat}")
                dona_categoria(df_filtrado, cat, None if medida == SIN_VALOR or agg_cat == "Promedio" else medida)

    if tipos["numericas"]:
        with estilo.tarjeta("card_3"):
            cabecera, selector = st.columns([3, 2], vertical_alignment="bottom")
            cabecera.markdown("##### :material/equalizer: Distribución de valores")
            num = selector.selectbox("Columna", tipos["numericas"], key=f"{prefijo}graf_hist",
                                     index=tipos["numericas"].index(principal) if principal else 0)
            seccion(f"Distribución de {num}")
            histograma(df_filtrado, num)

# ================================================================ Ventas
with tab_ventas:
    ventas.pagina(df_filtrado, tipos, estrella, prefijo, lambda col, valor: aplicar_filtro(
        col, next((v for v in df[col].dropna().unique() if str(v) == valor), valor), valor, prefijo))

# ================================================================ Análisis avanzado
def selector_medida(contenedor, clave: str):
    """Selector de medida que arranca en la columna principal (ventas, total, etc.)."""
    opciones = [SIN_VALOR] + tipos["numericas"]
    indice = opciones.index(principal) if principal in opciones else 0
    return contenedor.selectbox("Medida", opciones, index=indice, key=f"{prefijo}{clave}")


def conclusion(texto: str | None):
    if texto:
        st.markdown(f":material/lightbulb: {texto}")


with tab_analisis:
    st.caption("Visuales de análisis como los de Power BI, armados solos a partir de tus columnas. "
               "Todos respetan los filtros de la barra lateral.")
    if tipos["categoricas"]:
        izquierda, derecha = st.columns([2, 3]) if col_fecha else (st.container(), None)
        with izquierda, estilo.tarjeta("card_a1", height="stretch"):
            st.markdown("##### :material/stacked_bar_chart: Pareto 80/20")
            st.caption("¿Pocas categorías explican casi todo? La línea amarilla acumula el porcentaje.")
            c1, c2 = st.columns(2)
            cat_p = c1.selectbox("Categoría", tipos["categoricas"], key=f"{prefijo}pareto_cat",
                                 index=len(tipos["categoricas"]) - 1 if len(tipos["categoricas"]) > 2 else 0)
            medida_p = selector_medida(c2, "pareto_medida")
            seccion(f"Pareto 80/20 por {cat_p}")
            conclusion(analisis.pareto(df_filtrado, cat_p, medida_p))
        if derecha is not None:
            with derecha, estilo.tarjeta("card_a2", height="stretch"):
                st.markdown("##### :material/waterfall_chart: ¿Qué explicó el cambio?")
                st.caption("Del período anterior al último: verde suma, amarillo resta.")
                c1, c2 = st.columns(2)
                cat_c = c1.selectbox("Abrir por", tipos["categoricas"], key=f"{prefijo}cascada_cat")
                medida_c = selector_medida(c2, "cascada_medida")
                seccion(f"Cascada de variación por {cat_c}")
                conclusion(analisis.cascada(df_filtrado, col_fecha, cat_c, medida_c))

        with estilo.tarjeta("card_a3"):
            st.markdown("##### :material/account_tree: Árbol de descomposición")
            st.caption("Abrí el total por varias categorías en cadena. Tocá un bloque para profundizar "
                       "y el de la izquierda (o el centro) para volver.")
            c1, c2, c3 = st.columns([3, 2, 1], vertical_alignment="bottom")
            niveles = c1.multiselect("Niveles (en orden)", tipos["categoricas"], default=tipos["categoricas"][:3],
                                     max_selections=4, key=f"{prefijo}arbol_niveles")
            medida_a = selector_medida(c2, "arbol_medida")
            forma = c3.segmented_control("Forma", ["Árbol", "Sol"], default="Árbol", required=True,
                                         key=f"{prefijo}arbol_forma")
            seccion("Árbol de descomposición")
            conclusion(analisis.descomposicion(df_filtrado, niveles, medida_a, forma))

    if col_fecha:
        with estilo.tarjeta("card_a4"):
            cabecera, c1, c2 = st.columns([2, 2, 1], vertical_alignment="bottom")
            cabecera.markdown("##### :material/calendar_month: Calendario de calor")
            medida_k = selector_medida(c1, "calendario_medida")
            agg_k = c2.selectbox("Cálculo", ["Suma", "Promedio"], key=f"{prefijo}calendario_agg",
                                 disabled=medida_k == SIN_VALOR)
            st.caption("Cada celda es un día de la semana en un mes: más intenso, más actividad.")
            seccion("Calendario de calor")
            conclusion(analisis.calendario(df_filtrado, col_fecha, medida_k, AGREGACIONES[agg_k]))

    if tipos["categoricas"]:
        with estilo.tarjeta("card_a5"):
            st.markdown("##### :material/grid_on: Matriz dinámica")
            st.caption("Una tabla dinámica con escala de colores: elegí filas, columnas y qué calcular.")
            c1, c2, c3, c4 = st.columns(4)
            filas_m = c1.selectbox("Filas", tipos["categoricas"], key=f"{prefijo}matriz_filas")
            opciones_col = ["(ninguna)"] + [c for c in tipos["categoricas"] if c != filas_m]
            if col_fecha:
                opciones_col.append(f"{col_fecha} (mes)")
            columnas_m = c2.selectbox("Columnas", opciones_col, index=min(1, len(opciones_col) - 1),
                                      key=f"{prefijo}matriz_columnas")
            medida_m = selector_medida(c3, "matriz_medida")
            agg_m = c4.selectbox("Cálculo", list(AGREGACIONES)[:3], key=f"{prefijo}matriz_agg",
                                 disabled=medida_m == SIN_VALOR)
            datos_m = df_filtrado
            if col_fecha and columnas_m == f"{col_fecha} (mes)":
                datos_m = df_filtrado.assign(**{columnas_m: df_filtrado[col_fecha].dt.strftime("%Y-%m")})
            matriz_resultado = analisis.matriz(datos_m, filas_m, None if columnas_m == "(ninguna)" else columnas_m,
                                               medida_m, AGREGACIONES[agg_m])

    if not tipos["categoricas"] and not col_fecha:
        st.info("Para estos análisis hace falta al menos una columna categórica o de fecha.", icon=":material/info:")

# ================================================================ Comparar
with tab_comparar:
    comparar.pagina(df_filtrado, tipos, estrella, prefijo,
                    ventas.sugerir_vitrina(df, tipos["categoricas"]) if tipos["categoricas"] else None, promedios_sugeridos)

# ================================================================ Cruce de columnas
with tab_cruce:
    graficables = tipos["categoricas"] + tipos["fechas"] + tipos["numericas"]
    if len(graficables) >= 2:
        with estilo.tarjeta("card_4"):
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
            seccion(f"Cruce: {eje_x} × {eje_y}")
            grafico_cruce(df_filtrado, eje_x, eje_y, tipos, AGREGACIONES[agg2], tipo_grafico)
    else:
        st.info("Se necesitan al menos dos columnas numéricas, categóricas o de fecha para cruzar.")

    if len(tipos["numericas"]) >= 2:
        with estilo.tarjeta("card_5"):
            st.markdown("##### :material/hub: Mapa de correlaciones")
            st.caption("Qué tan relacionadas están las columnas numéricas entre sí: 1 = suben juntas, "
                       "-1 = una sube y la otra baja, 0 = sin relación.")
            seccion("Mapa de correlaciones")
            par = mapa_correlaciones(df_filtrado, tipos["numericas"])
            if par:
                a, b, r = par
                st.caption(f"La relación más fuerte es entre **{md(a)}** y **{md(b)}** "
                           f"({formato_numero(r)}). Ojo: correlación no implica causalidad.")

# ================================================================ Calidad de datos
with tab_calidad:
    izquierda, derecha = st.columns([1, 2])
    with izquierda, estilo.tarjeta("card_6"):
        st.markdown("##### :material/verified: Puntaje de calidad")
        st.markdown(f"# {puntaje}/100")
        st.progress(puntaje / 100)
        st.caption("60% completitud (celdas con dato), 20% filas sin duplicar y 20% columnas útiles. "
                   "Se calcula sobre el archivo completo, sin filtros.")
        nulos_pct = df.isna().mean().mean()
        vacios = int(df.isna().sum().sum())
        st.markdown(f"- **Completitud:** {formato_pct(1 - nulos_pct, 1)}\n"
                    f"- **Celdas vacías:** {formato_numero(vacios)}\n"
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
    with estilo.tarjeta("card_11"):
        combinar.panel(combinado.df, combinado, combinar.Origen(
            contenido, nombre, hoja, hojas_del_archivo,
            lambda c, n, h: cargar(c, n, h, fila_detectada(c, n, h)).df,
            EJEMPLO_VENDEDORES if st.session_state.usar_ejemplo else None), clave_uniones, f"{prefijo_archivo}sumar_")

    with estilo.tarjeta("card_10"):
        preparar.panel(combinado.df, listo, clave_pasos, prefijo, Path(nombre).stem)

    with estilo.tarjeta("card_7"):
        st.markdown("##### :material/category: Columnas detectadas")
        st.caption("Tocá una columna para ver su detalle.")
        with st.container(horizontal=True):
            for col in df.columns:
                tipo = tipo_de(col, tipos)
                if st.button(col, icon=ICONO_TIPO[tipo], key=f"{prefijo}det_{col}", type="tertiary",
                             help=NOMBRE_TIPO[tipo]):
                    detalle_columna(col)
        st.caption("  ".join(f"{ICONO_TIPO[t]} {NOMBRE_TIPO[t]}: {len(tipos[t])}" for t in tipos))

    with estilo.tarjeta("card_8"):
        cabecera, control = st.columns([3, 1], vertical_alignment="bottom")
        cabecera.markdown("##### :material/table_view: Vista previa")
        n_filas = control.selectbox("Filas", [10, 50, 100, 500], key=f"{prefijo}n_filas")
        configuracion = {c: st.column_config.DateColumn(c, format="DD/MM/YYYY") for c in tipos["fechas"]}
        configuracion |= {c: st.column_config.NumberColumn(c, format="localized") for c in tipos["numericas"]}
        configuracion |= {c: st.column_config.ImageColumn(c) for c in tipos["otras"] if es_link_imagen(df[c])}
        st.dataframe(df_filtrado.head(n_filas), width="stretch", hide_index=True, column_config=configuracion)

    resumen = pd.DataFrame()
    with estilo.tarjeta("card_9"):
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
    base = Path(nombre).stem + (f"_{hoja}" if varias_hojas else "")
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
    figuras_reporte = list(st.session_state["_reporte"])

    def _reporte_html():
        return generar_html(nombre_tabla, chips, kpis_reporte, lista, figuras_reporte)

    tarjetas.insert(0, (":material/auto_awesome: Reporte interactivo (HTML)",
                        f"KPIs, hallazgos y {len(figuras_reporte)} gráficos interactivos en un solo archivo",
                        _reporte_html, f"{base}_reporte.html", "text/html"))
    for i, (contenedor, (titulo_t, detalle, generar, archivo_salida, tipo_mime)) in enumerate(zip(st.columns(4), tarjetas)):
        with contenedor.container(key=f"card_export_{i}", height="stretch"):
            st.markdown(f"**{titulo_t}**")
            st.caption(detalle)
            st.download_button("Descargar", generar, file_name=archivo_salida, mime=tipo_mime,
                               icon=":material/download:", width="stretch", type="primary",
                               key=f"descarga_{archivo_salida}", on_click="ignore")
