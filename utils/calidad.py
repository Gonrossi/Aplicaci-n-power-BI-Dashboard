"""Calidad de datos: alertas automáticas y un puntaje de 0 a 100.

Es lo que en Power Query muestran "Calidad de columna" y "Perfil de columna",
inspirado en las alertas de herramientas como ydata-profiling.
"""
from dataclasses import dataclass

import pandas as pd

from utils.columnas import es_identificador
from utils.hallazgos import md


@dataclass
class Alerta:
    nivel: str      # "error", "aviso" o "info"
    titulo: str
    detalle: str
    columna: str | None = None


def _atipicos(serie: pd.Series) -> int:
    """Cantidad de valores a más de 3 rangos intercuartiles de la caja (atípicos "extremos" de un box plot)."""
    valores = serie.dropna()
    if valores.nunique() < 5:
        return 0
    q1, q3 = valores.quantile([0.25, 0.75])
    rango = q3 - q1
    if rango == 0:
        return 0
    return int(((valores < q1 - 3 * rango) | (valores > q3 + 3 * rango)).sum())


def _pct(valor: float) -> str:
    return f"{valor:.0%}".replace(".", ",")


def analizar(df: pd.DataFrame, tipos: dict[str, list[str]]) -> tuple[int, list[Alerta]]:
    """Revisa la tabla y devuelve (puntaje 0-100, lista de alertas ordenadas por gravedad)."""
    alertas: list[Alerta] = []
    filas = len(df)
    if filas == 0:
        return 0, [Alerta("error", "Tabla vacía", "No hay filas para analizar.")]

    # Filas duplicadas
    duplicadas = int(df.duplicated().sum())
    if duplicadas:
        alertas.append(Alerta("aviso" if duplicadas / filas < 0.05 else "error", "Filas duplicadas",
                              f"Hay {duplicadas:,} filas exactamente iguales a otra ({_pct(duplicadas / filas)}). "
                              "En Power Query se sacan con *Quitar duplicados*.".replace(",", ".")))

    problematicas = 0
    for col in df.columns:
        serie = df[col]
        pct_nulos = serie.isna().mean()
        if pct_nulos >= 0.5:
            alertas.append(Alerta("error", "Columna casi vacía", f"**{md(col)}** tiene {_pct(pct_nulos)} de valores vacíos.", col))
            problematicas += 1
        elif pct_nulos >= 0.05:
            alertas.append(Alerta("aviso", "Valores vacíos", f"**{md(col)}** tiene {_pct(pct_nulos)} de valores vacíos.", col))

        distintos = serie.nunique()
        if filas > 1 and distintos <= 1:
            alertas.append(Alerta("aviso", "Columna constante",
                                  f"**{md(col)}** tiene siempre el mismo valor: no aporta al análisis.", col))
            problematicas += 1
        elif col in tipos["otras"] and es_identificador(serie, col):
            alertas.append(Alerta("info", "Posible identificador",
                                  f"**{md(col)}** parece un ID (casi todos los valores son distintos). "
                                  "No se usa en filtros ni KPIs.", col))
        elif col in tipos["otras"]:
            alertas.append(Alerta("info", "Texto libre o muchas categorías",
                                  f"**{md(col)}** tiene {distintos:,} valores distintos: no se usa como filtro.".replace(",", "."), col))

        if col in tipos["numericas"]:
            atipicos = _atipicos(serie)
            if atipicos and atipicos / filas >= 0.01:
                alertas.append(Alerta("aviso", "Valores atípicos",
                                      f"**{md(col)}** tiene {atipicos:,} valores muy alejados del resto "
                                      f"({_pct(atipicos / filas)}). Revisá si son errores de carga.".replace(",", "."), col))
            if (serie < 0).any() and any(p in col.lower() for p in ("cantidad", "precio", "edad", "stock")):
                alertas.append(Alerta("aviso", "Negativos sospechosos",
                                      f"**{md(col)}** tiene valores negativos y por el nombre no debería.", col))

    # Puntaje: 60% completitud, 20% filas únicas, 20% columnas útiles.
    completitud = 1 - df.isna().mean().mean()
    unicidad = 1 - duplicadas / filas
    utiles = 1 - problematicas / max(df.shape[1], 1)
    puntaje = round(100 * (0.6 * completitud + 0.2 * unicidad + 0.2 * utiles))

    orden = {"error": 0, "aviso": 1, "info": 2}
    alertas.sort(key=lambda a: orden[a.nivel])
    return puntaje, alertas
