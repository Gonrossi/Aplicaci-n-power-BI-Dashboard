"""Visuales de análisis "tipo Power BI" que van un paso más allá del resumen.

- Pareto 80/20 ............ qué pocas categorías explican la mayor parte del total.
- Cascada de variación .... qué categorías explican la suba o baja entre dos períodos
                            (el visual "Cascada" / waterfall de Power BI).
- Calendario de calor ..... en qué días de la semana y meses se concentra la actividad.
- Árbol de descomposición . abrir un total por varias categorías a la vez, con clic para profundizar
                            (como el "Árbol de descomposición" de Power BI).
- Matriz dinámica ......... tabla dinámica con formato condicional (la "Matriz" de Power BI).

Cada función recibe el DataFrame filtrado, dibuja el gráfico y devuelve una frase con
la conclusión principal, para no dejar al usuario solo frente al gráfico.
"""
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from utils import paletas
from utils.graficos import (SIN_VALOR, _agrupar_otros, formato_numero,
                            formato_pct, granularidad, mostrar, texto_legible)
from utils.hallazgos import md

DIAS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
AMARILLO, AMARILLO_OSCURO, AZUL_OSCURO = "#facc15", "#eab308", "#1e3a8a"


def _medida(df: pd.DataFrame, grupos, medida: str, agregacion: str = "sum") -> pd.Series:
    """Agrupa y calcula la medida: cantidad de registros o suma/promedio de una columna."""
    agrupado = df.groupby(grupos, observed=True, dropna=False)
    return agrupado.size() if medida == SIN_VALOR else agrupado[medida].agg(agregacion)


def _nombre(medida: str) -> str:
    return "registros" if medida == SIN_VALOR else medida


# ---------------------------------------------------------------- Pareto 80/20
def pareto(df: pd.DataFrame, cat: str, medida: str, maximo: int = 25) -> str | None:
    """Barras ordenadas de mayor a menor + línea de % acumulado y la marca del 80%."""
    serie = _medida(df.assign(**{cat: df[cat].fillna("(vacío)").astype(str)}), cat, medida)
    serie = serie[serie > 0].sort_values(ascending=False)
    if len(serie) < 2:
        st.info("Hacen falta al menos dos categorías con valores positivos.")
        return None
    acumulado = serie.cumsum() / serie.sum()
    n_80 = int((acumulado < 0.8).sum()) + 1  # cuántas categorías hacen falta para llegar al 80%
    visibles = serie.head(maximo)
    colores = [paletas.principal() if i < n_80 else paletas.con_alfa(paletas.principal(), 0.35) for i in range(len(visibles))]
    fig = go.Figure()
    fig.add_bar(x=visibles.index, y=visibles.values, marker_color=colores, marker_cornerradius=5, name=_nombre(medida),
                hovertemplate="%{x}: %{y:,.2f}<extra></extra>")
    fig.add_scatter(x=visibles.index, y=acumulado.head(maximo).values * 100, yaxis="y2", mode="lines+markers",
                    name="% acumulado", line=dict(color=AMARILLO_OSCURO, width=2.5, shape="spline", smoothing=0.4),
                    marker=dict(size=7, color=AMARILLO, line=dict(width=2, color="white")),
                    hovertemplate="%{x}: %{y:.1f}% acumulado<extra></extra>")
    fig.add_hline(y=80, yref="y2", line_dash="dot", line_color="rgba(234,179,8,.7)",
                  annotation_text="80%", annotation_font_color=AMARILLO_OSCURO, annotation_position="top right")
    fig.update_layout(yaxis=dict(title=_nombre(medida)), xaxis_title=None, bargap=0.25,
                      yaxis2=dict(overlaying="y", side="right", range=[0, 105], ticksuffix="%", showgrid=False, dtick=20,
                                  title=None))
    mostrar(fig, 400)
    if len(serie) > maximo:
        st.caption(f"Se muestran las {maximo} primeras de {len(serie)} categorías.")
    if n_80 / len(serie) > 0.6:
        return (f"El peso está bastante repartido: hacen falta **{n_80} de {len(serie)}** valores de "
                f"**{md(cat)}** para llegar al 80% de {md(_nombre(medida))}. No hay un grupo chico que concentre todo.")
    return (f"**{n_80} de {len(serie)}** valores de **{md(cat)}** ({formato_pct(n_80 / len(serie))}) "
            f"explican el **80%** de {md(_nombre(medida))}. Las barras de color pleno son las que más pesan.")


# ---------------------------------------------------------------- Cascada (waterfall)
def cascada(df: pd.DataFrame, col_fecha: str, cat: str, medida: str, maximo: int = 7) -> str | None:
    """Del total del período anterior al del último período, barra por barra según la categoría."""
    datos = df.dropna(subset=[col_fecha])
    if datos.empty:
        st.info("No hay fechas para comparar períodos.")
        return None
    frecuencia, etiqueta = granularidad(datos[col_fecha])
    # Mismo agrupamiento por período que el gráfico de evolución (día, semana, mes o trimestre).
    periodo = {"D": "D", "W-MON": "W-SUN", "MS": "M", "QS": "Q"}[frecuencia]  # W-SUN = semanas de lunes a domingo
    datos = datos.assign(_periodo=datos[col_fecha].dt.to_period(periodo).dt.start_time)
    periodos = sorted(datos["_periodo"].unique())
    if len(periodos) < 2:
        st.info("Hacen falta al menos dos períodos para comparar.")
        return None
    anterior, ultimo = periodos[-2], periodos[-1]
    datos = datos[datos["_periodo"].isin([anterior, ultimo])]
    datos = datos.assign(**{cat: datos[cat].fillna("(vacío)").astype(str)})
    tabla = _medida(datos, [cat, "_periodo"], medida).unstack(fill_value=0).reindex(columns=[anterior, ultimo],
                                                                                    fill_value=0)
    cambio = (tabla[ultimo] - tabla[anterior]).sort_values(key=np.abs, ascending=False)
    if len(cambio) > maximo:  # las variaciones chicas se juntan en "Otros"
        cambio = pd.concat([cambio.head(maximo), pd.Series({"Otros": cambio.iloc[maximo:].sum()})])
    total_ant, total_ult = tabla[anterior].sum(), tabla[ultimo].sum()

    def nombre(p):
        p = pd.Timestamp(p)
        if etiqueta == "trimestre":
            return f"T{p.quarter} {p.year}"
        return f"{MESES[p.month - 1]} {p.year}" if etiqueta == "mes" else p.strftime("%d/%m/%Y")

    x = [nombre(anterior)] + cambio.index.tolist() + [nombre(ultimo)]
    y = [total_ant] + cambio.tolist() + [total_ult]
    fig = go.Figure(go.Waterfall(
        x=x, y=y, measure=["absolute"] + ["relative"] * len(cambio) + ["total"],
        text=[formato_numero(total_ant)] + [("+" if v > 0 else "") + formato_numero(v) for v in cambio]
        + [formato_numero(total_ult)], textposition="outside", cliponaxis=False, constraintext="none",
        textfont=dict(size=11),
        increasing=dict(marker=dict(color="#14b8a6")), decreasing=dict(marker=dict(color=AMARILLO)),
        totals=dict(marker=dict(color="#64748b")), connector=dict(line=dict(color="rgba(128,128,128,.35)", dash="dot")),
        hovertemplate="%{x}: %{y:,.2f}<extra></extra>"))
    fig.update_layout(showlegend=False, yaxis_title=None, xaxis_title=None)
    fig.update_yaxes(showticklabels=False)  # cada barra ya lleva su número
    techo = max(np.cumsum(y[:-1]).max(), total_ult, total_ant)
    fig.update_yaxes(range=[0 if min(np.cumsum(y[:-1]).min(), total_ult) >= 0 else None, techo * 1.15])
    mostrar(fig, 420)
    variacion = total_ult - total_ant
    principal = cambio.drop("Otros", errors="ignore")
    if principal.empty or variacion == 0:
        return None
    motor = principal.idxmax() if variacion > 0 else principal.idxmin()
    sentido = "creció" if variacion > 0 else "cayó"
    pct = f" ({formato_pct(variacion / abs(total_ant), 1)})" if total_ant else ""
    return (f"De {nombre(anterior)} a {nombre(ultimo)}, {md(_nombre(medida))} {sentido} "
            f"**{formato_numero(abs(variacion))}**{pct}. Lo que más empujó fue **{md(motor)}** "
            f"({'+' if principal[motor] > 0 else ''}{formato_numero(principal[motor])}).")


# ---------------------------------------------------------------- Calendario de calor
def calendario(df: pd.DataFrame, col_fecha: str, medida: str, agregacion: str = "sum") -> str | None:
    """Mapa de calor día de la semana × mes (o semana, si el rango es corto)."""
    datos = df.dropna(subset=[col_fecha])
    if datos.empty:
        st.info("No hay fechas para graficar.")
        return None
    dias_rango = (datos[col_fecha].max() - datos[col_fecha].min()).days
    if dias_rango <= 120:
        periodo = datos[col_fecha].dt.to_period("W-SUN").dt.start_time
        nombres = periodo.dt.strftime("%d/%m")
    else:
        periodo = datos[col_fecha].dt.to_period("M").dt.start_time
        nombres = periodo.map(lambda p: f"{MESES[p.month - 1]} {str(p.year)[2:]}")
    datos = datos.assign(_dia=datos[col_fecha].dt.dayofweek, _periodo=periodo, _nombre=nombres)
    tabla = _medida(datos, ["_dia", "_periodo"], medida, agregacion).unstack()
    tabla = tabla.reindex(index=range(7)).iloc[:, -24:]  # como mucho los últimos 24 meses/semanas
    etiquetas = datos.drop_duplicates("_periodo").set_index("_periodo")["_nombre"]
    fig = go.Figure(go.Heatmap(
        z=tabla.values, x=[etiquetas[c] for c in tabla.columns], y=DIAS, xgap=3, ygap=3,
        colorscale=[[0, paletas.con_alfa(paletas.principal(), 0.08)], [0.5, paletas.con_alfa(paletas.principal(), 0.5)],
                    [1, paletas.principal()]],
        hovertemplate="%{y} · %{x}: %{z:,.2f}<extra></extra>", colorbar=dict(thickness=12, outlinewidth=0)))
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(showgrid=False, type="category")
    mostrar(fig, 330)
    por_dia = _medida(datos, "_dia", medida, agregacion)
    if por_dia.empty or por_dia.isna().all():
        return None
    mejor, peor = int(por_dia.idxmax()), int(por_dia.idxmin())
    nombres_largos = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
    return (f"El día más fuerte es el **{nombres_largos[mejor]}** ({formato_numero(por_dia.max())}) "
            f"y el más flojo, el **{nombres_largos[peor]}** ({formato_numero(por_dia.min())}).")


# ---------------------------------------------------------------- Árbol de descomposición
def descomposicion(df: pd.DataFrame, niveles: list[str], medida: str, forma: str = "Árbol") -> str | None:
    """Abre el total por varias categorías en cadena. Clic en un bloque para profundizar, clic al centro para volver."""
    if not niveles:
        st.info("Elegí al menos una categoría para abrir el total.")
        return None
    datos = df.assign(**{c: _agrupar_otros(df[c], 8).fillna("(vacío)").astype(str) for c in niveles})
    resumen = _medida(datos, niveles, medida).rename("valor").reset_index()
    resumen = resumen[resumen["valor"] > 0]
    if resumen.empty:
        st.info("No hay valores positivos para repartir.")
        return None
    argumentos = dict(path=[px.Constant("Total")] + niveles, values="valor", color=niveles[0],
                      color_discrete_map={**paletas.mapa_colores(niveles[0], resumen[niveles[0]].unique()),
                                          "(?)": AZUL_OSCURO})
    if forma == "Sol":
        fig = px.sunburst(resumen, **argumentos)
        fig.update_traces(insidetextorientation="radial")
    else:
        fig = px.icicle(resumen, **argumentos)  # horizontal: se lee como el árbol de Power BI
        fig.update_traces(tiling=dict(orientation="h"))
    # Se ven 2 niveles por vez (más sería ilegible); con un clic se baja al siguiente.
    fig.update_traces(maxdepth=3)
    fig.update_traces(texttemplate="<b>%{label}</b><br>%{value:,.0f} · %{percentRoot:.0%}",
                      hovertemplate="%{id}<br>%{value:,.2f} (%{percentRoot:.1%} del total)<extra></extra>",
                      marker_line=dict(color="rgba(255,255,255,.9)", width=1.5))
    mostrar(texto_legible(fig), 520)
    con_nombre = resumen[~resumen[niveles].isin(["Otros", "(vacío)"]).any(axis=1)]  # "Otros" no dice nada
    hoja = (con_nombre if not con_nombre.empty else resumen).sort_values("valor", ascending=False).iloc[0]
    camino = " › ".join(md(hoja[c]) for c in niveles)
    return (f"La combinación que más aporta es **{camino}**, con {formato_numero(hoja['valor'])} "
            f"({formato_pct(hoja['valor'] / resumen['valor'].sum(), 1)} del total).")


# ---------------------------------------------------------------- Matriz dinámica
def _color(valor: float, minimo: float, maximo: float) -> str:
    """Más valor, color más intenso (formato condicional de 'escala de colores')."""
    if pd.isna(valor) or maximo == minimo:
        return ""
    t = (valor - minimo) / (maximo - minimo)
    # El color principal con transparencia: se ve bien tanto en modo claro como en oscuro.
    fondo = f"background-color: {paletas.con_alfa(paletas.principal(), round(0.06 + 0.84 * t, 2))}"
    return fondo + ("; color: #ffffff" if t > 0.5 else "")


def matriz(df: pd.DataFrame, filas: str, columnas: str | None, medida: str, agregacion: str) -> pd.DataFrame | None:
    """pd.pivot_table con totales y escala de colores. Equivale a la Matriz de Power BI."""
    datos = df.assign(**{c: _agrupar_otros(df[c], 15).fillna("(vacío)").astype(str) for c in [filas, columnas] if c})
    if medida == SIN_VALOR:
        datos = datos.assign(_uno=1)
        valor, agregacion = "_uno", "sum"
    else:
        valor = medida
    tabla = pd.pivot_table(datos, index=filas, columns=columnas, values=valor, aggfunc=agregacion, margins=True,
                           margins_name="Total", observed=True)
    if tabla.empty:
        st.info("No hay datos para armar la matriz.")
        return None
    if agregacion == "sum":
        tabla = tabla.fillna(0)  # una combinación que no existe suma 0 (para promedios queda vacía)
    if columnas is None:
        tabla.columns = [_nombre(medida)]
    # Ordenamos por el total (de mayor a menor), dejando la fila Total al final.
    columna_orden = "Total" if "Total" in tabla.columns else tabla.columns[0]
    cuerpo = tabla.drop(index="Total", errors="ignore").sort_values(columna_orden, ascending=False)
    tabla = pd.concat([cuerpo, tabla.loc[["Total"]]]) if "Total" in tabla.index else cuerpo
    interior = cuerpo.drop(columns="Total", errors="ignore")
    minimo, maximo = np.nanmin(interior.to_numpy(dtype=float)), np.nanmax(interior.to_numpy(dtype=float))

    def pintar(tabla_estilo: pd.DataFrame) -> pd.DataFrame:
        estilos = tabla_estilo.map(lambda v: _color(v, minimo, maximo))
        if "Total" in estilos.index:
            estilos.loc["Total"] = "font-weight: 700"
        if "Total" in estilos.columns and columnas is not None:
            estilos["Total"] = "font-weight: 700"
        return estilos

    estilo = tabla.style.apply(pintar, axis=None).format(lambda v: formato_numero(v) if pd.notna(v) else "—")
    st.dataframe(estilo, width="stretch", height=min(35 * (len(tabla) + 1) + 3, 600))
    return tabla
