"""KPIs y gráficos automáticos con Plotly.

Cada función recibe el DataFrame ya filtrado y decide qué mostrar según el tipo
de columna. Es el equivalente a armar visuales en Power BI, pero generados por código.
"""
import pandas as pd
import plotly.express as px
import streamlit as st

# Paleta categórica (en orden fijo: la categoría 1 siempre usa el color 1).
PALETA = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
COLOR_PRINCIPAL = PALETA[0]
MAX_BARRAS = 10  # más categorías que esto se agrupan en "Otros"
AGREGACIONES = {"Suma": "sum", "Promedio": "mean", "Conteo": "count"}


def _a_formato_ar(texto: str) -> str:
    """'1,234.5' -> '1.234,5' (miles con punto, decimales con coma)."""
    return texto.replace(",", "_").replace(".", ",").replace("_", ".")


def formato_numero(valor: float) -> str:
    """1234567 -> '1,23 M' (formato corto y argentino para tarjetas)."""
    if pd.isna(valor):
        return "—"
    for limite, sufijo in ((1e9, " mil M"), (1e6, " M"), (1e3, " mil")):
        if abs(valor) >= limite:
            return _a_formato_ar(f"{valor / limite:,.2f}") + sufijo
    texto = f"{valor:,.2f}".rstrip("0").rstrip(".")
    return _a_formato_ar(texto)


def _estilo(fig, alto: int = 360):
    """Estilo común: sin título interno, márgenes chicos, grilla suave."""
    fig.update_layout(
        height=alto, margin=dict(l=10, r=10, t=10, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title=None),
        hoverlabel=dict(namelength=-1),
        separators=",.",  # decimales con coma y miles con punto, como en Argentina
    )
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(gridcolor="rgba(128,128,128,0.15)")
    return fig


def _mostrar(fig, alto: int = 360):
    st.plotly_chart(_estilo(fig, alto), width="stretch", config={"displaylogo": False})


def _agrupar_otros(serie: pd.Series, n: int = MAX_BARRAS) -> pd.Series:
    """Deja las n categorías más frecuentes y junta el resto en 'Otros'."""
    top = serie.value_counts().nlargest(n).index
    return serie.where(serie.isin(top) | serie.isna(), "Otros")


# ---------------------------------------------------------------- KPIs
def sugerir_promedios(df: pd.DataFrame, numericas: list[str]) -> list[str]:
    """Columnas donde sumar no tiene sentido: escalas cortas como puntajes de 1 a 5."""
    return [c for c in numericas if df[c].nunique() <= 10 and df[c].min() >= 0 and df[c].max() <= 10]


def tarjetas_kpi(df: pd.DataFrame, columnas: list[str], como_promedio: list[str], por_fila: int = 4):
    """Una tarjeta por columna: el valor principal grande y el resto abajo.

    Total = SUM(Tabla[col]) y Promedio = AVERAGE(Tabla[col]) en DAX.
    """
    if not columnas:
        st.info("No hay columnas numéricas para calcular KPIs.")
        return
    for inicio in range(0, len(columnas), por_fila):
        filas = st.columns(por_fila)
        for contenedor, col in zip(filas, columnas[inicio:inicio + por_fila]):
            total, promedio = df[col].sum(), df[col].mean()
            minimo, maximo = formato_numero(df[col].min()), formato_numero(df[col].max())
            with contenedor.container(border=True):
                if col in como_promedio:
                    st.metric(f"Promedio {col}", formato_numero(promedio))
                    st.caption(f"Mín: {minimo} · Máx: {maximo}")
                else:
                    st.metric(f"Total {col}", formato_numero(total))
                    st.caption(f"Promedio: **{formato_numero(promedio)}** · Mín: {minimo} · Máx: {maximo}")


# ---------------------------------------------------------------- Gráficos automáticos
def barras_categoria(df: pd.DataFrame, col: str):
    """Cantidad de registros por categoría (como un gráfico de barras con 'Recuento')."""
    conteo = _agrupar_otros(df[col]).value_counts().reset_index()
    conteo.columns = [col, "Registros"]
    fig = px.bar(conteo.sort_values("Registros"), x="Registros", y=col, orientation="h",
                 color_discrete_sequence=[COLOR_PRINCIPAL], text="Registros")
    fig.update_traces(marker_cornerradius=4, textposition="outside", cliponaxis=False)
    fig.update_layout(yaxis_title=None)
    _mostrar(fig, alto=max(240, 34 * len(conteo) + 60))


def histograma(df: pd.DataFrame, col: str):
    """Distribución de una columna numérica."""
    fig = px.histogram(df, x=col, nbins=30, color_discrete_sequence=[COLOR_PRINCIPAL])
    fig.update_traces(marker_line_width=1, marker_line_color="white")
    fig.update_layout(yaxis_title="Registros", bargap=0.05)
    _mostrar(fig)


def _granularidad(fechas: pd.Series) -> tuple[str, str]:
    """Elige día/semana/mes según cuántos días abarcan los datos."""
    dias = (fechas.max() - fechas.min()).days
    if dias <= 62:
        return "D", "Día"
    if dias <= 365 * 2:
        return "MS", "Mes"
    return "QS", "Trimestre"


def linea_temporal(df: pd.DataFrame, col_fecha: str, col_valor: str | None, agregacion: str = "sum"):
    """Evolución en el tiempo. Sin columna de valor, cuenta registros."""
    datos = df.dropna(subset=[col_fecha])
    if datos.empty:
        st.info("No hay fechas para graficar.")
        return
    frecuencia, etiqueta = _granularidad(datos[col_fecha])
    agrupado = datos.groupby(pd.Grouper(key=col_fecha, freq=frecuencia))
    if col_valor is None:
        serie = agrupado.size().rename("Registros").reset_index()
        y = "Registros"
    else:
        serie = agrupado[col_valor].agg(agregacion).reset_index()
        y = col_valor
    fig = px.line(serie, x=col_fecha, y=y, markers=True, color_discrete_sequence=[COLOR_PRINCIPAL])
    fig.update_traces(line_width=2, marker_size=8)
    fig.update_layout(xaxis_title=f"{col_fecha} (por {etiqueta.lower()})", hovermode="x unified")
    fig.update_yaxes(rangemode="tozero")  # el eje arranca en 0 para no exagerar las subidas y bajadas
    _mostrar(fig)


# ---------------------------------------------------------------- Cruce de dos columnas
def tipo_de(col: str, tipos: dict[str, list[str]]) -> str:
    for tipo, columnas in tipos.items():
        if col in columnas:
            return tipo
    return "otras"


def grafico_cruce(df: pd.DataFrame, x: str, y: str, tipos: dict[str, list[str]], agregacion: str):
    """Elige el gráfico según los tipos de las dos columnas elegidas."""
    tx, ty = tipo_de(x, tipos), tipo_de(y, tipos)

    # Categoría o fecha siempre va en el eje X; si vino al revés, las damos vuelta.
    if tx == "numericas" and ty in ("categoricas", "fechas"):
        x, y, tx, ty = y, x, ty, tx

    if tx == "numericas" and ty == "numericas":
        # Dispersión: ¿hay relación entre las dos?
        muestra = df[[x, y]].dropna()
        if len(muestra) > 5000:
            muestra = muestra.sample(5000, random_state=0)
            st.caption("Se muestran 5.000 puntos al azar para que el gráfico sea rápido.")
        fig = px.scatter(muestra, x=x, y=y, color_discrete_sequence=[COLOR_PRINCIPAL], opacity=0.6)
        fig.update_traces(marker_size=8, marker_line_width=1, marker_line_color="white")
        _mostrar(fig, 420)
        correlacion = muestra[x].corr(muestra[y])
        st.caption(f"Correlación entre {x} y {y}: **{correlacion:.2f}** "
                   "(1 = suben juntas, -1 = una sube y la otra baja, 0 = sin relación).")

    elif tx == "categoricas" and ty == "numericas":
        # Barras: total o promedio de y por cada categoría de x.
        datos = df.assign(**{x: _agrupar_otros(df[x])})
        resumen = datos.groupby(x, dropna=False)[y].agg(agregacion).reset_index().sort_values(y)
        fig = px.bar(resumen, x=y, y=x, orientation="h", color_discrete_sequence=[COLOR_PRINCIPAL],
                     text_auto=",.2~f")
        fig.update_traces(marker_cornerradius=4, textposition="outside", cliponaxis=False)
        _mostrar(fig, max(260, 34 * len(resumen) + 60))

    elif tx == "fechas" and ty == "numericas":
        linea_temporal(df, x, y, agregacion)

    elif tx == "fechas" and ty == "categoricas":
        # Una línea por categoría (máximo 7 + "Otros", para no pasarnos de 8 colores).
        datos = df.dropna(subset=[x]).assign(**{y: _agrupar_otros(df[y], 7)})
        frecuencia, etiqueta = _granularidad(datos[x])
        serie = (datos.groupby([pd.Grouper(key=x, freq=frecuencia), y]).size()
                 .rename("Registros").reset_index())
        orden = datos[y].value_counts().index.tolist()
        fig = px.line(serie, x=x, y="Registros", color=y, markers=True,
                      category_orders={y: orden}, color_discrete_sequence=PALETA)
        fig.update_traces(line_width=2, marker_size=8)
        fig.update_layout(xaxis_title=f"{x} (por {etiqueta.lower()})", hovermode="x unified")
        fig.update_yaxes(rangemode="tozero")
        _mostrar(fig, 420)

    elif tx == "categoricas" and ty == "categoricas":
        # Matriz de calor: cuántos registros hay en cada combinación (como una matriz de Power BI).
        datos = df.assign(**{x: _agrupar_otros(df[x]), y: _agrupar_otros(df[y])})
        tabla = pd.crosstab(datos[y], datos[x])
        fig = px.imshow(tabla, text_auto=True, aspect="auto",
                        color_continuous_scale=["#eaf2fc", "#257de0", "#0b3d7a"])
        fig.update_layout(coloraxis_colorbar_title="Registros")
        _mostrar(fig, max(300, 40 * len(tabla) + 80))

    else:
        st.info("Esta combinación no se puede graficar. Probá con columnas numéricas, categóricas o de fecha.")
