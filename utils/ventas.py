"""Sección Ventas: los visuales que usan los tableros comerciales, armados solos desde el CSV.

- Meta del período ..... velocímetro con el avance contra un objetivo (visual "Medidor" de Power BI).
- Podio ................ ranking de vendedores, clientes o la categoría que elijas.
- Vitrina .............. una tarjeta ilustrada por rubro o producto, con botón para filtrar.
- Mapa de burbujas ..... volumen contra valor promedio, para ver quién vende mucho y quién vende caro.
- Estacionalidad ....... rosa con los meses o los días más fuertes.
- Carrera .............. cómo cambia el puesto de cada uno período a período ("cinta" de Power BI).
- Flujo ................ cómo se reparte el total entre categorías (Sankey).
- Embudo ............... solo si hay una columna de etapas (prospecto, propuesta, ganada…).

Funciona con cualquier CSV: si no hay ventas, usa la columna numérica principal o cuenta registros.
"""
import re
from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from utils import ilustraciones, paletas
from utils.analisis import DIAS, MESES
from utils.columnas import es_link_imagen
from utils.graficos import (SIN_VALOR, _agrupar_otros, estilo_polar, figura_flujo, formato_numero, formato_pct,
                            granularidad, mostrar, seccion)
from utils.hallazgos import md

_ES_VENTA = re.compile(r"total|importe|monto|venta|ingreso|facturac|revenue|amount|sales", re.I)
_PERSONAS = re.compile(r"vended|asesor|ejecutiv|represent|emplead|seller|salesperson|agente|cliente|customer|\brep\b", re.I)
_LUGARES = re.compile(r"region|región|zona|provincia|ciudad|pais|país|sucursal|local|tienda|store|country|city|state", re.I)
_ETAPAS = re.compile(r"etapa|stage|fase|embudo|funnel|pipeline|estado|status", re.I)


def es_venta(columna: str | None) -> bool:
    """¿El nombre de la columna suena a plata vendida?"""
    return bool(columna and _ES_VENTA.search(columna))


# ---------------------------------------------------------------- Cálculos
def _texto(df: pd.DataFrame, col: str) -> pd.DataFrame:
    return df.assign(**{col: df[col].fillna("(vacío)").astype(str)})


def _total(df: pd.DataFrame, grupos, medida: str) -> pd.Series:
    """Suma de la medida (o cantidad de registros) por grupo."""
    agrupado = df.groupby(grupos)
    return agrupado.size() if medida == SIN_VALOR else agrupado[medida].sum()


def _nombre(medida: str) -> str:
    return "registros" if medida == SIN_VALOR else medida


def _por_periodo(df: pd.DataFrame, col_fecha: str, medida: str) -> tuple[pd.Series, str]:
    datos = df.dropna(subset=[col_fecha])
    frecuencia, etiqueta = granularidad(datos[col_fecha])
    return _total(datos, pd.Grouper(key=col_fecha, freq=frecuencia), medida), etiqueta


def nombre_periodo(fecha: pd.Timestamp, etiqueta: str) -> str:
    if etiqueta == "trimestre":
        return f"T{fecha.quarter} {fecha.year}"
    return f"{MESES[fecha.month - 1]} {fecha.year}" if etiqueta == "mes" else fecha.strftime("%d/%m/%Y")


def _sugerir(categoricas: list[str], patron: re.Pattern, alternativa: int = 0) -> str:
    return next((c for c in categoricas if patron.search(c)), categoricas[alternativa])


# ---------------------------------------------------------------- Meta del período
def meta(df: pd.DataFrame, col_fecha: str, medida: str, prefijo: str):
    """Velocímetro: el último período contra una meta automática (se ajusta a los filtros) o fija."""
    serie, etiqueta = _por_periodo(df, col_fecha, medida)
    if len(serie) < 2:
        st.info("Hacen falta al menos dos períodos para armar la meta.", icon=":material/info:")
        return
    actual, previos = float(serie.iloc[-1]), serie.iloc[:-1].tail(3)
    c1, c2 = st.columns([3, 2], vertical_alignment="bottom")
    modo = c1.segmented_control("Meta", ["Automática", "Fija"], default="Automática", required=True,
                                key=f"{prefijo}meta_modo",
                                help="Automática: el promedio de los 3 períodos anteriores más un porcentaje de "
                                     "crecimiento. Se recalcula cuando filtrás. Fija: el número que vos escribas.")
    base = float(previos.mean())
    if modo == "Automática":
        crecimiento = c2.number_input("Crecer (%)", -50, 200, 10, 5, key=f"{prefijo}meta_pct")
        objetivo = base * (1 + crecimiento / 100)
    else:
        objetivo = c2.number_input("Valor", min_value=0.0, value=round(max(base, 0) * 1.1, 0), step=1000.0, format="%.0f",
                                   key=f"{prefijo}meta_valor_{medida}")
    if objetivo <= 0:
        st.info("La meta tiene que ser mayor que cero.", icon=":material/info:")
        return
    avance = actual / objetivo
    techo = max(1.25, min(avance * 1.1, 3))
    color = "#0aa84f" if avance >= 1 else "#f2a600" if avance >= 0.8 else "#dc3c3d"
    fig = go.Figure(go.Indicator(
        mode="gauge+number", value=avance * 100, number=dict(suffix="%", valueformat=".0f", font_size=52),
        gauge=dict(shape="angular", bar=dict(color=color, thickness=0.75), borderwidth=0,
                   bgcolor="rgba(128,128,128,.14)",
                   axis=dict(range=[0, techo * 100], tickvals=[0, 50, 100], ticktext=["0%", "50%", "Meta"],
                             tickfont_size=12),
                   threshold=dict(line=dict(color=paletas.color_texto(), width=4), thickness=0.95, value=100))))
    seccion("Avance de la meta")
    mostrar(fig, 250, margen=28)
    estado = "🏆 ¡Meta cumplida!" if avance >= 1 else "⏳ Cerca de la meta." if avance >= 0.8 else "🚨 Lejos de la meta."
    diferencia = (f"la superaste por **{formato_numero(actual - objetivo)}**" if avance >= 1
                  else f"faltan **{formato_numero(objetivo - actual)}**")
    cuando = {"semana": "la semana del ", "día": "el día "}.get(etiqueta, "") + nombre_periodo(serie.index[-1], etiqueta)
    st.markdown(f"**{estado}** En {cuando} hubo **{formato_numero(actual)}** de "
                f"{md(_nombre(medida))} sobre una meta de {formato_numero(objetivo)}: {diferencia}.")
    if etiqueta in ("mes", "trimestre"):
        cierre = serie.index[-1].to_period("M" if etiqueta == "mes" else "Q").end_time
        if (cierre - df[col_fecha].max()).days > 3:
            st.caption(f":material/hourglass_top: El último dato es del {df[col_fecha].max():%d/%m/%Y}: "
                       f"puede que el {etiqueta} todavía no haya terminado.")


# ---------------------------------------------------------------- Podio
def _iniciales(nombre: str) -> str:
    palabras = re.findall(r"\w+", nombre)
    return "".join(p[0] for p in palabras[:2]).upper() or "?"


def _avatar(nombre: str, color: str) -> str:
    return (f'<span class="avatar" style="background:{color};color:{paletas.tinta(color)}">'
            f"{escape(_iniciales(nombre))}</span>")


def podio(df: pd.DataFrame, dimension: str, medida: str, col_fecha: str | None):
    """Los tres primeros en un podio y el resto en una lista con barras."""
    datos = _texto(df, dimension)
    ranking = _total(datos[datos[dimension] != "(vacío)"], dimension, medida).sort_values(ascending=False)
    ranking = ranking[ranking > 0]
    if ranking.empty:
        st.info("No hay valores positivos para armar el ranking.", icon=":material/info:")
        return
    total, colores = ranking.sum(), paletas.mapa_colores(dimension, ranking.index)
    cambio = {}
    if col_fecha and df[col_fecha].notna().any():  # variación del último período contra el anterior
        _, etiqueta = _por_periodo(df, col_fecha, medida)
        frecuencia, _ = granularidad(df[col_fecha].dropna())
        tabla = _total(datos.dropna(subset=[col_fecha]), [pd.Grouper(key=col_fecha, freq=frecuencia), dimension],
                       medida).unstack(fill_value=0)
        if len(tabla) >= 2:
            cambio = {c: (tabla[c].iloc[-1] - tabla[c].iloc[-2]) / tabla[c].iloc[-2]
                      for c in tabla.columns if tabla[c].iloc[-2] > 0}

    def variacion(nombre: str) -> str:
        if nombre not in cambio:
            return ""
        sube = cambio[nombre] >= 0
        return (f'<span class="var {"sube" if sube else "baja"}" title="Contra el período anterior ({etiqueta})">'
                f'{"▲" if sube else "▼"} {formato_pct(abs(cambio[nombre]))}</span>')

    escalones = []
    for puesto in (2, 1, 3):  # el primero va al centro
        if puesto > len(ranking):
            continue
        nombre, valor = str(ranking.index[puesto - 1]), ranking.iloc[puesto - 1]
        escalones.append(
            f'<div class="escalon p{puesto}"><div class="medalla">{"🥇🥈🥉"[puesto - 1]}</div>'
            f'{_avatar(nombre, colores[nombre])}<div class="quien" title="{escape(nombre)}">{escape(nombre)}</div>'
            f'<div class="cuanto">{formato_numero(valor)}</div>{variacion(nombre)}'
            f'<div class="base" style="background:linear-gradient(180deg,{colores[nombre]},'
            f'{paletas.con_alfa(colores[nombre], 0.55)});color:{paletas.tinta(colores[nombre])}">{puesto}</div></div>')
    filas = []
    for puesto, (nombre, valor) in enumerate(ranking.iloc[3:8].items(), start=4):
        nombre = str(nombre)
        filas.append(f'<div class="puesto"><span class="n">{puesto}</span>{_avatar(nombre, colores[nombre])}'
                     f'<span class="quien">{escape(nombre)}</span><span class="pista"><span style="width:'
                     f'{100 * valor / ranking.iloc[0]:.0f}%;background:{colores[nombre]}"></span></span>'
                     f'<span class="cuanto">{formato_numero(valor)}</span>{variacion(nombre)}</div>')
    st.html(f'<div class="podio">{"".join(escalones)}</div>{"".join(filas)}')
    pie = f"**{md(ranking.index[0])}** lidera con el {formato_pct(ranking.iloc[0] / total)} del total."
    if len(ranking) > 8:
        pie += f" Se muestran 8 de {len(ranking)}."
    if cambio:
        pie += f" Las flechas comparan el último período ({etiqueta}) con el anterior."
    st.caption(pie)


# ---------------------------------------------------------------- Vitrina
def columna_fotos(df: pd.DataFrame, otras: list[str]) -> str | None:
    """La primera columna con links a imágenes, si el archivo trae una."""
    return next((c for c in otras if es_link_imagen(df[c])), None)


def sugerir_vitrina(df: pd.DataFrame, categoricas: list[str]) -> str:
    """La categoría que más valores con dibujo propio tiene (rubros, productos…)."""
    def reconocidos(col):
        valores = df[col].dropna().unique()
        return sum(ilustraciones.rubro(v) is not None for v in valores) / max(len(valores), 1)
    return max(categoricas, key=reconocidos)


def vitrina(df: pd.DataFrame, col: str, medida: str, fotos: str | None, al_elegir, prefijo: str, maximo: int = 8):
    """Una tarjeta con imagen por categoría. La imagen es una foto del CSV, si hay, o un dibujo según el rubro."""
    datos = df.dropna(subset=[col]).assign(**{col: lambda d: d[col].astype(str)})
    serie = _total(datos, col, medida).sort_values(ascending=False)
    if serie.empty:
        st.info("No hay valores para mostrar.", icon=":material/info:")
        return
    total, registros = serie.sum(), datos[col].value_counts()
    colores = paletas.mapa_colores(col, serie.index)
    por_fila = 4
    visibles = serie.head(maximo)
    for inicio in range(0, len(visibles), por_fila):
        for i, contenedor in enumerate(st.columns(por_fila), start=inicio):
            if i >= len(visibles):
                continue
            nombre, valor = visibles.index[i], visibles.iloc[i]
            imagen = None
            if fotos:
                links = datos.loc[datos[col] == nombre, fotos].dropna()
                imagen = str(links.iloc[0]) if not links.empty else None
            if imagen is None:
                imagen = ilustraciones.dibujo(ilustraciones.rubro(nombre) or
                                              ("lugar" if _LUGARES.search(col) else "caja"))
            participacion = valor / total if total else 0
            with contenedor, st.container(key=f"vitrina_{i}"):
                st.html(f'<div class="producto" style="--c:{colores[nombre]}"><div class="foto">'
                        f'<img src="{escape(imagen, quote=True)}" alt=""></div>'
                        f'<div class="nombre">{escape(nombre)}</div><div class="valor">{formato_numero(valor)}</div>'
                        f'<div class="pista"><span style="width:{max(0, min(100, 100 * participacion)):.0f}%"></span></div>'
                        f'<div class="detalle">{formato_pct(participacion)} del total · '
                        f'{formato_numero(registros[nombre])} registros</div></div>')
                st.button("Ver solo esto", key=f"{prefijo}vitrina_{col}_{i}", icon=":material/filter_alt:", width="stretch",
                          on_click=al_elegir, args=(nombre,))
    if len(serie) > maximo:
        st.caption(f"Se muestran {maximo} de {len(serie)}.")


# ---------------------------------------------------------------- Burbujas
def burbujas(df: pd.DataFrame, col: str, medida: str) -> str | None:
    """Cantidad de registros (x) contra promedio por registro (y); el tamaño es el total."""
    if medida == SIN_VALOR:
        st.info("Elegí una medida numérica para comparar volumen contra valor promedio.", icon=":material/info:")
        return None
    datos = _texto(df, col).dropna(subset=[medida])
    resumen = datos.groupby(col)[medida].agg(["count", "mean", "sum"])
    resumen = resumen[resumen["sum"] > 0].sort_values("sum", ascending=False).head(15)
    if len(resumen) < 2:
        st.info("Hacen falta al menos dos categorías con valores positivos.", icon=":material/info:")
        return None
    colores = paletas.mapa_colores(col, resumen.index)
    # Los nombres se alternan a derecha e izquierda según la altura, para que no se pisen entre vecinos.
    # En los bordes van siempre hacia adentro, para que no se corten.
    altura = resumen["mean"].rank(method="first").astype(int)
    ancho = (resumen["count"].max() - resumen["count"].min()) or 1
    lugar = (resumen["count"] - resumen["count"].min()) / ancho
    posiciones = ["middle right" if x < 0.2 or (x <= 0.8 and n % 2) else "middle left" for x, n in zip(lugar, altura)]
    fig = go.Figure(go.Scatter(
        x=resumen["count"], y=resumen["mean"], mode="markers+text", text=resumen.index, textposition=posiciones,
        cliponaxis=False, textfont=dict(size=12, color=paletas.color_texto()),
        marker=dict(size=resumen["sum"], sizemode="area", sizeref=2 * resumen["sum"].max() / 58 ** 2, sizemin=9,
                    color=[colores[c] for c in resumen.index], opacity=0.88, line=dict(width=2, color="white")),
        customdata=resumen["sum"],
        hovertemplate="<b>%{text}</b><br>%{x} registros<br>Promedio: %{y:,.2f}<br>Total: %{customdata:,.2f}<extra></extra>"))
    x_medio, y_medio = resumen["count"].mean(), resumen["mean"].mean()
    guia = dict(line_dash="dash", line_color="rgba(128,128,128,.5)", line_width=1.5)
    fig.add_vline(x=x_medio, **guia)
    fig.add_hline(y=y_medio, **guia)

    def rango(s):
        aire = (s.max() - s.min()) * 0.28 or abs(s.max()) * 0.2
        return [s.min() - aire, s.max() + aire]

    fig.update_xaxes(title="Cantidad de registros", range=rango(resumen["count"]))
    fig.update_yaxes(title=f"Promedio de {medida}", range=rango(resumen["mean"]))
    mostrar(fig, 400)
    estrellas = resumen[(resumen["count"] >= x_medio) & (resumen["mean"] >= y_medio)].index.tolist()
    if estrellas:
        return (f"Arriba a la derecha (muchos registros y promedio alto): **{', '.join(md(e) for e in estrellas[:3])}**. "
                "Las líneas punteadas son el promedio de cada eje.")
    return "Nadie combina muchos registros con un promedio alto. Las líneas punteadas son el promedio de cada eje."


# ---------------------------------------------------------------- Estacionalidad
def rosa(df: pd.DataFrame, col_fecha: str, medida: str, por: str) -> str | None:
    """Pétalos por mes o por día de la semana: cuanto más largo, más fuerte."""
    datos = df.dropna(subset=[col_fecha])
    # Primero el total de cada mes (o día) real y después el promedio: así un año incompleto no distorsiona.
    if por == "Mes":
        totales = _total(datos, datos[col_fecha].dt.to_period("M"), medida)
        serie = totales.groupby(totales.index.month).mean().reindex(range(1, 13), fill_value=0)
        etiquetas = MESES
        grupos = [(f"T{t + 1}", range(t * 3, t * 3 + 3)) for t in range(4)]
    else:
        totales = _total(datos, datos[col_fecha].dt.normalize(), medida)
        serie = totales.groupby(totales.index.dayofweek).mean().reindex(range(7), fill_value=0)
        etiquetas = DIAS
        grupos = [("Lunes a viernes", range(5)), ("Fin de semana", range(5, 7))]
    if serie.max() <= 0:
        st.info("No hay valores positivos para graficar.", icon=":material/info:")
        return None
    fig = go.Figure()
    for (nombre, posiciones), color in zip(grupos, paletas.colores()):
        fig.add_barpolar(r=[serie.iloc[p] for p in posiciones], theta=[etiquetas[p] for p in posiciones], name=nombre,
                         marker=dict(color=color, line=dict(color="white", width=2)), opacity=0.92,
                         hovertemplate="%{theta}: %{r:,.2f}<extra></extra>")
    polar = estilo_polar()
    polar["radialaxis"] |= dict(showticklabels=False, ticks="")  # el valor exacto aparece al pasar el mouse
    polar["angularaxis"] |= dict(categoryorder="array", categoryarray=etiquetas)
    fig.update_layout(polar=polar, legend=dict(orientation="h", y=-0.08, x=0.5, xanchor="center"))
    mostrar(fig, 400, margen=30)
    con_datos = serie[serie > 0]
    mejor, peor = (etiquetas[serie.index.get_loc(i)] for i in (con_datos.idxmax(), con_datos.idxmin()))
    unidad = "mes" if por == "Mes" else "día"
    return (f"El {unidad} más fuerte es **{mejor}** ({formato_numero(con_datos.max())} en promedio) y el más flojo, "
            f"**{peor}** ({formato_numero(con_datos.min())}).")


# ---------------------------------------------------------------- Carrera de posiciones
def carrera(df: pd.DataFrame, col_fecha: str, col: str, medida: str, maximo: int = 6) -> str | None:
    """El puesto de cada uno en cada período. Las líneas que se cruzan son cambios de liderazgo."""
    datos = _texto(df, col).dropna(subset=[col_fecha])
    lideres = _total(datos, col, medida).nlargest(maximo).index
    datos = datos[datos[col].isin(lideres)]
    if len(lideres) < 2 or datos.empty:
        st.info("Hacen falta al menos dos categorías para compararlas.", icon=":material/info:")
        return None
    frecuencia, etiqueta = granularidad(datos[col_fecha])
    tabla = _total(datos, [pd.Grouper(key=col_fecha, freq=frecuencia), col], medida).unstack(fill_value=0).tail(12)
    if len(tabla) < 2:
        st.info("Hacen falta al menos dos períodos.", icon=":material/info:")
        return None
    puestos = tabla.rank(axis=1, ascending=False, method="first").astype(int)
    x = [nombre_periodo(p, etiqueta) for p in tabla.index]
    colores = paletas.mapa_colores(col, lideres)
    fig = go.Figure()
    for nombre in puestos.iloc[-1].sort_values().index:
        color = colores[nombre]
        fig.add_scatter(x=x, y=puestos[nombre], mode="lines+markers+text", name=nombre, text=puestos[nombre],
                        textposition="middle center", textfont=dict(color=paletas.tinta(color), size=12),
                        line=dict(color=color, width=5, shape="spline", smoothing=0.7),
                        marker=dict(size=25, color=color, line=dict(width=2, color="white")), customdata=tabla[nombre],
                        cliponaxis=False,
                        hovertemplate=f"<b>{escape(nombre)}</b> · %{{x}}<br>Puesto %{{y}}: %{{customdata:,.2f}}<extra></extra>")
        fig.add_annotation(x=x[-1], y=puestos[nombre].iloc[-1], text=f"<b>{escape(nombre)}</b>", showarrow=False,
                           xanchor="left", xshift=20)
    fig.update_yaxes(autorange=False, range=[len(lideres) + 0.6, 0.4], showticklabels=False, showgrid=False)
    fig.update_xaxes(type="category", range=[-0.4, len(x) - 1 + max(0.9, len(x) * 0.12)])
    fig.update_layout(showlegend=False)
    mostrar(fig, 90 + 52 * len(lideres))
    primeros = puestos.idxmin(axis=1)
    veces = primeros.value_counts()
    return (f"**{md(veces.index[0])}** salió primero en {veces.iloc[0]} de {len(tabla)} períodos. "
            f"En el último ({x[-1]}) ganó **{md(primeros.iloc[-1])}**.")


# ---------------------------------------------------------------- Embudo
def columna_etapas(categoricas: list[str]) -> str | None:
    return next((c for c in categoricas if _ETAPAS.search(c)), None)


def embudo(df: pd.DataFrame, col: str) -> str | None:
    """Cantidad de registros por etapa, de la más poblada a la menos."""
    serie = df[col].dropna().astype(str).value_counts().head(8)
    if len(serie) < 2:
        st.info("Hacen falta al menos dos etapas.", icon=":material/info:")
        return None
    tonos = [paletas.con_alfa(paletas.principal(), 1 - 0.09 * i) for i in range(len(serie))]
    fig = go.Figure(go.Funnel(y=serie.index, x=serie.values, marker=dict(color=tonos, line_width=0),
                              textinfo="value+percent initial", connector=dict(fillcolor="rgba(128,128,128,.12)"),
                              hovertemplate="%{y}: %{x} registros<extra></extra>"))
    mostrar(fig, 80 + 56 * len(serie))
    return (f"De **{md(serie.index[0])}** a **{md(serie.index[-1])}** queda el "
            f"**{formato_pct(serie.iloc[-1] / serie.iloc[0], 1)}**. Las etapas van de mayor a menor cantidad.")


# ---------------------------------------------------------------- Página completa
def _titulo(texto: str, detalle: str):
    st.markdown(f"##### {texto}")
    st.caption(detalle)


def _conclusion(texto: str | None):
    if texto:
        st.markdown(f":material/lightbulb: {texto}")


def pagina(df: pd.DataFrame, tipos: dict[str, list[str]], principal: str | None, prefijo: str, al_filtrar):
    """Arma la sección. `al_filtrar(columna, valor)` aplica un filtro en la barra lateral."""
    categoricas, numericas = tipos["categoricas"], tipos["numericas"]
    col_fecha = next((c for c in tipos["fechas"] if df[c].notna().any()), None)
    if not categoricas and not col_fecha:
        st.info("Para esta sección hace falta al menos una columna categórica o de fecha.", icon=":material/info:")
        return
    opciones = [SIN_VALOR] + numericas
    c1, c2 = st.columns(2)
    medida = c1.selectbox("¿Qué medimos?", opciones, index=opciones.index(principal) if principal in opciones else 0,
                          key=f"{prefijo}ventas_medida")
    dimension = None
    if categoricas:
        sugerida = _sugerir(categoricas, _PERSONAS, -1)
        dimension = c2.selectbox("¿A quién comparamos?", categoricas, index=categoricas.index(sugerida),
                                 key=f"{prefijo}ventas_dimension")

    if col_fecha and dimension:
        izquierda, derecha = st.columns([2, 3])
    else:
        izquierda = derecha = st.container()
    if col_fecha:
        with izquierda, st.container(key="card_v1", height="stretch"):
            _titulo("🎯 Meta del período", "¿Cómo viene el último período contra el objetivo?")
            meta(df, col_fecha, medida, prefijo)
    if dimension:
        with derecha, st.container(key="card_v2", height="stretch"):
            _titulo(f"🏆 Podio por {md(dimension)}", "Quién aporta más con los filtros actuales.")
            podio(df, dimension, medida, col_fecha)

        with st.container(key="card_v3"):
            cabecera, control = st.columns([3, 1], vertical_alignment="bottom")
            with cabecera:
                _titulo("🛍️ Vitrina", "Tocá «Ver solo esto» para filtrar todo el tablero. Si tu archivo trae una columna "
                                     "con links a fotos, se muestran acá.")
            sugerida = sugerir_vitrina(df, categoricas)
            col_vitrina = control.selectbox("Mostrar", categoricas, index=categoricas.index(sugerida),
                                            key=f"{prefijo}vitrina_col")
            vitrina(df, col_vitrina, medida, columna_fotos(df, tipos["otras"]),
                    lambda valor: al_filtrar(col_vitrina, valor), prefijo)

    izquierda, derecha = st.columns(2) if col_fecha and dimension else (st.container(), st.container())
    if dimension:
        with izquierda, st.container(key="card_v4", height="stretch"):
            _titulo("🫧 Volumen contra valor", "A la derecha, más registros. Arriba, promedio más alto. "
                                              "Burbuja más grande, mayor total.")
            seccion(f"Volumen contra valor por {dimension}")
            _conclusion(burbujas(df, dimension, medida))
    if col_fecha:
        with derecha, st.container(key="card_v5", height="stretch"):
            _titulo("🌸 Estacionalidad", "Cuanto más largo el pétalo, más fuerte ese momento.")
            por = st.segmented_control("Ver por", ["Mes", "Día de la semana"], default="Mes", required=True,
                                       key=f"{prefijo}rosa_por", label_visibility="collapsed")
            seccion("Estacionalidad")
            _conclusion(rosa(df, col_fecha, medida, por))

    if col_fecha and dimension:
        with st.container(key="card_v6"):
            _titulo(f"🏁 Carrera por el primer puesto: {md(dimension)}", "El puesto en cada período. "
                                                                       "Cuando dos líneas se cruzan, uno pasó al otro.")
            seccion(f"Carrera de posiciones por {dimension}")
            _conclusion(carrera(df, col_fecha, dimension, medida))

    if len(categoricas) >= 2:
        with st.container(key="card_v7"):
            _titulo("🌊 Flujo", "Seguí las cintas para ver cómo se reparte el total de una categoría a la siguiente.")
            niveles = st.multiselect("Recorrido (en orden)", categoricas, default=categoricas[:3], max_selections=4,
                                     key=f"{prefijo}flujo_niveles")
            if len(niveles) < 2:
                st.info("Elegí al menos dos categorías.", icon=":material/info:")
            else:
                datos = df.assign(**{c: _agrupar_otros(df[c], 6).fillna("(vacío)").astype(str) for c in niveles})
                seccion("Flujo entre categorías")
                mostrar(figura_flujo(datos, niveles, None if medida == SIN_VALOR else medida), 460, margen=14)

    etapas = columna_etapas(categoricas)
    if etapas:
        with st.container(key="card_v8"):
            _titulo(f"🔻 Embudo por {md(etapas)}", "Cuántos registros hay en cada etapa.")
            seccion(f"Embudo por {etapas}")
            _conclusion(embudo(df, etapas))
