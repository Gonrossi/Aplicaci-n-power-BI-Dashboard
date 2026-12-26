"""KPIs y gráficos automáticos con Plotly.

Cada función recibe el DataFrame ya filtrado y decide qué mostrar según el tipo
de columna. Es el equivalente a armar visuales en Power BI, pero generados por código.
"""
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

from utils import paletas
from utils.columnas import tipo_de

DIVERGENTE = ["#eab308", "#fef9c3", "#f1f5f9", "#bfdbfe", "#1d4ed8"]  # -1 amarillo · 0 gris · +1 azul
FUENTE = "Inter, system-ui, sans-serif"
MAX_BARRAS = 10  # más categorías que esto se agrupan en "Otros"
AGREGACIONES = {"Suma": "sum", "Promedio": "mean", "Mediana": "median", "Conteo": "count"}
SIN_VALOR = "(cantidad de registros)"
CONTEO = "Cantidad de registros"  # nombre de la columna calculada; no "Registros", que puede venir en el archivo

# Plotly escribe los meses en inglés ("Jan 2025"): en los ejes de tiempo usamos números, que se leen igual en todos lados.
_UN_DIA = 86_400_000  # en milisegundos, como los mide Plotly
FECHAS_EN_EJE = [dict(dtickrange=[None, _UN_DIA], value="%d/%m %H:%M"), dict(dtickrange=[_UN_DIA, "M1"], value="%d/%m/%y"),
                 dict(dtickrange=["M1", "M12"], value="%m/%Y"), dict(dtickrange=["M12", None], value="%Y")]

# Plantilla única: todos los gráficos comparten fuente, paleta y fondo transparente
# (así se ven bien tanto en modo claro como en modo oscuro).
pio.templates["dashboard"] = go.layout.Template(layout=go.Layout(
    font=dict(family=FUENTE, size=13, color="#64748b"),  # gris medio: se lee en claro y en oscuro
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    hoverlabel=dict(font_family=FUENTE, namelength=-1),
    xaxis=dict(showgrid=False, zeroline=False, ticks="", automargin=True, title_standoff=12,
               linecolor="rgba(128,128,128,0.25)"),
    yaxis=dict(gridcolor="rgba(128,128,128,0.15)", zeroline=False, ticks="", automargin=True, title_standoff=12),
    coloraxis=dict(colorbar=dict(outlinewidth=0, thickness=12)),
    separators=",.",  # decimales con coma y miles con punto, como en Argentina
))


def _a_formato_ar(texto: str) -> str:
    """'1,234.5' -> '1.234,5' (miles con punto, decimales con coma)."""
    return texto.replace(",", "_").replace(".", ",").replace("_", ".")


def formato_numero(valor: float) -> str:
    """1234567 -> '1,23 M' (formato corto y argentino para tarjetas)."""
    if valor is None or pd.isna(valor):
        return "—"
    for limite, sufijo in ((1e9, " mil M"), (1e6, " M"), (1e3, " mil")):
        if abs(valor) >= limite:
            return _a_formato_ar(f"{valor / limite:,.2f}") + sufijo
    texto = f"{valor:,.2f}".rstrip("0").rstrip(".")
    return _a_formato_ar(texto)


def formato_pct(valor: float, decimales: int = 0) -> str:
    return _a_formato_ar(f"{valor:.{decimales}%}")


def _estilo(fig, alto: int = 360, margen: int = 8):
    """Estilo común: plantilla propia, sin título interno, márgenes chicos."""
    fig.update_layout(template="dashboard", height=alto, margin=dict(l=margen, r=margen, t=margen, b=margen),
                      colorway=paletas.colores(), font_color=paletas.color_texto())
    if any(getattr(t, "x", None) is not None and pd.api.types.is_datetime64_any_dtype(pd.Series(t.x).infer_objects()) for t in fig.data):
        fig.update_xaxes(tickformatstops=FECHAS_EN_EJE, hoverformat="%d/%m/%Y")
    if fig.layout.legend.orientation is None:  # leyenda arriba, salvo que el gráfico ya elija otra
        fig.update_layout(legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title=None))
    return fig


def seccion(titulo: str | None):
    """Marca a qué sección pertenecen los próximos gráficos (para armar el reporte HTML)."""
    st.session_state["_seccion"] = titulo


def mostrar(fig, alto: int = 360, key: str | None = None, al_seleccionar=None, margen: int = 8):
    """Dibuja el gráfico con el estilo común y lo guarda para el reporte descargable.

    Con `al_seleccionar` el gráfico se vuelve clickeable: tocar una barra dispara esa función
    (así armamos el filtrado cruzado, como cuando hacés clic en un visual de Power BI).
    """
    _estilo(fig, alto, margen)
    reporte = st.session_state.get("_reporte")
    if reporte is not None and st.session_state.get("_seccion"):
        reporte.append((st.session_state["_seccion"], fig))
        st.session_state["_seccion"] = None  # un gráfico por sección
    extra = {"on_select": al_seleccionar, "selection_mode": "points"} if al_seleccionar else {}
    st.plotly_chart(fig, width="stretch", theme=None, key=key,
                    config={"displaylogo": False, "modeBarButtonsToRemove": ["lasso2d", "select2d"],
                            # La cámara del gráfico baja un PNG al triple de resolución, para presentaciones.
                            "toImageButtonOptions": {"format": "png", "scale": 3, "filename": "grafico"}}, **extra)


def _agrupar_otros(serie: pd.Series, n: int = MAX_BARRAS) -> pd.Series:
    """Deja las n categorías más frecuentes y junta el resto en 'Otros'."""
    serie = serie.astype(object)
    top = serie.value_counts().nlargest(n).index
    return serie.where(serie.isin(top) | serie.isna(), "Otros")


def _espacio_etiquetas(fig, valores: pd.Series):
    """Deja aire a la derecha de las barras horizontales para que el número no se corte."""
    maximo, minimo = valores.max(), min(valores.min(), 0)
    if pd.notna(maximo) and maximo > 0:
        fig.update_xaxes(range=[minimo * 1.2, maximo * 1.22])


def granularidad(fechas: pd.Series) -> tuple[str, str]:
    """Elige día/semana/mes/trimestre según cuántos días abarcan los datos."""
    dias = (fechas.max() - fechas.min()).days
    if dias <= 62:
        return "D", "día"
    if dias <= 180:
        return "W-MON", "semana"
    if dias <= 365 * 3:
        return "MS", "mes"
    return "QS", "trimestre"


def con_articulo(etiqueta: str, masculino: str, femenino: str) -> str:
    """Concordancia: 'el último mes' pero 'la última semana'."""
    return f"{femenino if etiqueta == 'semana' else masculino} {etiqueta}"


# ---------------------------------------------------------------- KPIs
def sugerir_promedios(df: pd.DataFrame, numericas: list[str]) -> list[str]:
    """Columnas donde sumar no tiene sentido: puntajes cortos (1 a 10) o porcentajes."""
    sugeridas = []
    for c in numericas:
        serie = df[c].dropna()
        if serie.empty:
            continue
        puntaje = serie.nunique() <= 10 and serie.min() >= 0 and serie.max() <= 10
        porcentaje = any(p in c.lower() for p in ("pct", "porc", "%", "tasa", "ratio", "precio", "edad"))
        if puntaje or porcentaje:
            sugeridas.append(c)
    return sugeridas


def _serie_periodica(df: pd.DataFrame, col_fecha: str, col: str, agregacion: str) -> pd.Series:
    datos = df.dropna(subset=[col_fecha])
    if datos.empty:
        return pd.Series(dtype=float)
    frecuencia, _ = granularidad(datos[col_fecha])
    return datos.groupby(pd.Grouper(key=col_fecha, freq=frecuencia))[col].agg(agregacion)


def tarjetas_kpi(df: pd.DataFrame, columnas: list[str], como_promedio: list[str],
                 col_fecha: str | None = None, por_fila: int = 4):
    """Una tarjeta por columna con el total (o promedio), la variación vs. el período
    anterior y una mini tendencia.

    Total = SUM(Tabla[col]), Promedio = AVERAGE(Tabla[col]) y la variación es el
    clásico "vs. mes anterior" que en DAX se arma con DATEADD.
    """
    resultado: list[tuple[str, str, str | None]] = []
    if not columnas:
        st.info("No hay columnas numéricas para calcular KPIs.", icon=":material/info:")
        return resultado
    etiqueta_periodo = granularidad(df[col_fecha].dropna())[1] if col_fecha and df[col_fecha].notna().any() else None
    for inicio in range(0, len(columnas), por_fila):
        filas = st.columns(por_fila)
        for contenedor, col in zip(filas, columnas[inicio:inicio + por_fila]):
            promedio = col in como_promedio
            valor = df[col].mean() if promedio else df[col].sum()
            delta, tendencia = None, None
            if etiqueta_periodo:
                serie = _serie_periodica(df, col_fecha, col, "mean" if promedio else "sum").dropna()
                if len(serie) >= 2:
                    tendencia = serie.tail(24).round(4).tolist()
                    anterior, ultimo = serie.iloc[-2], serie.iloc[-1]
                    if anterior:
                        delta = formato_pct((ultimo - anterior) / abs(anterior), 1)
                        if not delta.startswith("-"):
                            delta = "+" + delta
            contenedor.metric(
                f"{'Promedio' if promedio else 'Total'} · {col}", formato_numero(valor),
                delta=delta, chart_data=tendencia, chart_type="area",
                delta_description=f"vs. {etiqueta_periodo} anterior" if delta else None,
                help=f"Mín: {formato_numero(df[col].min())} · Máx: {formato_numero(df[col].max())} · "
                     f"Promedio: {formato_numero(df[col].mean())}")
            resultado.append((f"{'Promedio' if promedio else 'Total'} · {col}", formato_numero(valor),
                              f"{delta} vs. {etiqueta_periodo} anterior" if delta else None))
    return resultado


# ---------------------------------------------------------------- Gráficos automáticos
def barras_categoria(df: pd.DataFrame, col: str, valor: str = SIN_VALOR, agregacion: str = "sum",
                     top: int = MAX_BARRAS, key: str | None = None, al_seleccionar=None):
    """Ranking de categorías: cantidad de registros, o suma/promedio de una columna numérica."""
    datos = df.assign(**{col: _agrupar_otros(df[col], top).fillna("(vacío)")})
    if valor == SIN_VALOR:
        resumen = datos[col].value_counts().rename(CONTEO).reset_index()
        eje = CONTEO
    else:
        resumen = datos.groupby(col)[valor].agg(agregacion).reset_index()
        eje = valor
    resumen = resumen.sort_values(eje)
    resumen[col] = resumen[col].astype(str)
    etiquetas = [formato_numero(v) for v in resumen[eje]]
    colores = paletas.mapa_colores(col, resumen[col])  # el mismo color que en la dona y el resto
    fig = go.Figure(go.Bar(x=resumen[eje], y=resumen[col], orientation="h", marker_color=resumen[col].map(colores),
                           marker_cornerradius=6, text=etiquetas, textposition="outside",
                           cliponaxis=False, hovertemplate="%{y}: %{x:,.2f}<extra></extra>"))
    fig.update_layout(yaxis_title=None, xaxis_title=eje, xaxis_showticklabels=False)
    _espacio_etiquetas(fig, resumen[eje])
    mostrar(fig, alto=max(240, 34 * len(resumen) + 60), key=key, al_seleccionar=al_seleccionar)


def dona_categoria(df: pd.DataFrame, col: str, valor: str | None = None, top: int = 6):
    """Participación de cada categoría en el total (o en la cantidad de registros), como un gráfico de anillo."""
    datos = df.assign(**{col: _agrupar_otros(df[col], top).fillna("(vacío)").astype(str)})
    serie = datos.groupby(col)[valor].sum() if valor else datos[col].value_counts()
    serie = serie[serie > 0].sort_values(ascending=False)
    if serie.empty:
        st.info("No hay valores positivos para repartir.")
        return
    colores = list(paletas.mapa_colores(col, serie.index).values())
    fig = go.Figure(go.Pie(labels=serie.index, values=serie.values, hole=0.62, sort=False,
                           marker=dict(colors=colores, line=dict(color="rgba(255,255,255,0.9)", width=2)),
                           textinfo="percent", textposition="inside", textfont=dict(color=[paletas.tinta(c) for c in colores], size=13),
                           hovertemplate="%{label}: %{value:,.2f} (%{percent})<extra></extra>"))
    fig.add_annotation(text=f"<b>{formato_numero(serie.sum())}</b><br><span style='font-size:12px'>"
                            f"{valor if valor else 'registros'}</span>",
                       showarrow=False, font=dict(size=20))
    fig.update_layout(legend=dict(orientation="h", yanchor="top", y=-0.02, x=0.5, xanchor="center"))
    mostrar(fig, alto=380)


def histograma(df: pd.DataFrame, col: str):
    """Distribución de una columna numérica.

    Calculamos los intervalos con numpy y mandamos solo 30 barras al navegador:
    con 300.000 filas eso pasa de ~4 MB a unos pocos KB.
    """
    valores = df[col].dropna().to_numpy(dtype=float)
    if valores.size == 0:
        st.info("No hay valores para graficar.")
        return
    if np.all(np.mod(valores, 1) == 0) and valores.max() - valores.min() <= 40:
        # Enteros en un rango corto (cantidades, puntajes): una barra por valor, sin huecos raros.
        # Miramos el rango y no cuántos valores distintos hay: con importes de 100.000 a 90.000.000
        # serían millones de barras, y eso agota la memoria y tira la app entera.
        bins = np.arange(valores.min() - 0.5, valores.max() + 1.5)
    else:
        bins = min(30, max(5, int(np.sqrt(valores.size))))
    conteos, bordes = np.histogram(valores, bins=bins)
    centros = (bordes[:-1] + bordes[1:]) / 2
    fig = go.Figure(go.Bar(x=centros, y=conteos, width=np.diff(bordes) * 0.94,
                           marker=dict(color=paletas.principal(), cornerradius=4), customdata=np.stack([bordes[:-1], bordes[1:]], axis=1),
                           hovertemplate="%{customdata[0]:,.2f} a %{customdata[1]:,.2f}: %{y} registros<extra></extra>"))
    mediana = float(np.median(valores))
    fig.add_vline(x=mediana, line_dash="dot", line_color="#eab308",
                  annotation_text=f"mediana {formato_numero(mediana)}", annotation_font_color="#ca8a04")
    fig.update_layout(yaxis_title="Registros", xaxis_title=col)
    mostrar(fig)


def linea_temporal(df: pd.DataFrame, col_fecha: str, col_valor: str | None, agregacion: str = "sum",
                   area: bool = True, key: str | None = None, pronostico: int = 0,
                   anomalias: bool = False) -> dict:
    """Evolución en el tiempo. Sin columna de valor, cuenta registros.

    Opcional: `pronostico` períodos hacia adelante (como la línea de "Previsión" del panel
    Análisis de Power BI) y marcar `anomalias` (puntos que se escapan de lo habitual).
    Devuelve un pequeño resumen para escribir debajo del gráfico.
    """
    info: dict = {}
    datos = df.dropna(subset=[col_fecha])
    if datos.empty:
        st.info("No hay fechas para graficar.")
        return info
    frecuencia, etiqueta = granularidad(datos[col_fecha])
    agrupado = datos.groupby(pd.Grouper(key=col_fecha, freq=frecuencia))
    if col_valor is None:
        serie = agrupado.size().rename(CONTEO).reset_index()
        y = CONTEO
    else:
        serie = agrupado[col_valor].agg(agregacion).reset_index()
        y = col_valor
    color = paletas.principal()
    fig = go.Figure(go.Scatter(
        x=serie[col_fecha], y=serie[y], mode="lines+markers", line=dict(width=2.5, color=color, shape="spline",
                                                                        smoothing=0.6),
        marker=dict(size=7, color=color, line=dict(width=2, color="white")),
        fill="tozeroy" if area else None, name=y,
        fillgradient=dict(type="vertical", colorscale=[[0, paletas.con_alfa(color, 0.0)], [0.5, paletas.con_alfa(color, 0.12)],
                                                         [1, paletas.con_alfa(color, 0.38)]]) if area else None))
    # Marcamos el pico para que salte a la vista.
    if len(serie) > 2 and serie[y].notna().any():
        pico = serie.loc[serie[y].idxmax()]
        fig.add_annotation(x=pico[col_fecha], y=pico[y], text=f"Pico: {formato_numero(pico[y])}",
                           showarrow=True, arrowhead=0, ay=-30)
    valores = serie.set_index(col_fecha)[y].astype(float)
    if anomalias:
        puntos = detectar_anomalias(valores)
        if not puntos.empty:
            fig.add_scatter(x=puntos.index, y=puntos.values, mode="markers", name="Fuera de lo habitual",
                            marker=dict(size=15, color="rgba(250,204,21,0.25)", line=dict(width=2.5, color="#eab308"),
                                        symbol="circle"),
                            hovertemplate="%{x|%d/%m/%Y}: %{y:,.2f} (fuera de lo habitual)<extra></extra>")
        info["anomalias"] = puntos
    if pronostico:
        futuro = pronosticar(valores, pronostico, frecuencia)
        if futuro is not None:
            ultimo = valores.dropna().tail(1)
            # La banda de confianza: "lo más probable es que caiga dentro de esta zona".
            # La banda nace en el último dato real y se abre hacia adelante.
            xs = list(ultimo.index) + list(futuro.index)
            altos, bajos = list(ultimo.values) + list(futuro["alto"]), list(ultimo.values) + list(futuro["bajo"])
            fig.add_scatter(x=xs + xs[::-1], y=altos + bajos[::-1], fill="toself", mode="lines",
                            line=dict(width=0), fillcolor="rgba(250,204,21,0.18)", name="Rango probable",
                            hoverinfo="skip")
            fig.add_scatter(x=list(ultimo.index) + list(futuro.index), y=list(ultimo.values) + list(futuro["valor"]),
                            mode="lines+markers", name="Pronóstico", line=dict(color="#eab308", width=2.5, dash="dot"),
                            marker=dict(size=7, color="#facc15", line=dict(width=2, color="white")),
                            hovertemplate="%{x|%d/%m/%Y}: %{y:,.2f} (pronóstico)<extra></extra>")
            info["pronostico"] = futuro
            info["etiqueta"] = etiqueta
    fig.update_layout(xaxis_title=f"{col_fecha} (por {etiqueta})", yaxis_title=y, hovermode="x unified")
    fig.update_yaxes(rangemode="tozero")  # el eje arranca en 0 para no exagerar las subidas y bajadas
    mostrar(fig, key=key)
    return info


def detectar_anomalias(valores: pd.Series, umbral: float = 2.0) -> pd.Series:
    """Puntos que se alejan más de `umbral` desvíos de su promedio móvil (los "raros" de la serie)."""
    valores = valores.dropna()
    if len(valores) < 6:
        return valores.iloc[0:0]
    base = valores.rolling(5, center=True, min_periods=3).median()
    residuo = valores - base
    desvio = residuo.std()
    if not desvio or pd.isna(desvio):
        return valores.iloc[0:0]
    return valores[residuo.abs() > umbral * desvio]


def pronosticar(valores: pd.Series, periodos: int, frecuencia: str) -> pd.DataFrame | None:
    """Pronóstico simple: tendencia lineal de los últimos 24 períodos con una banda del 95%.

    No es magia ni IA: es una regresión lineal (lo mismo que la "línea de tendencia" de Excel)
    proyectada hacia adelante. Sirve para ver hacia dónde va la serie, no para predecir el futuro exacto.
    """
    historia = valores.dropna().tail(24)
    if len(historia) < 6:
        return None
    x = np.arange(len(historia))
    pendiente, ordenada = np.polyfit(x, historia.to_numpy(), 1)
    desvio = float(np.std(historia.to_numpy() - (pendiente * x + ordenada), ddof=1))
    xs = np.arange(len(historia), len(historia) + periodos)
    estimado = pendiente * xs + ordenada
    margen = 1.96 * desvio * np.sqrt(1 + (xs - x.mean()) ** 2 / ((x - x.mean()) ** 2).sum())
    fechas = pd.date_range(historia.index[-1], periods=periodos + 1, freq=frecuencia)[1:]
    piso = 0 if historia.min() >= 0 else -np.inf  # si la serie nunca es negativa, el pronóstico tampoco
    return pd.DataFrame({"valor": np.maximum(estimado, piso), "bajo": np.maximum(estimado - margen, piso),
                         "alto": estimado + margen}, index=fechas)


def mapa_correlaciones(df: pd.DataFrame, numericas: list[str]) -> tuple[str, str, float] | None:
    """Matriz de correlación entre columnas numéricas. Devuelve el par más relacionado."""
    datos = df[numericas].dropna(how="all")
    if len(datos) > 50_000:
        datos = datos.sample(50_000, random_state=0)
    corr = datos.corr()
    fig = px.imshow(corr, text_auto=".2f", aspect="auto", zmin=-1, zmax=1, color_continuous_scale=DIVERGENTE)
    fig.update_layout(coloraxis_colorbar=dict(title="r", thickness=12))
    fig.update_xaxes(side="bottom")
    mostrar(fig, max(320, 46 * len(numericas) + 80))
    pares = corr.where(np.triu(np.ones(corr.shape, dtype=bool), k=1)).stack().dropna()
    if pares.empty:
        return None
    (a, b), valor = pares.abs().idxmax(), pares[pares.abs().idxmax()]
    return a, b, float(valor)


# ---------------------------------------------------------------- Formas compartidas
def estilo_polar() -> dict:
    """Ejes circulares discretos para el radar y la rosa."""
    linea = "rgba(128,128,128,.22)"
    return dict(bgcolor="rgba(0,0,0,0)", radialaxis=dict(gridcolor=linea, linecolor="rgba(0,0,0,0)", nticks=4, angle=90,
                                                         tickangle=90, tickfont_size=10),
                angularaxis=dict(gridcolor=linea, linecolor=linea, direction="clockwise", rotation=90))


def texto_legible(fig):
    """Treemap, sol y árbol: texto blanco u oscuro según el color de cada bloque."""
    fig.for_each_trace(lambda t: t.update(textfont_color=[paletas.tinta(c) if str(c).startswith("#") else "#ffffff"
                                                          for c in t.marker.colors]))
    return fig


def figura_flujo(df: pd.DataFrame, niveles: list[str], valor: str | None = None) -> go.Figure:
    """Diagrama de flujo (Sankey): cómo se reparte el total de una categoría a la siguiente.

    Las columnas de `niveles` tienen que venir agrupadas y como texto (ver `_agrupar_otros`).
    """
    nombres, tonos, indice = [], [], {}
    for n, col in enumerate(niveles):
        presentes = df[col].value_counts().index
        for nombre, color in paletas.mapa_colores(col, presentes).items():
            indice[(n, nombre)] = len(nombres)
            nombres.append(nombre)
            tonos.append(color)
    origen, destino, ancho, cintas = [], [], [], []
    for n, (desde, hasta) in enumerate(zip(niveles, niveles[1:])):
        grupos = df.groupby([desde, hasta])
        serie = grupos[valor].sum() if valor else grupos.size()
        for (a, b), v in serie[serie > 0].items():
            origen.append(indice[(n, a)])
            destino.append(indice[(n + 1, b)])
            ancho.append(v)
            cintas.append(paletas.con_alfa(tonos[indice[(n, a)]], 0.38))
    return go.Figure(go.Sankey(
        node=dict(label=nombres, color=tonos, pad=18, thickness=20, line_width=0,
                  hovertemplate="%{label}: %{value:,.2f}<extra></extra>"),
        link=dict(source=origen, target=destino, value=ancho, color=cintas,
                  hovertemplate="%{source.label} → %{target.label}: %{value:,.2f}<extra></extra>")))


# ---------------------------------------------------------------- Cruce de dos columnas
def tipos_de_grafico(tx: str, ty: str) -> list[str]:
    """Qué gráficos tienen sentido para cada combinación de tipos (x siempre categoría o fecha)."""
    if (tx, ty) == ("numericas", "numericas"):
        return ["Dispersión", "Densidad"]
    if (tx, ty) == ("categoricas", "numericas"):
        return ["Barras", "Puntos", "Radar", "Cajas", "Violín", "Treemap"]
    if (tx, ty) == ("fechas", "numericas"):
        return ["Línea", "Barras"]
    if (tx, ty) == ("fechas", "categoricas"):
        return ["Líneas", "Área apilada", "Columnas apiladas"]
    if (tx, ty) == ("categoricas", "categoricas"):
        return ["Matriz", "Barras apiladas", "Flujo", "Sol", "Treemap"]
    return []


def ordenar_cruce(x: str, y: str, tipos: dict[str, list[str]]) -> tuple[str, str, str, str]:
    """Categoría o fecha siempre va en el eje X; si vino al revés, las damos vuelta."""
    tx, ty = tipo_de(x, tipos), tipo_de(y, tipos)
    if (tx == "numericas" and ty in ("categoricas", "fechas")) or (tx == "categoricas" and ty == "fechas"):
        x, y, tx, ty = y, x, ty, tx
    return x, y, tx, ty


def grafico_cruce(df: pd.DataFrame, x: str, y: str, tipos: dict[str, list[str]], agregacion: str,
                  tipo_grafico: str | None = None):
    """Elige el gráfico según los tipos de las dos columnas elegidas."""
    x, y, tx, ty = ordenar_cruce(x, y, tipos)
    opciones = tipos_de_grafico(tx, ty)
    if not opciones:
        st.info("Esta combinación no se puede graficar. Probá con columnas numéricas, categóricas o de fecha.")
        return
    tipo_grafico = tipo_grafico if tipo_grafico in opciones else opciones[0]

    if tx == "numericas" and ty == "numericas":
        muestra = df[[x, y]].dropna()
        if muestra.empty:
            st.info("No hay filas con valores en las dos columnas.")
            return
        if len(muestra) > 5000 and tipo_grafico == "Dispersión":
            muestra = muestra.sample(5000, random_state=0)
            st.caption("Se muestran 5.000 puntos al azar para que el gráfico sea rápido.")
        if tipo_grafico == "Dispersión":
            fig = px.scatter(muestra, x=x, y=y, opacity=0.55, color_discrete_sequence=[paletas.principal()])
            fig.update_traces(marker_size=8, marker_line_width=1, marker_line_color="white")
            # Línea de tendencia (regresión lineal) calculada con numpy, sin librerías extra.
            if muestra[x].nunique() > 1:
                pendiente, ordenada = np.polyfit(muestra[x], muestra[y], 1)
                xs = np.linspace(muestra[x].min(), muestra[x].max(), 50)
                fig.add_scatter(x=xs, y=pendiente * xs + ordenada, mode="lines", name="Tendencia",
                                line=dict(color="#eab308", width=2.5, dash="dash"))
        else:
            fig = px.density_heatmap(muestra, x=x, y=y, nbinsx=30, nbinsy=30, color_continuous_scale=paletas.escala())
        mostrar(fig, 440)
        correlacion = muestra[x].corr(muestra[y])
        if pd.notna(correlacion):
            st.caption(f"Correlación entre **{x}** y **{y}**: **{_a_formato_ar(f'{correlacion:.2f}')}** "
                       "(1 = suben juntas, -1 = una sube y la otra baja, 0 = sin relación).")

    elif tx == "categoricas" and ty == "numericas":
        datos = df.assign(**{x: _agrupar_otros(df[x]).fillna("(vacío)").astype(str)})
        colores = paletas.mapa_colores(x, datos[x].unique())
        if tipo_grafico in ("Cajas", "Violín"):
            orden = datos.groupby(x)[y].median().sort_values(ascending=False).index.tolist()
            opciones_px = dict(x=x, y=y, color=x, category_orders={x: orden}, color_discrete_map=colores, points=False)
            fig = px.box(datos, **opciones_px) if tipo_grafico == "Cajas" else px.violin(datos, box=True, **opciones_px)
            if tipo_grafico == "Violín":
                fig.update_traces(spanmode="hard")  # la figura no se estira más allá de los datos reales
            fig.update_layout(showlegend=False)
            mostrar(fig, 440)
            st.caption("Cada caja muestra dónde está la mitad central de los valores; la línea es la mediana."
                       if tipo_grafico == "Cajas" else
                       "Donde la figura es más ancha hay más registros; la caja de adentro es la mitad central.")
        elif tipo_grafico == "Radar":
            resumen = datos.groupby(x)[y].agg(agregacion).sort_values(ascending=False).drop("Otros", errors="ignore")
            if len(resumen) < 3:
                st.info("El radar necesita al menos tres categorías.")
                return
            fig = go.Figure(go.Scatterpolar(
                r=[*resumen.values, resumen.iloc[0]], theta=[*resumen.index, resumen.index[0]], fill="toself",
                fillcolor=paletas.con_alfa(paletas.principal(), 0.22), line=dict(color=paletas.principal(), width=3),
                marker=dict(size=11, color=[colores[c] for c in [*resumen.index, resumen.index[0]]],
                            line=dict(width=2, color="white")), mode="lines+markers",
                hovertemplate="%{theta}: %{r:,.2f}<extra></extra>"))
            fig.update_layout(polar=estilo_polar(), showlegend=False)
            mostrar(fig, 460, margen=36)
        elif tipo_grafico == "Treemap":
            resumen = datos.groupby(x)[y].agg(agregacion).reset_index()
            resumen = resumen[resumen[y] > 0]
            fig = px.treemap(resumen, path=[x], values=y, color=x, color_discrete_map=colores)
            fig.update_traces(texttemplate="<b>%{label}</b><br>%{value:,.4~g}", marker_cornerradius=6)
            mostrar(texto_legible(fig), 440)
        else:
            resumen = datos.groupby(x)[y].agg(agregacion).reset_index().sort_values(y)
            etiquetas = [formato_numero(v) for v in resumen[y]]
            tonos = resumen[x].map(colores)
            if tipo_grafico == "Puntos":  # "lollipop": un punto grande al final de una línea fina
                fig = go.Figure(go.Bar(x=resumen[y], y=resumen[x], orientation="h", width=0.09, marker_color=tonos,
                                       hoverinfo="skip"))
                fig.add_scatter(x=resumen[y], y=resumen[x], mode="markers+text", text=[f"   {e}" for e in etiquetas],
                                textposition="middle right", cliponaxis=False,
                                marker=dict(size=20, color=tonos, line=dict(width=2, color="white")),
                                hovertemplate="%{y}: %{x:,.2f}<extra></extra>")
                fig.update_layout(showlegend=False, xaxis_title=y)
            else:
                fig = px.bar(resumen, x=y, y=x, orientation="h", text=etiquetas)
                fig.update_traces(marker_cornerradius=6, textposition="outside", cliponaxis=False, marker_color=tonos)
            fig.update_layout(yaxis_title=None)
            _espacio_etiquetas(fig, resumen[y])
            mostrar(fig, max(260, 34 * len(resumen) + 60))

    elif tx == "fechas" and ty == "numericas":
        if tipo_grafico == "Barras":
            datos = df.dropna(subset=[x])
            frecuencia, etiqueta = granularidad(datos[x])
            serie = datos.groupby(pd.Grouper(key=x, freq=frecuencia))[y].agg(agregacion).reset_index()
            fig = px.bar(serie, x=x, y=y, color_discrete_sequence=[paletas.principal()])
            fig.update_traces(marker_cornerradius=4)
            fig.update_layout(xaxis_title=f"{x} (por {etiqueta})")
            mostrar(fig, 420)
        else:
            linea_temporal(df, x, y, agregacion, key="cruce_linea")

    elif tx == "fechas" and ty == "categoricas":
        # Una línea por categoría (máximo 7 + "Otros", para no pasarnos de 8 colores).
        datos = df.dropna(subset=[x]).assign(**{y: _agrupar_otros(df[y], 7).fillna("(vacío)").astype(str)})
        frecuencia, etiqueta = granularidad(datos[x])
        serie = (datos.groupby([pd.Grouper(key=x, freq=frecuencia), y]).size()
                 .rename(CONTEO).reset_index())
        orden = datos[y].value_counts().index.tolist()
        grafico = {"Área apilada": px.area, "Columnas apiladas": px.bar}.get(tipo_grafico, px.line)
        fig = grafico(serie, x=x, y=CONTEO, color=y, category_orders={y: orden},
                      color_discrete_map=paletas.mapa_colores(y, orden))
        if tipo_grafico == "Líneas":
            fig.update_traces(line_width=2.5, mode="lines+markers", marker_size=6)
        fig.update_layout(xaxis_title=f"{x} (por {etiqueta})", hovermode="x unified")
        fig.update_yaxes(rangemode="tozero")
        mostrar(fig, 440)

    elif tx == "categoricas" and ty == "categoricas":
        datos = df.assign(**{x: _agrupar_otros(df[x]).fillna("(vacío)").astype(str),
                             y: _agrupar_otros(df[y]).fillna("(vacío)").astype(str)})
        if tipo_grafico == "Barras apiladas":
            conteo = datos.groupby([x, y]).size().rename(CONTEO).reset_index()
            fig = px.bar(conteo, x=x, y=CONTEO, color=y,
                         color_discrete_map=paletas.mapa_colores(y, conteo[y].unique()))
            fig.update_traces(marker_cornerradius=3)
            mostrar(fig, 440)
        elif tipo_grafico == "Flujo":
            mostrar(figura_flujo(datos, [x, y]), 460)
            st.caption("El ancho de cada cinta es la cantidad de registros que comparten las dos categorías.")
        elif tipo_grafico in ("Treemap", "Sol"):
            conteo = datos.groupby([x, y]).size().rename(CONTEO).reset_index()
            grafico = px.treemap if tipo_grafico == "Treemap" else px.sunburst
            fig = grafico(conteo, path=[x, y], values=CONTEO, color=x,
                          color_discrete_map=paletas.mapa_colores(x, conteo[x].unique()))
            if tipo_grafico == "Treemap":
                fig.update_traces(marker_cornerradius=6)
            fig.update_traces(marker_line=dict(color="rgba(255,255,255,.9)", width=1.5))
            mostrar(texto_legible(fig), 480)
        else:
            # Matriz de calor: cuántos registros hay en cada combinación (como una matriz de Power BI).
            tabla = pd.crosstab(datos[y], datos[x])
            fig = px.imshow(tabla, text_auto=True, aspect="auto", color_continuous_scale=paletas.escala())
            fig.update_layout(coloraxis_colorbar=dict(title="Registros", thickness=12))
            mostrar(fig, max(300, 40 * len(tabla) + 80))
