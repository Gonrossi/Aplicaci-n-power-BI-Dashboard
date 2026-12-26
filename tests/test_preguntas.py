"""Pruebas de «Preguntale a tus datos». Cada consulta se calcula también con el código de Pandas que muestra la app."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from utils.carga import leer_archivo
from utils.columnas import clasificar_columnas
from utils.preguntas import Filtro, a_dax, a_pandas, armar_diccionario, describir, ejecutar, interpretar, responder, sugerencias

EJEMPLO = Path(__file__).parent.parent / "data" / "ventas_ejemplo.csv"


@pytest.fixture(scope="module")
def tabla():
    df = leer_archivo(EJEMPLO.read_bytes(), EJEMPLO.name).df
    tipos = clasificar_columnas(df)
    return df, tipos, armar_diccionario(df, tipos)


def preguntar(tabla, texto):
    df, tipos, dic = tabla
    return interpretar(texto, df, tipos, "total", ["satisfaccion", "precio_unitario"], dic)


@pytest.mark.parametrize("texto, esperado", [
    ("ventas por mes", dict(medida="total", calculo="sum", tiempo="mes")),
    ("¿Quién vendió menos?", dict(grupos=("vendedor",), ascendente=True)),
    ("los tres mejores vendedores", dict(grupos=("vendedor",), top=3)),
    ("cuántas ventas hubo", dict(calculo="count")),
    ("cuántos vendedores hay por zona", dict(calculo="nunique", medida="vendedor", grupos=("region",))),
    ("cuántas unidades se vendieron", dict(calculo="sum", medida="cantidad")),
    ("cantidad de operaciones por mes", dict(calculo="count", tiempo="mes")),
    ("satisfacción por vendedor", dict(calculo="mean", medida="satisfaccion")),
    ("precio promedio por producto", dict(calculo="mean", medida="precio_unitario", grupos=("categoria",))),
    ("la venta más alta", dict(calculo="max", grupos=())),
    ("qué producto se vende más en la región Norte", dict(grupos=("categoria",), filtros=(Filtro("region", "valores", ("Norte",)),))),
    ("ventas excepto Ropa y Hogar", dict(filtros=(Filtro("categoria", "excluir", ("Ropa", "Hogar")),))),
    ("Norte vs Sur", dict(grupos=("region",))),
    ("ventas con cantidad mayor a 10", dict(medida="total", filtros=(Filtro("cantidad", ">", (10.0,)),))),
    ("operaciones de más de 2.000", dict(calculo="count", filtros=(Filtro("total", ">", (2000.0,)),))),
    ("ventas en junio y julio de 2025", dict(filtros=(Filtro("fecha", "meses", (6, 7)), Filtro("fecha", "anios", (2025,))))),
    ("vendedro con mas ventas", dict(grupos=("vendedor",), corregidas=(("vendedro", "vendedor"),))),
    ("ventas de bicicletas", dict(sin_entender=("bicicletas",))),
])
def test_interpretar(tabla, texto, esperado):
    consulta = preguntar(tabla, texto)
    assert {campo: getattr(consulta, campo) for campo in esperado} == esperado


def test_no_inventa_una_respuesta(tabla):
    assert preguntar(tabla, "hola, ¿cómo estás?") is None


def test_periodos_relativos_al_ultimo_dato(tabla):
    ultimo = tabla[0]["fecha"].max().normalize()
    assert preguntar(tabla, "ventas de los últimos 30 días").filtros[0].valores == (ultimo - pd.Timedelta(days=29), ultimo)
    assert preguntar(tabla, "ventas del mes pasado").filtros[0].valores == (pd.Timestamp("2025-11-01"), pd.Timestamp("2025-11-30"))


@pytest.mark.parametrize("texto", [
    "ventas por mes", "ventas por semana", "ventas por trimestre en Norte", "ventas por día de la semana", "top 3 vendedores en Sur en 2025",
    "ventas por vendedor", "promedio de satisfacción por región", "mediana de precio por categoría", "ventas entre 100 y 500", "ventas sin Ropa por región",
    "operaciones de los lunes", "qué porcentaje de las ventas es de Ana en junio", "participación por categoría", "ventas desde 01/06/2025 hasta 30/06/2025",
    "los 3 mejores meses", "cuántos vendedores hay", "ventas por mes y región", "ventas por región y categoría", "porcentaje de operaciones por región",
])
def test_el_codigo_de_pandas_da_lo_mismo(tabla, texto):
    consulta = preguntar(tabla, texto)
    r = ejecutar(tabla[0], consulta)
    entorno = {"df": tabla[0], "pd": pd}
    exec(a_pandas(consulta), entorno)
    obtenido = entorno["resultado"]
    if r.tabla is None:
        assert obtenido == pytest.approx(r.total)
    else:
        def ordenados(t):
            valores = np.nan_to_num(np.asarray(t, dtype=float)).ravel()
            return np.sort(valores)
        np.testing.assert_allclose(ordenados(obtenido), ordenados(r.tabla))
    assert describir(consulta) and responder(consulta, r) and a_dax(consulta)


def test_dax():
    df = pd.DataFrame({"total": [1.0, 2.0], "zona": ['La "Norte"', "Sur"]})
    tipos = {"numericas": ["total"], "categoricas": ["zona"], "fechas": [], "otras": []}
    consulta = interpretar("promedio de total de la norte", df, tipos)
    assert a_dax(consulta) == 'Resultado =\nCALCULATE(\n    AVERAGE(Datos[total]),\n    Datos[zona] = "La ""Norte"""\n)'


@pytest.mark.parametrize("df", [
    pd.DataFrame({"nombre": ["a", "b"]}), pd.DataFrame({"1": [1, 2], "2": [3, 4]}), pd.DataFrame({"x": [np.nan, np.nan], "%": ["", "de"]}),
    pd.DataFrame({"activo": [True, False], "monto": [1, 2], "mes": ["enero", "julio"]}),
    pd.DataFrame({"fecha": pd.to_datetime(["2024-02-29", None]), "vendedor": ["Julio", "Abril"], "n": [1, 2]}),
])
def test_tablas_raras_no_rompen(df):
    tipos = clasificar_columnas(df)
    principal = tipos["numericas"][0] if tipos["numericas"] else None
    textos = ["ventas por mes", "top 5", "cuántos hay", "quién vendió más en julio", "ventas de Julio", "últimos 3 años por activo", "n por vendedor",
              "31/02/2024", "entre 5 y 2", "%", "🙂", "(", "más de 999999999999 millones", "últimos 99999 meses", "fecha", "activo", "en 2024 y 2023"]
    for texto in textos + sugerencias(df, tipos, principal, True):
        consulta = interpretar(texto, df, tipos, principal)
        if consulta:
            r = ejecutar(df, consulta)
            describir(consulta), a_dax(consulta), a_pandas(consulta)
            if r.filas:
                responder(consulta, r)


def test_un_vendedor_que_se_llama_como_un_mes():
    df = pd.DataFrame({"fecha": pd.to_datetime(["2025-07-01", "2025-08-01"]), "vendedor": ["Ana", "Julio"], "total": [1, 2]})
    tipos = clasificar_columnas(df)
    assert interpretar("ventas de Julio", df, tipos).filtros == (Filtro("vendedor", "valores", ("Julio",)),)
    assert interpretar("ventas en julio", df, tipos).filtros == (Filtro("fecha", "meses", (7,)),)
