"""Columnas calculadas: un mini lenguaje de fórmulas al estilo DAX.

    [total] / [cantidad]                         una cuenta entre columnas
    SI([total] > 1000; "Grande"; "Chica")        una condición
    [region] & " - " & [vendedor]                unir textos
    [total] / TOTAL([total])                     cuánto pesa cada fila en el total

La app es pública, así que la fórmula nunca se ejecuta como código de Python: se convierte en un
árbol (`ast`) y se recorre pieza por pieza. Lo que no está en la lista de permitidos, se rechaza.
"""
import ast
import operator
import re

import numpy as np
import pandas as pd

LARGO_MAXIMO = 500


class ErrorDeFormula(ValueError):
    """Error con un mensaje pensado para mostrarle al usuario."""


# ---------------------------------------------------------------- De fórmula a árbol
_PIEZAS = re.compile(r"""
    (?P<texto>"[^"]*")
  | \[(?P<columna>[^\]]+)\]
  | (?P<decimal>\d+,\d+)
  | (?P<numero>\d+(\.\d+)?)
  | (?P<nombre>[^\W\d]\w*)
  | (?P<signo><>|<=|>=|&&|\|\||==|[-+*/()<>=&;,])
  | (?P<espacio>\s+)
""", re.X | re.I)
_SIGNOS = {"<>": "!=", "=": "==", "&&": "and", "||": "or", ";": ","}


def _traducir(formula: str, columnas: list[str]) -> tuple[ast.expr, dict[str, object]]:
    """Pasa la fórmula a una expresión que `ast` entiende. Columnas y textos viajan aparte, con un alias."""
    if len(formula) > LARGO_MAXIMO:
        raise ErrorDeFormula(f"La fórmula es muy larga (máximo {LARGO_MAXIMO} caracteres).")
    formula = formula.strip().removeprefix("=")
    if not formula:
        raise ErrorDeFormula("Escribí una fórmula, por ejemplo: [precio] * [cantidad]")
    # Como en Excel en español: si los argumentos se separan con ";", la coma es decimal.
    coma_decimal = ";" in re.sub(r'"[^"]*"|\[[^\]]*\]', "", formula)
    exactas = {c.casefold(): c for c in columnas} | {c: c for c in columnas}
    alias: dict[str, object] = {}
    partes, posicion = [], 0
    while posicion < len(formula):
        pieza = _PIEZAS.match(formula, posicion)
        if pieza is None:
            raise ErrorDeFormula(f"No entendemos «{formula[posicion]}» en la fórmula.")
        posicion = pieza.end()
        clase, valor = pieza.lastgroup, pieza.group()
        if clase == "columna":
            pedida = pieza["columna"].strip()
            columna = exactas.get(pedida) or exactas.get(pedida.casefold())
            if columna is None:
                raise ErrorDeFormula(f"No existe la columna [{pedida}].")
            clave = f"_c{len(alias)}"
            alias[clave] = ("columna", columna)
            partes.append(clave)
        elif clase == "texto":
            clave = f"_t{len(alias)}"
            alias[clave] = ("texto", valor[1:-1])
            partes.append(clave)
        elif clase == "decimal":
            partes.append(valor.replace(",", ".") if coma_decimal else valor)
        elif clase == "numero":
            partes.append(str(float(valor)) if "." in valor else str(int(valor)))
        elif clase == "nombre":
            partes.append("F_" + valor.upper())
        elif clase == "signo":
            partes.append(_SIGNOS.get(valor, valor))
    try:
        return ast.parse(" ".join(partes), mode="eval").body, alias
    except (SyntaxError, ValueError, RecursionError, MemoryError) as error:
        raise ErrorDeFormula("La fórmula está incompleta o mal escrita. Revisá paréntesis, signos y que las "
                             "columnas vayan entre [corchetes].") from error


# ---------------------------------------------------------------- Tipos de los valores
def _es_fecha(v) -> bool:
    return isinstance(v, pd.Timestamp) or (isinstance(v, pd.Series) and pd.api.types.is_datetime64_any_dtype(v))


def _es_logico(v) -> bool:
    return isinstance(v, (bool, np.bool_)) or (isinstance(v, pd.Series) and pd.api.types.is_bool_dtype(v))


def _es_numero(v) -> bool:
    if isinstance(v, pd.Series):
        return pd.api.types.is_numeric_dtype(v)
    return isinstance(v, (int, float, np.number))


def _es_texto(v) -> bool:
    return not (_es_fecha(v) or _es_numero(v) or _es_logico(v))


def _numero(v, para: str):
    if _es_logico(v):
        return v.astype(int) if isinstance(v, pd.Series) else int(v)
    if not _es_numero(v):
        raise ErrorDeFormula(f"{para} necesita números, y hay un valor que es {'una fecha' if _es_fecha(v) else 'texto'}.")
    return v


def _logico(v, para: str):
    if not _es_logico(v):
        raise ErrorDeFormula(f"{para} necesita una condición, como [total] > 100.")
    return v


def _fecha(v, para: str):
    if not _es_fecha(v):
        raise ErrorDeFormula(f"{para} necesita una columna de fecha.")
    return v


def _un_texto(v) -> str:
    if pd.isna(v):
        return ""
    if isinstance(v, (bool, np.bool_)):
        return "Sí" if v else "No"
    if isinstance(v, pd.Timestamp):
        return v.strftime("%d/%m/%Y")
    if isinstance(v, (float, np.floating)):
        return (str(int(v)) if float(v).is_integer() else str(round(float(v), 6))).replace(".", ",")
    return str(v)


def como_texto(v):
    """Cualquier valor como texto (vacío = ""), con fechas y decimales a la argentina."""
    return v.map(_un_texto).astype(object) if isinstance(v, pd.Series) else _un_texto(v)


# ---------------------------------------------------------------- Operaciones
def _dividir(a, b):
    """Como DIVIDE de DAX: dividir por cero da vacío en vez de error."""
    a, b = _numero(a, "La división"), _numero(b, "La división")
    if isinstance(b, pd.Series):
        return a / b.where(b != 0)
    return a / b if b else (a * np.nan)


def _sumar_restar(operacion, a, b):
    if _es_fecha(a) and _es_fecha(b) and operacion is operator.sub:
        dias = a - b  # fecha - fecha = días de diferencia
        return dias.dt.total_seconds() / 86400 if isinstance(dias, pd.Series) else dias.total_seconds() / 86400
    if _es_fecha(a) and _es_numero(b):  # fecha + 30 = 30 días después
        return operacion(a, pd.to_timedelta(b, unit="D"))
    if _es_texto(a) and _es_texto(b):
        raise ErrorDeFormula("Para unir textos usá & en vez de +.")
    return operacion(_numero(a, "La cuenta"), _numero(b, "La cuenta"))


_CUENTAS = {
    ast.Add: lambda a, b: _sumar_restar(operator.add, a, b),
    ast.Sub: lambda a, b: _sumar_restar(operator.sub, a, b),
    ast.Mult: lambda a, b: _numero(a, "La multiplicación") * _numero(b, "La multiplicación"),
    ast.Div: _dividir,
    ast.BitAnd: lambda a, b: como_texto(a) + como_texto(b),
}
_COMPARACIONES = {ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Gt: operator.gt, ast.GtE: operator.ge,
                  ast.Lt: operator.lt, ast.LtE: operator.le}


def _comparar(nodo_op, a, b):
    operacion = _COMPARACIONES[type(nodo_op)]
    for x, y in ((a, b), (b, a)):  # fecha contra un texto escrito a mano: "15/06/2025" o "2025-06-15"
        if _es_fecha(x) and isinstance(y, str):
            iso = re.match(r"\d{4}-", y)
            convertida = pd.to_datetime(y, errors="coerce", dayfirst=not iso)
            if pd.isna(convertida):
                raise ErrorDeFormula(f"«{y}» no es una fecha. Escribila como \"15/06/2025\".")
            a, b = (a, convertida) if y is b else (convertida, b)
            break
    if _es_texto(a) and _es_texto(b):
        if not isinstance(nodo_op, (ast.Eq, ast.NotEq)):
            raise ErrorDeFormula("Los textos solo se comparan con = o <>.")
        a, b = _doblar(a), _doblar(b)  # sin distinguir mayúsculas, igual que DAX
    elif _es_texto(a) != _es_texto(b) or _es_fecha(a) != _es_fecha(b):
        raise ErrorDeFormula("Estás comparando dos cosas de distinto tipo (por ejemplo, un texto con un número).")
    return operacion(a, b)


def _doblar(v):
    return como_texto(v).str.casefold() if isinstance(v, pd.Series) else str(v).casefold()


# ---------------------------------------------------------------- Funciones
def _si(condicion, entonces, si_no):
    condicion = _logico(condicion, "SI")
    if _es_texto(entonces) != _es_texto(si_no) or _es_fecha(entonces) != _es_fecha(si_no):
        raise ErrorDeFormula("Los dos resultados de SI tienen que ser del mismo tipo: los dos texto o los dos número.")
    if not isinstance(condicion, pd.Series):
        return entonces if condicion else si_no
    a, b = (v if isinstance(v, pd.Series) else pd.Series([v] * len(condicion), index=condicion.index)
            for v in (entonces, si_no))
    return a.where(condicion, b)


def _todos(operacion, nombre):
    def funcion(*valores):
        resultado = _logico(valores[0], nombre)
        for v in valores[1:]:
            resultado = operacion(resultado, _logico(v, nombre))
        return resultado
    return funcion


def _negar(v):
    v = _logico(v, "NO")
    return ~v if isinstance(v, pd.Series) else not v


def _redondear(v, decimales=0):
    if not isinstance(decimales, int) or not 0 <= decimales <= 10:
        raise ErrorDeFormula("REDONDEAR lleva una cantidad de decimales entre 0 y 10: REDONDEAR([total]; 2)")
    v, potencia = _numero(v, "REDONDEAR"), 10 ** decimales
    # Como Excel: 1,65 sube a 1,7. El round() de Python redondea al par más cercano y daría 1,6.
    return np.sign(v) * np.floor(abs(v) * potencia + 0.5 + 1e-9) / potencia


def _parte_fecha(nombre: str, atributo: str):
    def funcion(v):
        v = _fecha(v, nombre)
        # Una fecha vacía da un número vacío (NaN), no un error.
        return getattr(v.dt, atributo) if isinstance(v, pd.Series) else getattr(v, atributo)
    return funcion


_DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]


def _dia_semana(v):
    v = _fecha(v, "DIASEMANA")
    return v.dt.day_of_week.map(dict(enumerate(_DIAS))).astype(object) if isinstance(v, pd.Series) else _DIAS[v.day_of_week]


def _total(v):
    v = _numero(v, "TOTAL")
    return float(v.sum()) if isinstance(v, pd.Series) else v


def _promedio(v):
    v = _numero(v, "PROMEDIO")
    return float(v.mean()) if isinstance(v, pd.Series) else v


def _esvacio(v):
    return v.isna() if isinstance(v, pd.Series) else bool(pd.isna(v))


def _izquierda(v, cantidad=1):
    if not isinstance(cantidad, int) or cantidad < 0:
        raise ErrorDeFormula("IZQUIERDA lleva un número entero: IZQUIERDA([codigo]; 3)")
    v = como_texto(v)
    return v.str[:cantidad] if isinstance(v, pd.Series) else v[:cantidad]


def _mayusc(v):
    v = como_texto(v)
    return v.str.upper() if isinstance(v, pd.Series) else v.upper()


# nombre: (función, mínimo y máximo de argumentos)
_FUNCIONES = {
    "SI": (_si, 3, 3), "Y": (_todos(operator.and_, "Y"), 2, 10), "O": (_todos(operator.or_, "O"), 2, 10),
    "NO": (_negar, 1, 1), "ESVACIO": (_esvacio, 1, 1),
    "REDONDEAR": (_redondear, 1, 2), "ABS": (lambda v: abs(_numero(v, "ABS")), 1, 1),
    "TOTAL": (_total, 1, 1), "PROMEDIO": (_promedio, 1, 1),
    "AÑO": (_parte_fecha("AÑO", "year"), 1, 1), "MES": (_parte_fecha("MES", "month"), 1, 1),
    "DIA": (_parte_fecha("DIA", "day"), 1, 1), "TRIMESTRE": (_parte_fecha("TRIMESTRE", "quarter"), 1, 1),
    "DIASEMANA": (_dia_semana, 1, 1), "IZQUIERDA": (_izquierda, 1, 2), "MAYUSC": (_mayusc, 1, 1),
}
# Los mismos nombres en inglés (DAX) y con acento.
_SINONIMOS = {"IF": "SI", "AND": "Y", "OR": "O", "NOT": "NO", "ISBLANK": "ESVACIO", "ESBLANCO": "ESVACIO", "ROUND": "REDONDEAR",
              "SUM": "TOTAL", "SUMA": "TOTAL", "AVERAGE": "PROMEDIO", "YEAR": "AÑO", "ANIO": "AÑO", "MONTH": "MES",
              "DAY": "DIA", "DÍA": "DIA", "QUARTER": "TRIMESTRE", "WEEKDAY": "DIASEMANA", "LEFT": "IZQUIERDA",
              "UPPER": "MAYUSC"}
AYUDA_FUNCIONES = [
    ("Cuentas", "`+` `-` `*` `/` y `REDONDEAR([total]; 2)`, `ABS([saldo])`", "Dividir por cero da vacío, como `DIVIDE`"),
    ("Condiciones", '`SI([total] > 1000; "Grande"; "Chica")`, `Y(…; …)`, `O(…; …)`, `NO(…)`, `ESVACIO([x])`', "`IF`, `AND`, `OR`"),
    ("Textos", '`[region] & " - " & [vendedor]`, `IZQUIERDA([codigo]; 3)`, `MAYUSC([region])`', "`&`, `LEFT`, `UPPER`"),
    ("Fechas", "`AÑO([fecha])`, `MES([fecha])`, `TRIMESTRE([fecha])`, `DIASEMANA([fecha])`, `[entrega] - [pedido]` (días)",
     "`YEAR`, `MONTH`, `DATEDIFF`"),
    ("Sobre toda la columna", "`[total] / TOTAL([total])`, `[total] - PROMEDIO([total])`", "`CALCULATE(SUM(…), ALL(Tabla))`"),
]


# ---------------------------------------------------------------- Evaluación
def _evaluar(nodo: ast.expr, df: pd.DataFrame, alias: dict):
    if isinstance(nodo, ast.Constant) and type(nodo.value) in (int, float):
        return nodo.value
    if isinstance(nodo, ast.Name):
        if nodo.id not in alias:
            nombre = nodo.id.removeprefix("F_").lower()
            raise ErrorDeFormula(f"No entendemos «{nombre}». Las columnas van entre corchetes, [{nombre}], y los "
                                 'textos entre comillas, "así".')
        clase, valor = alias[nodo.id]
        return df[valor] if clase == "columna" else valor
    if isinstance(nodo, ast.BinOp) and type(nodo.op) in _CUENTAS:
        return _CUENTAS[type(nodo.op)](_evaluar(nodo.left, df, alias), _evaluar(nodo.right, df, alias))
    if isinstance(nodo, ast.UnaryOp) and isinstance(nodo.op, (ast.USub, ast.UAdd)):
        valor = _numero(_evaluar(nodo.operand, df, alias), "El signo menos")
        return -valor if isinstance(nodo.op, ast.USub) else valor
    if isinstance(nodo, ast.Compare):
        if len(nodo.ops) > 1:
            raise ErrorDeFormula("Compará de a dos valores: Y([x] > 10; [x] < 20)")
        return _comparar(nodo.ops[0], _evaluar(nodo.left, df, alias), _evaluar(nodo.comparators[0], df, alias))
    if isinstance(nodo, ast.BoolOp):
        nombre = "Y" if isinstance(nodo.op, ast.And) else "O"
        return _FUNCIONES[nombre][0](*(_evaluar(v, df, alias) for v in nodo.values))
    if isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Name) and not nodo.keywords:
        nombre = nodo.func.id.removeprefix("F_")
        nombre = _SINONIMOS.get(nombre, nombre)
        if nombre not in _FUNCIONES:
            raise ErrorDeFormula(f"No existe la función {nombre}. Mirá la lista en «Qué puedo escribir».")
        funcion, minimo, maximo = _FUNCIONES[nombre]
        if not minimo <= len(nodo.args) <= maximo:
            pide = str(minimo) if minimo == maximo else f"entre {minimo} y {maximo}"
            raise ErrorDeFormula(f"{nombre} lleva {pide} valores separados con ; y pusiste {len(nodo.args)}.")
        return funcion(*(_evaluar(a, df, alias) for a in nodo.args))
    if isinstance(nodo, ast.Tuple):
        raise ErrorDeFormula("Sobra una coma. Los decimales van con punto: [total] * 1.21")
    raise ErrorDeFormula("Esa fórmula usa algo que no está permitido. Mirá los ejemplos en «Qué puedo escribir».")


def calcular(df: pd.DataFrame, formula: str) -> pd.Series:
    """Calcula la fórmula fila por fila y devuelve la columna lista para usar."""
    arbol, alias = _traducir(formula, list(df.columns))
    try:
        with np.errstate(all="ignore"):
            valor = _evaluar(arbol, df, alias)
    except ErrorDeFormula:
        raise
    except Exception as error:  # datos raros (fechas fuera de rango, tipos mezclados): nunca un traceback
        raise ErrorDeFormula(f"No se pudo calcular con estos datos ({type(error).__name__}).") from error
    serie = valor if isinstance(valor, pd.Series) else pd.Series([valor] * len(df), index=df.index)
    if _es_logico(serie):
        return serie.map({True: "Sí", False: "No"}).astype(object)
    if _es_numero(serie):
        serie = serie.replace([np.inf, -np.inf], np.nan)
    elif not _es_fecha(serie):
        serie = serie.astype(object).where(serie.notna() & (serie != ""), np.nan)
    if len(serie) and serie.isna().all():
        raise ErrorDeFormula("El resultado queda vacío en todas las filas. Revisá las columnas que usaste.")
    return serie
