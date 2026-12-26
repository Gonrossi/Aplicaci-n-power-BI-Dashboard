"""Pruebas de «Sumar otra tabla»: poner filas abajo y traer columnas."""
import numpy as np
import pandas as pd
import pytest

from utils.combinar import Union, aplicar, apilar, cruzar, firma, sugerir_claves, sugerir_modo


@pytest.fixture
def ventas():
    return pd.DataFrame({"fecha": pd.to_datetime(["2025-01-01", "2025-01-02", "2025-01-03"]), "id_producto": [1, 2, 9],
                         "Vendedor": pd.Series(["Ana", " BRUNO", np.nan], dtype=object), "total": [10.0, 20.0, 30.0]})


@pytest.fixture
def productos():
    return pd.DataFrame({"id": [1.0, 2.0, 2.0, np.nan], "producto": ["Mesa", "Silla", "Repetida", "Sin id"], "total": [5, 6, 7, 8]})


def union(df, modo, **extra):
    return Union("otra.csv", df, "huella", modo, **extra)


def test_cruzar_no_duplica_filas(ventas, productos):
    junta, detalle, aviso = cruzar(ventas, union(productos, "cruzar", clave="id_producto", clave_otra="id", columnas=["producto", "total"]))
    assert junta["producto"].fillna("-").tolist() == ["Mesa", "Silla", "-"]
    assert junta["total"].sum() == 60 and junta["total 2"].tolist()[:2] == [5, 6]
    assert "2 de 3" in detalle and "repetida" in aviso and "1 fila no encontró" in aviso


def test_cruzar_ignora_mayusculas_y_acentos(ventas):
    otra = pd.DataFrame({"nombre": ["ána", "bruno"], "equipo": ["A", "B"]})
    junta, *_ = cruzar(ventas, union(otra, "cruzar", clave="Vendedor", clave_otra="nombre", columnas=["equipo"]))
    assert junta["equipo"].tolist()[:2] == ["A", "B"] and pd.isna(junta["equipo"].iloc[2])


def test_apilar_empareja_nombres_y_tipos(ventas):
    febrero = pd.DataFrame({"FECHA": ["01/02/2025", "15/02/2025"], "Id Producto": ["1", "2"], "total": ["1.000,50", "20"], "canal": ["web", "local"]})
    junta, _, aviso = apilar(ventas, union(febrero, "apilar"))
    assert list(junta.columns) == ["fecha", "id_producto", "Vendedor", "total", "canal"]
    assert junta["fecha"].iloc[3] == pd.Timestamp("2025-02-01") and junta["total"].sum() == pytest.approx(1080.5)
    assert "Vendedor" in aviso and "canal" in aviso


def test_apilar_tipos_incompatibles_pasa_a_texto(ventas):
    junta, _, aviso = apilar(ventas, union(pd.DataFrame({"total": ["mucho", "poco"]}), "apilar"))
    assert junta["total"].tolist() == ["10", "20", "30", "mucho", "poco"] and "texto" in aviso


def test_aplicar_origen_promedios_y_errores(ventas, productos):
    uniones = [union(ventas, "apilar", con_origen=True),
               union(productos, "cruzar", clave="id_producto", clave_otra="id", columnas=["producto", "total"]),
               union(productos, "cruzar", clave="no_existe", clave_otra="id", columnas=["producto"]),
               union(pd.DataFrame({"z": [1]}), "apilar")]
    r = aplicar(ventas, uniones, "enero.csv")
    assert r.df["archivo"].tolist() == ["enero.csv"] * 3 + ["otra.csv"] * 3
    assert r.promedios == ["total 2"] and set(r.errores) == {2, 3} and len(r.detalles) == 4
    assert list(ventas.columns) == ["fecha", "id_producto", "Vendedor", "total"]  # la tabla original no se toca
    assert firma(uniones) != firma(uniones[:2]) and firma([]) == ""


def test_sugerencias(ventas, productos):
    assert sugerir_claves(ventas, productos) == ("id_producto", "id")
    assert sugerir_modo(ventas, productos) == "cruzar" and sugerir_modo(ventas, ventas) == "apilar"
