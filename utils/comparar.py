"""Sección Comparar: dos grupos (o dos períodos) frente a frente.

En Power BI se arma con dos medidas CALCULATE, cada una con su filtro, o con DATEADD y
SAMEPERIODLASTYEAR para los períodos. Acá son dos recortes del mismo DataFrame: A y B.
"""
from dataclasses import dataclass

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from utils import paletas
from utils.estilo import tarjeta
from utils.graficos import (AGREGACIONES, SIN_VALOR, _agrupar_otros, formato_numero, formato_pct, granularidad,
                            mostrar, seccion)
from utils.hallazgos import md

MAX_GRUPOS = 10
A_MANO = "Elegir las fechas"


@dataclass
class Lado:
    nombre: str
    df: pd.DataFrame
    desde: pd.Timestamp | None = None  # solo cuando se comparan períodos
    hasta: pd.Timestamp | None = None


# ---------------------------------------------------------------- Cálculos
def variacion(a: float, b: float) -> float | None:
    """Cuánto cambia A respecto de B. None si B es cero o falta algún dato (no hay contra qué comparar)."""
    if pd.isna(a) or pd.isna(b) or b == 0:
        return None
    return (a - b) / abs(b)


def periodos_sugeridos(desde: pd.Timestamp, hasta: pd.Timestamp) -> dict[str, tuple]:
    """Los pares de períodos que entran en las fechas del archivo: nombre -> (A desde, A hasta, B desde, B hasta)."""
    dia = pd.Timedelta(days=1)
    opciones = {}
    for dias in (30, 90):
        inicio = hasta - pd.Timedelta(days=dias - 1)
        if inicio - pd.Timedelta(days=dias) >= desde:
            opciones[f"Últimos {dias} días contra los {dias} anteriores"] = (
                inicio, hasta, inicio - pd.Timedelta(days=dias), inicio - dia)
    un_anio = pd.DateOffset(years=1)
    inicio = hasta - pd.Timedelta(days=89)
    if inicio - un_anio >= desde:
        opciones["Últimos 90 días contra los mismos del año pasado"] = (inicio, hasta, inicio - un_anio, hasta - un_anio)
    if hasta - un_anio - un_anio + dia >= desde:
        inicio = hasta - un_anio + dia
        opciones["Último año contra el anterior"] = (inicio, hasta, inicio - un_anio, inicio - dia)
    return opciones


def recorte(df: pd.DataFrame, col: str, desde, hasta) -> pd.DataFrame:
    """Filas entre dos fechas, con el último día entero incluido."""
    return df[(df[col] >= pd.Timestamp(desde)) & (df[col] < pd.Timestamp(hasta) + pd.Timedelta(days=1))]


def _valor(df: pd.DataFrame, medida: str, agregacion: str) -> float:
    return float(len(df)) if medida == SIN_VALOR else float(df[medida].agg(agregacion))


def por_grupo(a: pd.DataFrame, b: pd.DataFrame, cat: str, medida: str, agregacion: str) -> pd.DataFrame:
    """Una fila por valor de `cat` con las columnas A, B y diferencia, ordenada por la diferencia más grande."""
    juntos = pd.concat([a.assign(_lado="A"), b.assign(_lado="B")])
    juntos = juntos.assign(**{cat: _agrupar_otros(juntos[cat], MAX_GRUPOS).fillna("(vacío)").astype(str)})
    grupos = juntos.groupby([cat, "_lado"])
    tabla = (grupos.size() if medida == SIN_VALOR else grupos[medida].agg(agregacion)).unstack()
    tabla = tabla.reindex(columns=["A", "B"])
    if medida == SIN_VALOR or agregacion in ("sum", "count"):
        tabla = tabla.fillna(0)  # sin registros suma 0; un promedio sin registros no existe
    tabla["diferencia"] = tabla["A"] - tabla["B"]
    return tabla.sort_values("diferencia", key=lambda s: s.abs(), ascending=False)


# ---------------------------------------------------------------- Pantalla
def _elegir_valores(df: pd.DataFrame, categoricas: list[str], sugerida: str, prefijo: str) -> tuple[Lado, Lado] | None:
    c1, c2, c3 = st.columns(3)
    col = c1.selectbox("Categoría", categoricas, index=categoricas.index(sugerida), key=f"{prefijo}comparar_cat")
    valores = df[col].dropna().astype(str).value_counts().index.tolist()  # primero los más frecuentes
    if len(valores) < 2:
        st.info(f"Con los filtros actuales, **{md(col)}** tiene un solo valor: no hay contra qué comparar.",
                icon=":material/info:")
        return None
    a = c2.selectbox("A", valores, key=f"{prefijo}comparar_a_{col}")
    b = c3.selectbox("B", [v for v in valores if v != a], key=f"{prefijo}comparar_b_{col}")
    texto = df[col].astype(str).where(df[col].notna())
    return Lado(a, df[texto == a]), Lado(b, df[texto == b])


def _elegir_periodos(df: pd.DataFrame, fechas: list[str], prefijo: str) -> tuple[Lado, Lado] | None:
    c1, c2 = st.columns([1, 2])
    col = c1.selectbox("Fecha", fechas, key=f"{prefijo}comparar_fecha")
    validas = df[col].dropna()
    if validas.empty or validas.dt.normalize().nunique() < 2:
        st.info("Hacen falta al menos dos días distintos para comparar períodos.", icon=":material/info:")
        return None
    desde, hasta = validas.min().normalize(), validas.max().normalize()
    opciones = periodos_sugeridos(desde, hasta)
    eleccion = c2.selectbox("Períodos", [*opciones, A_MANO], key=f"{prefijo}comparar_periodos_{col}")
    if eleccion == A_MANO:
        medio = desde + (hasta - desde) // 2
        medio = medio.normalize()
        limites = dict(min_value=desde.date(), max_value=hasta.date(), format="DD/MM/YYYY")
        c1, c2 = st.columns(2)
        # La clave lleva los límites: si un filtro achica las fechas, el selector arranca de nuevo dentro del rango.
        marca = f"{prefijo}comparar_{col}_{desde:%Y%m%d}_{hasta:%Y%m%d}"
        rango_a = c1.date_input("Período A", ((medio + pd.Timedelta(days=1)).date(), hasta.date()), key=f"{marca}_a", **limites)
        rango_b = c2.date_input("Período B (la referencia)", (desde.date(), medio.date()), key=f"{marca}_b", **limites)
        if len(rango_a) < 2 or len(rango_b) < 2:
            st.caption("Elegí la fecha de inicio y la de fin de cada período.")
            return None
        a1, a2, b1, b2 = map(pd.Timestamp, (*rango_a, *rango_b))
    else:
        a1, a2, b1, b2 = opciones[eleccion]

    def nombre(d, h):
        return f"{d:%d/%m/%y} al {h:%d/%m/%y}"
    if (a1, a2) == (b1, b2):
        st.info("Los dos períodos son iguales. Cambiá uno para comparar.", icon=":material/info:")
        return None
    if a1 <= b2 and b1 <= a2:
        st.caption(":material/warning: Los dos períodos se pisan: hay días que cuentan en los dos.")
    if (a2 - a1) != (b2 - b1) and eleccion == A_MANO:
        st.caption(f":material/info: No duran lo mismo ({(a2 - a1).days + 1} días contra {(b2 - b1).days + 1}): "
                   "mirá más el promedio que el total.")
    return Lado(nombre(a1, a2), recorte(df, col, a1, a2), a1, a2), Lado(nombre(b1, b2), recorte(df, col, b1, b2), b1, b2)


def _tarjetas(a: Lado, b: Lado, medida: str):
    filas = [("Registros", len(a.df), len(b.df))]
    if medida != SIN_VALOR:
        filas = [(f"Total · {medida}", a.df[medida].sum(), b.df[medida].sum()),
                 (f"Promedio · {medida}", a.df[medida].mean(), b.df[medida].mean()), *filas]
    for contenedor, (titulo, va, vb) in zip(st.columns(len(filas)), filas):
        cambio = variacion(va, vb)
        delta = None if cambio is None else "igual" if cambio == 0 else ("+" if cambio > 0 else "") + formato_pct(cambio, 1)
        contenedor.metric(titulo, formato_numero(va), delta=delta, height="stretch",
                          delta_color="normal" if cambio else "off", delta_arrow="auto" if cambio else "off",
                          delta_description=f"B: {formato_numero(vb)}")


def _barras(tabla: pd.DataFrame, a: Lado, b: Lado, eje: str):
    """Dos barras por categoría. La diferencia más grande queda arriba de todo."""
    datos = tabla.iloc[::-1]
    fig = go.Figure()
    # Plotly dibuja de abajo hacia arriba: B primero para que A quede arriba, como en la leyenda.
    for lado, clave, color in ((b, "B", paletas.colores()[1]), (a, "A", paletas.colores()[0])):
        fig.add_bar(y=datos.index, x=datos[clave], orientation="h", name=f"{clave} · {lado.nombre}", marker_color=color,
                    marker_cornerradius=5, text=[formato_numero(v) for v in datos[clave]], textposition="outside",
                    cliponaxis=False, hovertemplate="%{y}: %{x:,.2f}<extra>" + clave + "</extra>")
    maximo, minimo = datos[["A", "B"]].max().max(), min(datos[["A", "B"]].min().min(), 0)
    if pd.notna(maximo) and maximo > 0:
        fig.update_xaxes(range=[minimo * 1.2, maximo * 1.2])
    fig.update_layout(barmode="group", bargap=0.28, bargroupgap=0.08, xaxis_title=eje, xaxis_showticklabels=False,
                      legend_traceorder="reversed")
    fig.update_yaxes(type="category")
    mostrar(fig, max(260, 58 * len(datos) + 90))


def _lineas(a: Lado, b: Lado, col_fecha: str, medida: str, agregacion: str):
    """Evolución de A y B. Si son períodos, se superponen contando desde el primer día de cada uno."""
    superpuestos = a.desde is not None
    fechas = [lado.df[col_fecha].dropna() for lado in (a, b)]
    if any(f.empty for f in fechas):
        st.info("Uno de los dos no tiene fechas para graficar.", icon=":material/info:")
        return
    if superpuestos:
        dias = max((f.max() - lado.desde).days for f, lado in zip(fechas, (a, b)))
        paso, unidad = (1, "Día") if dias <= 31 else (7, "Semana") if dias <= 180 else (30, "Mes (30 días)")
    else:
        frecuencia, etiqueta = granularidad(pd.concat(fechas))
    fig = go.Figure()
    for lado, clave, color, trazo in ((a, "A", paletas.colores()[0], "solid"), (b, "B", paletas.colores()[1], "dash")):
        datos = lado.df.dropna(subset=[col_fecha])
        if superpuestos:
            clave_x = ((datos[col_fecha] - lado.desde).dt.days // paso + 1).rename("_x")
        else:
            clave_x = pd.Grouper(key=col_fecha, freq=frecuencia)
        grupos = datos.groupby(clave_x)
        serie = grupos.size() if medida == SIN_VALOR else grupos[medida].agg(agregacion)
        if superpuestos and (medida == SIN_VALOR or agregacion == "sum"):
            serie = serie.reindex(range(1, (lado.hasta - lado.desde).days // paso + 2), fill_value=0)  # un día sin ventas vale 0
        fig.add_scatter(x=serie.index, y=serie.values, mode="lines+markers", name=f"{clave} · {lado.nombre}",
                        line=dict(color=color, width=2.5, dash=trazo), marker=dict(size=7, line=dict(width=2, color="white")),
                        hovertemplate="%{y:,.2f}")
    fig.update_layout(hovermode="x unified", yaxis_title="Registros" if medida == SIN_VALOR else medida,
                      xaxis_title=f"{unidad} de cada período" if superpuestos else f"{col_fecha} (por {etiqueta})")
    fig.update_yaxes(rangemode="tozero")
    if superpuestos:
        fig.update_xaxes(tick0=1, dtick=max(1, dias // paso // 10))
    mostrar(fig, 380)


def _conclusion(tabla: pd.DataFrame, a: Lado, b: Lado, cat: str, medida: str, calculo: str) -> str:
    agregacion = AGREGACIONES[calculo]
    va, vb = _valor(a.df, medida, agregacion), _valor(b.df, medida, agregacion)
    que = "registros" if medida == SIN_VALOR else f"*{md(medida)}* ({calculo.lower()})"
    cambio = variacion(va, vb)
    if va == vb:
        texto = f"**{md(a.nombre)}** y **{md(b.nombre)}** están iguales en {que}."
    else:
        cuanto = formato_pct(abs(cambio), 1) if cambio is not None else formato_numero(abs(va - vb))
        texto = (f"**{md(a.nombre)}** está **{cuanto} {'arriba' if va > vb else 'abajo'}** de **{md(b.nombre)}** en {que}: "
                 f"{formato_numero(va)} contra {formato_numero(vb)}.")
    con_nombre = tabla.drop(index="Otros", errors="ignore")["diferencia"].dropna()
    if not con_nombre.empty and con_nombre.iloc[0] != 0:
        dif = con_nombre.iloc[0]
        texto += (f" La diferencia más grande está en **{md(con_nombre.index[0])}** de {md(cat)}: "
                  f"{'+' if dif > 0 else ''}{formato_numero(dif)} para A.")
    return texto


def pagina(df: pd.DataFrame, tipos: dict[str, list[str]], principal: str | None, prefijo: str, sugerida: str | None,
           promedios: list[str]):
    """Arma la sección. `sugerida` es la categoría con la que conviene arrancar."""
    categoricas, numericas = tipos["categoricas"], tipos["numericas"]
    fechas = [c for c in tipos["fechas"] if df[c].notna().any()]
    if not categoricas and not fechas:
        st.info("Para comparar hace falta al menos una columna categórica o de fecha.", icon=":material/info:")
        return
    st.caption("Poné dos grupos o dos períodos frente a frente. Los porcentajes dicen cómo está A respecto de B.")
    with tarjeta("card_x1"):
        modos = (["Dos grupos"] if categoricas else []) + (["Dos períodos"] if fechas else [])
        c1, c2, c3 = st.columns([2, 2, 1], vertical_alignment="bottom")
        modo = c1.segmented_control("¿Qué comparamos?", modos, default=modos[0], required=True, key=f"{prefijo}comparar_modo")
        opciones = [SIN_VALOR] + numericas
        medida = c2.selectbox("Medida", opciones, index=opciones.index(principal) if principal in opciones else 0,
                              key=f"{prefijo}comparar_medida")
        calculo = c3.selectbox("Cálculo", ["Suma", "Promedio"], index=int(medida in promedios),
                               key=f"{prefijo}comparar_agg_{medida}", disabled=medida == SIN_VALOR)
        lados = (_elegir_valores(df, categoricas, sugerida or categoricas[0], prefijo) if modo == "Dos grupos"
                 else _elegir_periodos(df, fechas, prefijo))
        if lados is None:
            return
        a, b = lados
        if a.df.empty or b.df.empty:
            st.info("Uno de los dos lados no tiene registros con los filtros actuales.", icon=":material/info:")
            return
    with st.container(key="kpis_comparar"):
        _tarjetas(a, b, medida)

    agregacion = AGREGACIONES[calculo]
    eje = "Registros" if medida == SIN_VALOR else f"{calculo} de {medida}"
    # Comparar Norte contra Sur "por región" no dice nada: esa categoría se saca de la lista.
    usada = st.session_state.get(f"{prefijo}comparar_cat") if modo == "Dos grupos" else None
    aperturas = [c for c in categoricas if c != usada]
    if aperturas:
        with tarjeta("card_x2"):
            cabecera, control = st.columns([3, 1], vertical_alignment="bottom")
            cabecera.markdown("##### :material/compare_arrows: ¿Dónde está la diferencia?")
            # Arranca en la primera con más de un valor: si filtraste una región, abrir por región no muestra nada.
            inicial = next((i for i, c in enumerate(aperturas) if df[c].nunique() > 1), 0)
            cat = control.selectbox("Abrir por", aperturas, index=inicial, key=f"{prefijo}comparar_por_{usada}")
            tabla = por_grupo(a.df, b.df, cat, medida, agregacion)
            st.markdown(f":material/lightbulb: {_conclusion(tabla, a, b, cat, medida, calculo)}")
            seccion(f"Comparación por {cat}")
            _barras(tabla, a, b, eje)
            with st.expander("Ver la tabla", icon=":material/table_view:"):
                vista = tabla.assign(cambio=[variacion(x, y) for x, y in zip(tabla["A"], tabla["B"])])
                vista["cambio"] = vista["cambio"].astype(float) * 100
                formato = st.column_config.NumberColumn(format="localized")
                st.dataframe(vista.rename(columns={"diferencia": "Diferencia", "cambio": "Cambio %"}).round(2), width="stretch",
                             column_config={c: formato for c in ("A", "B", "Diferencia", "Cambio %")})
    if fechas:
        col_fecha = st.session_state.get(f"{prefijo}comparar_fecha", fechas[0]) if modo == "Dos períodos" else fechas[0]
        with tarjeta("card_x3"):
            st.markdown("##### :material/show_chart: Evolución de los dos")
            seccion("Evolución de A y B")
            _lineas(a, b, col_fecha, medida, agregacion)
