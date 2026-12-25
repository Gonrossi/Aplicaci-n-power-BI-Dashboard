"""Pruebas de las fórmulas, los cambios de tipo y la comparación. Correr con:  python -m pytest"""
import numpy as np
import pandas as pd
import pytest

from utils import preparar
from utils.comparar import periodos_sugeridos, por_grupo, recorte, variacion
from utils.formulas import ErrorDeFormula, calcular


@pytest.fixture
def df():
    return pd.DataFrame({
        "total": [100.0, 200.0, np.nan, 50.0], "cantidad": [2, 0, 3, 5], "Precio unitario": [1.5, 2.5, 3.5, 4.5],
        "region": pd.Series(["Norte", "Sur", np.nan, "norte"], dtype=object),
        "fecha": pd.to_datetime(["2025-01-06", "2025-06-15", None, "2024-12-31"]),
        "cp": [1425, 5000, 1425, 8300]})


@pytest.mark.parametrize("formula, esperado", [
    ("[total] / [cantidad]", [50, np.nan, np.nan, 10]),  # dividir por cero da vacío
    ("=[TOTAL] * 1.21", [121, 242, np.nan, 60.5]),
    ("REDONDEAR([precio unitario] * 1,1; 1)", [1.7, 2.8, 3.9, 5.0]),  # con ; la coma es decimal
    ("ROUND([Precio unitario] + 0.26, 1)", [1.8, 2.8, 3.8, 4.8]),
    ("[cantidad] / TOTAL([cantidad])", [0.2, 0, 0.3, 0.5]),
    ("SI(Y([cantidad] > 1; [cantidad] < 5); 1; 0)", [1, 0, 1, 0]),
    ("IF([cantidad] > 1 && NOT([region] = \"sur\"), 1, 0)", [1, 0, 1, 1]),
    ("AÑO([fecha])", [2025, 2025, np.nan, 2024]),
    ("[fecha] - [fecha]", [0, 0, np.nan, 0]),
    ("-[cantidad] + 2 * (3 - 1)", [2, 4, 1, -1]),
])
def test_formulas_numericas(df, formula, esperado):
    np.testing.assert_allclose(calcular(df, formula).astype(float), esperado, rtol=1e-6, atol=1e-9)


@pytest.mark.parametrize("formula, esperado", [
    ('SI([region] = "NORTE"; "sí"; "no")', ["sí", "no", "no", "sí"]),
    ('[region] & " - " & [cantidad]', ["Norte - 2", "Sur - 0", " - 3", "norte - 5"]),
    ("DIASEMANA([fecha])", ["Lunes", "Domingo", np.nan, "Martes"]),
    ('[fecha] >= "01/01/2025"', ["Sí", "Sí", "No", "No"]),
    ("ESVACIO([total])", ["No", "No", "Sí", "No"]),
    ("IZQUIERDA(MAYUSC([region]); 2)", ["NO", "SU", np.nan, "NO"]),
])
def test_formulas_de_texto(df, formula, esperado):
    assert calcular(df, formula).fillna("vacío").tolist() == pd.Series(esperado, dtype=object).fillna("vacío").tolist()


@pytest.mark.parametrize("formula", [
    "", "[no existe] + 1", "total * 2", "[total] * 1,21", "[total", "([total]", "[total] +", "[region] * 2", "[region] + [region]",
    '[total] > "a"', 'SI([total] > 1; "a"; 2)', "SI([total]; 1; 2)", "NADA([total])", "SI([total] > 1; 2)", "MES([total])",
    "1 < [total] < 5", "[cantidad] / 0", "[total] ** 2", "9**9**9", "2 [total]",
    # Intentos de ejecutar código: ninguno puede pasar.
    "__import__(\"os\")", "[total].values", "().__class__", "lambda: 1", "[x for x in [total]]", "@pd", "{1}", "print(1)", "`total`",
    "(" * 300 + "1" + ")" * 300, "1+" * 249 + "1" + "+1" * 200,
])
def test_formulas_invalidas(df, formula):
    with pytest.raises(ErrorDeFormula):
        calcular(df, formula)


def test_tipo_a_categoria_y_de_vuelta(df):
    listo = preparar.aplicar(df, [preparar.paso_tipo("cp", "categoricas")])
    assert "cp" in listo.tipos["categoricas"] and "cp" not in listo.tipos["numericas"]
    assert listo.df["cp"].tolist() == ["1425", "5000", "1425", "8300"]
    assert df["cp"].tolist() == [1425, 5000, 1425, 8300]  # el original no se toca


@pytest.mark.parametrize("valores", [[20250615, 20241231], ["15/06/2025", "31/12/2024"], ["2025-06-15", "2024-12-31"], [45823, 45657]])
def test_a_fecha(valores):
    serie = preparar.convertir(pd.Series(valores), "fechas")
    assert serie.dt.strftime("%Y-%m-%d").tolist() == ["2025-06-15", "2024-12-31"]


def test_a_numero_avisa_lo_que_se_pierde():
    df = pd.DataFrame({"importe": ["$ 1.234,50", "s/d", "99,90", "10"], "nombre": list("abcd")})
    listo = preparar.aplicar(df, [preparar.paso_tipo("importe", "numericas"), preparar.paso_tipo("nombre", "numericas")])
    assert listo.df["importe"].dropna().tolist() == [1234.5, 99.9, 10]
    assert "1 de 4" in listo.avisos[0] and 1 in listo.errores and listo.df["nombre"].tolist() == list("abcd")


def test_pasos_se_guardan_y_se_recuperan(df):
    pasos = [preparar.paso_calculada("ticket", "[total] / [cantidad]", True), preparar.paso_calculada("doble", "[ticket] * 2")]
    pasos = preparar.desde_json(preparar.a_json(pasos).encode())
    listo = preparar.aplicar(df, pasos)
    assert listo.promedios == ["ticket"] and not listo.errores and listo.df["doble"].iloc[0] == 100
    # Con otro archivo que no tiene esas columnas, se informa y no se rompe.
    assert set(preparar.aplicar(df[["region"]], pasos).errores) == {0, 1}


@pytest.mark.parametrize("contenido", [b"", b"[]", b"{}", b'{"pasos": [1]}', b'{"pasos": [{"accion": "tipo", "columna": "a", "tipo": "x"}]}',
                                       b"\xff\xfe\x00", b'{"pasos": {"a": 1}}'])
def test_archivo_de_pasos_invalido(contenido):
    with pytest.raises(preparar.ErrorDePaso):
        preparar.desde_json(contenido)


def test_comparar():
    a = pd.DataFrame({"rubro": ["x", "x", "y"], "v": [10.0, 20.0, 5.0]})
    b = pd.DataFrame({"rubro": ["x", "z"], "v": [10.0, 50.0]})
    tabla = por_grupo(a, b, "rubro", "v", "sum")
    assert tabla["diferencia"].to_dict() == {"z": -50, "x": 20, "y": 5} and tabla.index[0] == "z"
    assert variacion(150, 100) == 0.5 and variacion(1, 0) is None and variacion(-50, -100) == 0.5


def test_periodos():
    d = pd.Timestamp
    opciones = periodos_sugeridos(d("2023-01-01"), d("2024-12-31"))
    assert opciones["Últimos 30 días contra los 30 anteriores"] == (d("2024-12-02"), d("2024-12-31"), d("2024-11-02"), d("2024-12-01"))
    assert opciones["Último año contra el anterior"] == (d("2024-01-01"), d("2024-12-31"), d("2023-01-01"), d("2023-12-31"))
    assert periodos_sugeridos(d("2025-01-01"), d("2025-01-10")) == {}
    horas = pd.DataFrame({"f": pd.to_datetime(["2025-01-31 23:59", "2025-02-01 00:00"])})
    assert len(recorte(horas, "f", "2025-01-01", "2025-01-31")) == 1  # el último día entra completo
