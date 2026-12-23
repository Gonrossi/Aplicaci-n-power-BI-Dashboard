"""Hallazgos automáticos: frases cortas que resumen lo más importante de los datos.

Es la idea de "Narrativa inteligente" de Power BI, pero con reglas simples y
transparentes en vez de IA: cada frase sale de un cálculo de Pandas.
"""
import re

import numpy as np
import pandas as pd

from utils.graficos import con_articulo, formato_numero, formato_pct, granularidad

_MARKDOWN = re.compile(r"([\\`*_{}\[\]<>#|~$])")


def md(texto) -> str:
    """Escapa caracteres de Markdown para que un valor del CSV no rompa el formato."""
    return _MARKDOWN.sub(r"\\\1", str(texto))


def _fecha(valor: pd.Timestamp, etiqueta: str) -> str:
    meses = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
    if etiqueta in ("mes", "trimestre"):
        return f"{meses[valor.month - 1]} {valor.year}"
    return valor.strftime("%d/%m/%Y")


def generar(df: pd.DataFrame, tipos: dict[str, list[str]], principal: str | None,
            promedio: bool = False, maximo: int = 5) -> list[tuple[str, str]]:
    """Devuelve una lista de (ícono, frase en Markdown)."""
    hallazgos: list[tuple[str, str]] = []
    if df.empty:
        return hallazgos
    medida = "promedio" if promedio else "total"
    agregacion = "mean" if promedio else "sum"

    # 1) Categoría que más pesa en la medida principal.
    if principal and not promedio and tipos["categoricas"] and df[principal].sum() > 0:
        for cat in tipos["categoricas"][:2]:
            suma = df.groupby(cat)[principal].sum().sort_values(ascending=False)
            if len(suma) >= 2:
                participacion = suma.iloc[0] / suma.sum()
                hallazgos.append((":material/leaderboard:",
                                  f"**{md(suma.index[0])}** es el valor de *{md(cat)}* que más aporta: "
                                  f"concentra el **{formato_pct(participacion)}** del total de *{md(principal)}*."))
                break
    elif tipos["categoricas"]:
        cat = tipos["categoricas"][0]
        frecuencias = df[cat].value_counts(normalize=True)
        if len(frecuencias) >= 2:
            hallazgos.append((":material/leaderboard:",
                              f"La categoría más frecuente de *{md(cat)}* es **{md(frecuencias.index[0])}** "
                              f"({formato_pct(frecuencias.iloc[0])} de los registros)."))

    # 2) Evolución en el tiempo: pico y variación del último período.
    if tipos["fechas"]:
        col_fecha = tipos["fechas"][0]
        datos = df.dropna(subset=[col_fecha])
        if datos[col_fecha].nunique() > 1:
            frecuencia, etiqueta = granularidad(datos[col_fecha])
            grupos = datos.groupby(pd.Grouper(key=col_fecha, freq=frecuencia))
            serie = grupos[principal].agg(agregacion) if principal else grupos.size()
            serie = serie.dropna()
            nombre = f"el {medida} de *{md(principal)}*" if principal else "la cantidad de registros"
            if len(serie) >= 3:
                pico = serie.idxmax()
                hallazgos.append((":material/trending_up:",
                                  f"{con_articulo(etiqueta, 'El mejor', 'La mejor')} fue **{_fecha(pico, etiqueta)}**, con "
                                  f"{nombre} en **{formato_numero(serie.max())}**."))
            if len(serie) >= 2 and serie.iloc[-2]:
                cambio = (serie.iloc[-1] - serie.iloc[-2]) / abs(serie.iloc[-2])
                verbo = "subió" if cambio >= 0 else "bajó"
                hallazgos.append((":material/trending_up:" if cambio >= 0 else ":material/trending_down:",
                                  f"En {con_articulo(etiqueta, 'el último', 'la última')} ({_fecha(serie.index[-1], etiqueta)}) {nombre} "
                                  f"**{verbo} {formato_pct(abs(cambio))}** respecto al anterior."))

    # 3) Relación más fuerte entre dos columnas numéricas.
    numericas = tipos["numericas"]
    if len(numericas) >= 2:
        corr = df[numericas].corr()
        pares = corr.where(np.triu(np.ones(corr.shape, dtype=bool), k=1)).stack().dropna()
        if not pares.empty:
            (a, b) = pares.abs().idxmax()
            r = pares[(a, b)]
            if abs(r) >= 0.5:
                sentido = "suben juntas" if r > 0 else "cuando una sube, la otra baja"
                hallazgos.append((":material/hub:",
                                  f"*{md(a)}* y *{md(b)}* están muy relacionadas ({sentido}, "
                                  f"correlación {formato_numero(r)})."))

    # 4) La columna con más datos faltantes.
    nulos = df.isna().mean()
    if nulos.max() >= 0.05:
        hallazgos.append((":material/report:",
                          f"*{md(nulos.idxmax())}* tiene **{formato_pct(nulos.max())}** de valores vacíos: "
                          "tenelo en cuenta al interpretar los números."))

    # 5) Concentración: qué parte del total explica el 20% de los registros más grandes (Pareto).
    if principal and not promedio and len(df) >= 20 and (df[principal] >= 0).all() and df[principal].sum() > 0:
        ordenado = df[principal].sort_values(ascending=False)
        top = ordenado.head(max(1, len(ordenado) // 5)).sum() / ordenado.sum()
        hallazgos.append((":material/pie_chart:",
                          f"El 20% de los registros con mayor *{md(principal)}* explica el "
                          f"**{formato_pct(top)}** del total."))

    return hallazgos[:maximo]
