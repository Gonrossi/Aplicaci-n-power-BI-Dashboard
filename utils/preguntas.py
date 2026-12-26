"""Preguntale a tus datos: "top 5 vendedores en Norte en 2025" -> un número o un gráfico.

Es la idea de "Preguntas y respuestas" (Q&A) de Power BI, sin IA y sin costo: no adivina, reconoce palabras.
Busca en la pregunta los nombres de las columnas, los valores que hay en ellas y un vocabulario fijo
(promedio, por mes, top 5, último trimestre…), y con eso arma una consulta. Siempre muestra qué entendió, qué
palabras no reconoció, y cómo se escribiría lo mismo en DAX y en Pandas.

El archivo tiene tres partes: entender la pregunta (`interpretar`), calcularla (`ejecutar`) y mostrarla (`tarjeta`).
"""
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from difflib import get_close_matches
from functools import lru_cache

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from utils import paletas
from utils.formulas import como_texto
from utils.graficos import formato_numero, formato_pct, granularidad, mostrar, seccion
from utils.hallazgos import md
from utils.textos import normalizar

MAX_VALORES = 3000   # una columna con más valores que esto (números de factura) no se busca por valor
MAX_BARRAS = 15
MAX_LINEAS = 6
VACIO = "(vacío)"

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
DIAS = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
DIAS_LINDOS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
NUMEROS = {n: str(i) for i, n in enumerate(["dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez"], 2)}

# ---------------------------------------------------------------- Vocabulario (todo sin acentos ni mayúsculas)
CALCULOS = {"promedio": "mean", "media": "mean", "medio": "mean", "mediana": "median", "suma": "sum", "sumar": "sum",
            "total": "sum", "maximo": "max", "maxima": "max", "minimo": "min", "minima": "min"}
TIEMPOS = {"dia": "dia", "diario": "dia", "diaria": "dia", "semana": "semana", "semanal": "semana", "mes": "mes", "mensual": "mes",
           "trimestre": "trimestre", "trimestral": "trimestre", "ano": "anio", "anual": "anio"}
EVOLUCION = {"evolucion", "evoluciono", "evolucionaron", "tendencia", "historico", "tiempo", "crecimiento"}
MAS = {"mas", "mayor", "mejor", "alto", "alta", "lider", "top", "ranking"}
MENOS = {"menos", "menor", "peor", "bajo", "baja"}
PORCENTAJE = {"porcentaje", "participacion", "proporcion", "%", "porciento", "parte"}
VENTA = {"venta", "vendio", "vendido", "vendida", "vendimos", "vendieron", "vende", "venden", "vender", "facturacion", "facturado",
         "facturo", "facturaron", "facturamos", "ingreso", "plata", "dinero", "importe", "monto"}
REGISTRO = {"registro", "fila", "operacion", "transaccion", "pedido", "compra", "veces"}
EXCLUIR = {"sin", "excepto", "salvo", "menos", "excluyendo", "no"}
# Palabras que significan lo mismo que una columna con otro nombre.
SINONIMOS = [
    {"producto", "articulo", "item", "categoria", "rubro", "linea", "familia"},
    {"region", "zona", "provincia", "sucursal", "ciudad", "local", "tienda", "lugar", "pais"},
    {"cliente", "comprador", "consumidor"},
    {"vendedor", "empleado", "asesor", "comercial", "representante", "vendedora"},
    {"cantidad", "unidad"}, {"satisfaccion", "puntaje", "calificacion", "nota"}, {"costo", "gasto"},
]
QUIEN, DONDE = ({"vendedor", "empleado", "asesor", "representante", "cliente"}, SINONIMOS[1])
_VACIAS = """a al algo ante bien cada como con cual cuales cuando cuanta cuantas cuanto cuantos dame de decime del desde donde e el ella ellos en
entre era eran es esa ese eso esta estan este esto estos fue fueron ha haber hace hacer hasta hay haya hubo la las le les lo los me mi mis mostra mostrame
mostrar muestra mucho muy nos nuestra nuestras nuestro nuestros o para pero por porque puede que quien quienes quiero saber se sea segun ser si sobre son su sus
tener tiene tienen tuvo tuvieron u un una unas uno unos ver versus vs y ya comparar compara comparacion contra dividido abierto gano ganaron grafico tabla lista
hoy valor numero orden ordenado respecto fueran sola solo solamente hacia genero generaron hizo hicieron hicimos realizo aporta aporto aportan""".split()
VACIAS = set(_VACIAS)
_CONOCIDAS = (VACIAS | set(CALCULOS) | set(TIEMPOS) | EVOLUCION | MAS | MENOS | PORCENTAJE | VENTA | REGISTRO | EXCLUIR | set(MESES) | set(DIAS)
              | set(NUMEROS) | {"mejores", "peores", "mayores", "menores", "ultimo", "ultima", "ultimos", "ultimas", "pasado", "pasada", "anterior",
                                "primer", "primero", "primeros", "primeras", "segundo", "tercer", "cuarto", "fin", "ticket", "mil", "millon", "millones", "setiembre",
                                "superior", "inferior", "arriba", "debajo", "encima"}).union(*SINONIMOS)

_TOKEN = re.compile(r"\d{1,2}/\d{1,2}/\d{2,4}|\d+(?:[.,]\d+)*|[^\W\d_]+|%|>=|<=|>|<")
_MES = r"(?:" + "|".join(MESES) + r"|setiembre)"
_ANIO = r"(?:19|20)\d\d"
_NUM = r"(\d+(?:[.,]\d+)*(?: (?:mil|millon|millones))?)"
_MAYOR = r"(?:mas|mayor|mayores|superior|superiores|arriba|encima) (?:de|a|que|al) "
_MENOR = r"(?:menos|menor|menores|inferior|inferiores|debajo) (?:de|a|que|al) "


@dataclass(frozen=True)
class Filtro:
    """Una condición. `clase` dice cómo se compara la columna con `valores`."""
    columna: str
    clase: str      # valores, excluir, meses, anios, dias, fechas, entre, >, >=, <, <=
    valores: tuple


@dataclass(frozen=True)
class Consulta:
    medida: str | None = None            # None: se cuentan filas
    calculo: str = "count"               # sum, mean, median, max, min, count o nunique
    grupos: tuple[str, ...] = ()
    tiempo: str | None = None            # dia, semana, mes, trimestre, anio o dia_semana
    fecha: str | None = None
    filtros: tuple[Filtro, ...] = ()
    top: int | None = None
    ascendente: bool = False
    porcentaje: bool = False
    sin_entender: tuple[str, ...] = ()
    corregidas: tuple[tuple[str, str], ...] = ()


# ---------------------------------------------------------------- 1) Entender
@lru_cache(maxsize=20_000)
def _raices(palabra: str) -> frozenset[str]:
    """La palabra y sus posibles singulares: 'vendedores' -> vendedores, vendedore, vendedor."""
    formas = {palabra}
    if len(palabra) > 3 and palabra.endswith("s"):
        formas.add(palabra[:-1])
        if palabra.endswith("es"):
            formas.add(palabra[:-2])
    return frozenset(formas)


def _iguales(a: str, b: str) -> bool:
    return not _raices(a).isdisjoint(_raices(b))


def _en(palabra: str, conjunto) -> str | None:
    """La forma de `palabra` que está en el conjunto (o None)."""
    return next((f for f in sorted(_raices(palabra), key=len, reverse=True) if f in conjunto), None)


def _palabras(texto: str) -> list[str]:
    return _TOKEN.findall(normalizar(texto))


def _partes_de_nombre(columna: str) -> tuple[str, ...]:
    """'precio_unitario' y 'PrecioUnitario' -> ('precio', 'unitario')."""
    return tuple(_palabras(re.sub(r"(?<=[a-z])(?=[A-Z])", " ", str(columna)).replace("_", " ")))


def _a_numero(texto: str) -> float:
    """'1.500,5' -> 1500.5 · '2 mil' -> 2000 · '1.5' -> 1.5"""
    numero, _, escala = texto.partition(" ")
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", numero):
        numero = numero.replace(".", "")
    return float(numero.replace(",", ".")) * {"": 1, "mil": 1e3}.get(escala, 1e6)


class _Lector:
    """Las palabras de la pregunta, y cuáles ya se usaron."""

    def __init__(self, palabras: list[str]):
        self.palabras = palabras
        self.usadas = [False] * len(palabras)

    def buscar(self, patron: str):
        """Recorre las coincidencias del patrón en palabras todavía libres y las marca como usadas."""
        texto = " ".join(self.palabras)
        for m in re.finditer(rf"(?<!\S)(?:{patron})(?!\S)", texto):
            inicio = texto[:m.start()].count(" ")
            fin = inicio + m.group().count(" ") + 1
            if not any(self.usadas[inicio:fin]):
                self.usar(inicio, fin)
                yield m, inicio, fin

    def usar(self, inicio: int, fin: int | None = None):
        for i in range(inicio, fin if fin is not None else inicio + 1):
            self.usadas[i] = True

    def libres(self):
        return ((i, p) for i, p in enumerate(self.palabras) if not self.usadas[i])

    def anterior(self, i: int, saltar=("a", "al", "de", "del", "el", "la", "las", "los", "en", "contar")) -> str:
        """La palabra previa que importa, salteando artículos."""
        i -= 1
        while i >= 0 and self.palabras[i] in saltar:
            i -= 1
        return self.palabras[i] if i >= 0 else ""


@dataclass
class Diccionario:
    """Lo que se puede nombrar en una pregunta sobre esta tabla."""
    columnas: dict[str, tuple[str, ...]]                   # columna -> palabras de su nombre
    valores: dict[str, list[tuple[tuple[str, ...], str, object]]]  # primera palabra -> (palabras, columna, valor)
    palabras: set[str]                                     # todas, para corregir errores de tipeo


def armar_diccionario(df: pd.DataFrame, tipos: dict[str, list[str]]) -> Diccionario:
    columnas = {c: partes for c in df.columns if (partes := _partes_de_nombre(c))}
    valores, palabras = {}, {p for partes in columnas.values() for p in partes}
    for col in tipos["categoricas"] + tipos["otras"]:
        if pd.api.types.is_numeric_dtype(df[col]) or df[col].nunique() > MAX_VALORES:
            continue  # también saltea las columnas de verdadero o falso
        for valor in df[col].dropna().unique():
            partes = tuple(_palabras(valor))
            # Un valor que es solo un número o una palabra vacía ("de") confunde más de lo que ayuda.
            if not partes or all(p in VACIAS or not p.isalpha() for p in partes) or len(partes) > 8:
                continue
            for raiz in _raices(partes[0]):
                valores.setdefault(raiz, []).append((partes, col, valor))
            palabras.update(partes)
    return Diccionario(columnas, valores, palabras)


def _corregir(palabras: list[str], dic: Diccionario) -> tuple[list[str], list[tuple[str, str]]]:
    """Arregla errores de tipeo: 'vendedro' -> 'vendedor'. Solo toca palabras que no conoce."""
    corregidas, vocabulario = [], None
    salida = []
    for p in palabras:
        conocida = not p.isalpha() or len(p) < 4 or _en(p, _CONOCIDAS) or _en(p, dic.palabras)
        if not conocida:
            vocabulario = vocabulario or [v for v in sorted(dic.palabras | (_CONOCIDAS - VACIAS)) if len(v) >= 4]
            parecida = get_close_matches(p, vocabulario, n=1, cutoff=0.82)
            if parecida:
                corregidas.append((p, parecida[0]))
                p = parecida[0]
        salida.append(NUMEROS.get(p, p))
    return salida, corregidas


def _filtros_de_fecha(lector: _Lector, col: str, fechas: pd.Series, es_valor: Callable[[int], bool]) -> list[Filtro]:
    """Años, meses, trimestres, 'últimos 30 días', fechas escritas… Lo relativo cuenta desde el último dato."""
    ultimo = fechas.max().normalize()
    dia = pd.Timedelta(days=1)
    filtros = []
    unidad = {"dia": "D", "semana": "W-SUN", "mes": "M", "trimestre": "Q", "ano": "Y"}

    def fecha(texto: str) -> pd.Timestamp | None:
        d, m, a = texto.split("/")
        return pd.to_datetime(f"{d}/{m}/{a if len(a) == 4 else '20' + a}", dayfirst=True, errors="coerce")

    def rango(desde, hasta):
        if not (pd.isna(desde) or pd.isna(hasta)):
            filtros.append(Filtro(col, "fechas", (desde, hasta)))

    for m, *_ in lector.buscar(r"ultim[oa]s? (\d+) (dia|semana|mes|trimestre|ano)(?:e?s)?"):
        cantidad, que = min(int(m[1]), 5000), m[2]
        if que in ("dia", "semana"):
            rango(ultimo - pd.Timedelta(days=cantidad * (7 if que == "semana" else 1) - 1), ultimo)
        else:
            periodo = ultimo.to_period(unidad[que])
            rango((periodo - (min(cantidad, 400) - 1)).start_time, periodo.end_time.normalize())
    for m, *_ in lector.buscar(r"(?:ultim[oa]|este|esta) (dia|semana|mes|trimestre|ano)|(dia|semana|mes|trimestre|ano) (?:pasad[oa]|anterior)"):
        periodo = ultimo.to_period(unidad[m[1] or m[2]]) - (0 if m[1] else 1)
        rango(periodo.start_time, periodo.end_time.normalize())
    for m, *_ in lector.buscar(rf"(primer|segundo|tercer|cuarto) trimestre(?: (?:de |del )?({_ANIO}))?"):
        t = ["primer", "segundo", "tercer", "cuarto"].index(m[1])
        filtros.append(Filtro(col, "meses", (3 * t + 1, 3 * t + 2, 3 * t + 3)))
        if m[2]:
            filtros.append(Filtro(col, "anios", (int(m[2]),)))
    f = r"(\d{1,2}/\d{1,2}/\d{2,4})"
    for m, *_ in lector.buscar(rf"(?:entre|desde|del?) (?:el )?{f} (?:y|a|al|hasta) (?:el )?{f}"):
        rango(fecha(m[1]), fecha(m[2]))
    for m, *_ in lector.buscar(rf"(desde|hasta)? ?(?:el )?{f}"):
        d = fecha(m[2])
        rango(fechas.min().normalize() if m[1] == "hasta" else d, ultimo if m[1] == "desde" else d)

    def numero_de_mes(nombre: str) -> int:
        return MESES.index("septiembre" if nombre == "setiembre" else nombre) + 1

    meses, anios, dias = [], [], []
    for m, *_ in lector.buscar(rf"(?:entre|desde|de) ({_MES}) (?:y|a|hasta) ({_MES})"):
        a, b = numero_de_mes(m[1]), numero_de_mes(m[2])
        meses += range(a, b + 1) if a <= b else [*range(a, 13), *range(1, b + 1)]
    for i, palabra in list(lector.libres()):
        # "Julio" puede ser un vendedor: es el mes solo si dice "en julio" o "julio de 2025".
        if re.fullmatch(_MES, palabra):
            siguiente = " ".join(lector.palabras[i + 1:i + 3])
            if not es_valor(i) or (i and lector.palabras[i - 1] == "en") or re.match(rf"(?:del? )?{_ANIO}", siguiente):
                meses.append(numero_de_mes(palabra))
                lector.usar(i)
        elif (_en(palabra, DIAS) or palabra in DIAS) and not es_valor(i):
            dias.append(next(n for n, d in enumerate(DIAS) if _iguales(d, palabra)))
            lector.usar(i)
    for *_, in lector.buscar(r"(?:fin|fines) de semana"):
        dias += [5, 6]
    for m, *_ in lector.buscar(rf"(desde|hasta) (?:el )?(?:ano )?({_ANIO})"):
        anio = int(m[2])
        rango(fechas.min().normalize() if m[1] == "hasta" else pd.Timestamp(anio, 1, 1),
              ultimo if m[1] == "desde" else pd.Timestamp(anio, 12, 31))
    for m, *_ in lector.buscar(rf"(?:(?:en )?el ano |ano )?({_ANIO})"):
        anios.append(int(m[1]))
    for clase, lista in (("meses", meses), ("anios", anios), ("dias", dias)):
        if lista:
            filtros.append(Filtro(col, clase, tuple(dict.fromkeys(lista))))
    return [f for f in filtros if f.clase != "fechas" or f.valores[0] <= f.valores[1] + dia]


def _buscar_nombres(lector: _Lector, dic: Diccionario, evitar: set[str]):
    """Encuentra columnas y valores nombrados. Gana la frase más larga; a igualdad, la columna."""
    columnas: list[tuple[int, int, str]] = []
    valores: list[tuple[int, int, str, object]] = []
    palabras = lector.palabras

    def coincide(partes: tuple[str, ...], i: int) -> bool:
        fin = i + len(partes)
        return fin <= len(palabras) and not any(lector.usadas[i:fin]) and all(map(_iguales, partes, palabras[i:fin]))

    i = 0
    while i < len(palabras):
        candidatas = [(len(partes), 1, col, None) for col, partes in dic.columnas.items()
                      if coincide(partes, i) and not (len(partes) == 1 and _en(partes[0], evitar))]
        vistos = {}
        for raiz in _raices(palabras[i]):
            for partes, col, valor in dic.valores.get(raiz, ()):
                if coincide(partes, i):
                    vistos[(col, str(valor))] = (len(partes), 0, col, valor)
        candidatas += vistos.values()
        if not candidatas:
            i += 1
            continue
        largo, es_columna, col, valor = max(candidatas, key=lambda c: c[:2])
        if es_columna:
            columnas.append((i, i + largo, col))
        else:
            # "Norte" y "norte" pueden ser dos valores de la misma columna: van los dos.
            for n, _, otra, v in vistos.values():
                if n == largo and otra == col:
                    valores.append((i, i + largo, col, v))
        lector.usar(i, i + largo)
        i += largo

    # Lo que quedó: parte de un nombre ("precio" por precio_unitario) o un sinónimo ("zona" por region).
    for i, palabra in list(lector.libres()):
        if len(palabra) < 4 or palabra in VACIAS or _en(palabra, evitar) or _en(palabra, CALCULOS):
            continue
        parecidos = next((s for s in SINONIMOS if _en(palabra, s)), set())
        col = (next((c for c, partes in dic.columnas.items() if any(_iguales(palabra, p) for p in partes)), None)
               or next((c for c, partes in dic.columnas.items() if any(_en(p, parecidos) for p in partes)), None))
        if col and not (_en(palabra, VENTA | REGISTRO)):
            columnas.append((i, i + 1, col))
            lector.usar(i)
    return sorted(columnas), sorted(valores, key=lambda v: v[0])


def interpretar(pregunta: str, df: pd.DataFrame, tipos: dict[str, list[str]], principal: str | None = None,
                promedios: list[str] = (), dic: Diccionario | None = None) -> Consulta | None:
    """Pasa la pregunta a una consulta. None si no reconoció nada.

    `principal` es la medida que se usa cuando dice "ventas" o no nombra ninguna.
    """
    dic = dic or armar_diccionario(df, tipos)
    palabras, corregidas = _corregir(_palabras(pregunta), dic)
    lector = _Lector(palabras)
    numericas = set(tipos["numericas"])
    principal = principal or next((c for c in tipos["numericas"] if c not in promedios), None)

    def es_valor(i: int) -> bool:
        return any(len(partes) == 1 for r in _raices(palabras[i]) for partes, *_ in dic.valores.get(r, ()))

    # Primero los números con comparación: en "más de 2000", 2000 no es un año.
    comparaciones = []
    for clase, patron in (("entre", rf"entre {_NUM} y {_NUM}"), (">=", rf"(?:al menos|>=|desde) {_NUM}"), ("<=", rf"(?:hasta|como maximo|<=) {_NUM}"),
                          (">", rf"(?:{_MAYOR}|> ){_NUM}"), ("<", rf"(?:{_MENOR}|< ){_NUM}")):
        for m, inicio, fin in lector.buscar(patron):
            siguiente = palabras[fin] if fin < len(palabras) else ""
            numeros = [_a_numero(g) for g in m.groups()]
            anios = clase in ("entre", ">=", "<=") and tipos["fechas"] and all(re.fullmatch(_ANIO, g) for g in m.groups())
            if anios and not _en(siguiente, {"unidad"}):  # "desde 2024": es una fecha
                if clase == "entre":
                    comparaciones.append((inicio, fin, "anios", tuple(range(int(numeros[0]), min(int(numeros[1]), int(numeros[0]) + 200) + 1))))
                else:
                    lector.usadas[inicio:fin] = [False] * (fin - inicio)
                continue
            comparaciones.append((inicio, fin, clase, tuple(numeros)))

    # La fecha: la que nombró, o la primera que tenga datos.
    fechas = [c for c in tipos["fechas"] if df[c].notna().any()]
    fecha = next((c for c in fechas if (partes := dic.columnas.get(c)) and len(fechas) > 1
                  and re.search(rf"(?<!\S){re.escape(' '.join(partes))}(?!\S)", " ".join(palabras))), fechas[0] if fechas else None)
    filtros: list[Filtro] = []
    tiempo = None
    if fecha:
        for *_, in lector.buscar(r"dias? de (?:la )?semana"):
            tiempo = "dia_semana"
        filtros += _filtros_de_fecha(lector, fecha, df[fecha], es_valor)

    columnas, valores = _buscar_nombres(lector, dic, set(TIEMPOS) if fecha else set())
    columnas = [(i, f, c) for i, f, c in columnas if c not in tipos["fechas"]]

    # Valores: "en Norte", "de Ana y Bruno", "sin Ropa".
    incluidos, excluidos = {}, {}
    for inicio, _, col, valor in valores:
        grupo = excluidos if lector.anterior(inicio) in EXCLUIR or (palabras[inicio - 1] in ("y", "ni") and inicio
                                                                     and excluidos and not incluidos) else incluidos
        grupo.setdefault(col, []).append(valor)
        if grupo is excluidos:
            for i in range(inicio):
                if palabras[i] in EXCLUIR and not lector.usadas[i]:
                    lector.usar(i)
    filtros += [Filtro(c, "valores", tuple(dict.fromkeys(v))) for c, v in incluidos.items()]
    filtros += [Filtro(c, "excluir", tuple(dict.fromkeys(v))) for c, v in excluidos.items()]
    # "la región Norte": nombra la columna solo para presentar el valor, no pide abrir por región.
    presentadas = {(i, c) for i, f, c in columnas for vi, _, vc, _ in valores if c == vc and vi == f}
    columnas = [(i, f, c) for i, f, c in columnas if (i, c) not in presentadas]

    # Comparaciones: van con la columna numérica de al lado, o con la medida principal.
    for inicio, fin, clase, numeros in comparaciones:
        if clase == "anios":
            filtros.append(Filtro(fecha, "anios", numeros))
            continue
        cerca = [(abs(i - inicio), i, f, c) for i, f, c in columnas if c in numericas and (0 <= inicio - f <= 2 or i == fin)]
        if cerca:
            _, i, f, col = min(cerca)
            columnas.remove((i, f, col))
        else:
            col = principal
        if col is None:
            lector.usadas[inicio:fin] = [False] * (fin - inicio)
            continue
        filtros.append(Filtro(col, clase, tuple(numeros)))

    libres = dict(lector.libres())
    formas = {i: _raices(p) for i, p in libres.items()}

    def hay(conjunto) -> bool:
        encontradas = [i for i, f in formas.items() if not f.isdisjoint(conjunto)]
        for i in encontradas:
            lector.usar(i)
        return bool(encontradas)

    # Qué se calcula
    cuantos = next((i for i, p in enumerate(palabras) if p in ("cuantos", "cuantas")), None)
    calculo = next((CALCULOS[f] for i, fs in sorted(formas.items()) for f in fs if f in CALCULOS and CALCULOS[f] != "sum"), None)
    hubo_calculo = hay(CALCULOS)
    hubo_venta, hubo_registro, hubo_ticket = hay(VENTA), hay(REGISTRO), hay({"ticket"})
    porcentaje = hay(PORCENTAJE)
    grupos: list[str] = []
    medida, contar = None, False
    if cuantos is not None:
        siguiente = next(((i, f, c) for i, f, c in columnas if i == cuantos + 1), None)
        if siguiente and siguiente[2] not in numericas:  # "cuántos vendedores": valores distintos
            columnas.remove(siguiente)
            medida, calculo = siguiente[2], "nunique"
        elif not siguiente:
            contar = True
    if "cantidad" in palabras:  # "cantidad de operaciones": contar, aunque haya una columna cantidad
        i = palabras.index("cantidad")
        if palabras[i + 1:i + 2] == ["de"] and i + 2 < len(palabras) and _en(palabras[i + 2], REGISTRO | {"venta"}):
            contar = True
            columnas = [c for c in columnas if c[0] != i]
            lector.usar(i)
    if hubo_registro and not hubo_venta:
        contar = True
    for i, _, col in columnas:
        por = i > 0 and lector.anterior(i, saltar=("el", "la", "los", "las")) in ("por", "cada", "segun")
        if col in numericas and not (por and df[col].nunique() <= 30):
            medida = medida or col
        elif col not in grupos:
            grupos.append(col)
    if calculo != "nunique":
        if medida is None and contar:
            calculo = "count"
        else:
            medida = medida or principal
            if medida is None:
                calculo = "count"
            else:
                calculo = calculo or ("mean" if hubo_ticket or (medida in promedios and not hubo_calculo) else "sum")

    # Cómo se abre: por tiempo, por quién, por dónde
    if tiempo is None and fecha:
        for i, fs in sorted(formas.items()):
            forma = next((f for f in fs if f in TIEMPOS), None)
            if forma and not lector.usadas[i]:
                tiempo = TIEMPOS[forma]
                lector.usar(i)
                break
        if tiempo is None and (hay(EVOLUCION) or "cuando" in palabras):
            tiempo = "mes" if "cuando" in palabras else _tiempo_natural(df[fecha])
        else:
            hay(EVOLUCION)
    for palabra, clase in (("quien", QUIEN), ("quienes", QUIEN), ("donde", DONDE)):
        if palabra in palabras and not grupos:
            grupos += [c for c, partes in dic.columnas.items() if any(_en(p, clase) for p in partes) and c not in numericas][:1]
    # "Norte contra Sur" o "2024 y 2025": si nombra varios y no pide otra cosa, se muestran por separado.
    if not grupos and not tiempo:
        varios = next((f for f in filtros if f.clase in ("valores", "anios") and len(f.valores) > 1), None)
        if varios and varios.clase == "valores" and len({str(v).casefold() for v in varios.valores}) > 1:
            grupos.append(varios.columna)
        elif varios and varios.clase == "anios":
            tiempo = "anio"
    grupos = grupos[:1 if tiempo else 2]

    # Orden y cantidad
    menos, mas = hay(MENOS), hay(MAS)
    top = None
    if grupos or tiempo:
        for i, p in lector.libres():
            if p.isdigit() and 1 <= int(p) <= 100:
                top = int(p)
                lector.usar(i)
                break
    elif calculo == "sum" and (mas or menos):  # "la venta más alta": no hay grupos para ordenar, es un máximo
        calculo = "max" if mas else "min"
    hay({"primero", "primera", "ano", "fecha"})

    sin_entender = tuple(p for _, p in lector.libres() if p not in VACIAS and not _en(p, VACIAS))
    entendio = bool(columnas or valores or filtros or grupos or tiempo or hubo_calculo or hubo_venta or hubo_registro or hubo_ticket
                    or calculo == "nunique")
    if not entendio:
        return None
    if porcentaje and calculo not in ("sum", "count"):
        porcentaje = False
    return Consulta(medida, calculo, tuple(grupos), tiempo, fecha, tuple(filtros), top, menos and not mas, porcentaje,
                    sin_entender, tuple(corregidas))


def _tiempo_natural(fechas: pd.Series) -> str:
    return {"D": "dia", "W-MON": "semana", "MS": "mes", "QS": "trimestre"}[granularidad(fechas.dropna())[0]]


# ---------------------------------------------------------------- 2) Calcular
def _mascara(df: pd.DataFrame, f: Filtro) -> pd.Series:
    serie = df[f.columna]
    match f.clase:
        case "valores":
            return serie.isin(f.valores)
        case "excluir":
            return ~serie.isin(f.valores)
        case "meses":
            return serie.dt.month.isin(f.valores)
        case "anios":
            return serie.dt.year.isin(f.valores)
        case "dias":
            return serie.dt.day_of_week.isin(f.valores)
        case "fechas":
            return (serie >= f.valores[0]) & (serie < f.valores[1] + pd.Timedelta(days=1))
        case "entre":
            return serie.between(*sorted(f.valores))
        case ">":
            return serie > f.valores[0]
        case ">=":
            return serie >= f.valores[0]
        case "<":
            return serie < f.valores[0]
        case _:
            return serie <= f.valores[0]


def _filtrar(df: pd.DataFrame, filtros) -> pd.DataFrame:
    for f in filtros:
        df = df[_mascara(df, f)]
    return df


FRECUENCIA = {"dia": "D", "semana": "W-MON", "mes": "MS", "trimestre": "QS", "anio": "YS"}


def _agregar(grupos, consulta: Consulta):
    return grupos.size() if consulta.calculo == "count" else grupos[consulta.medida].agg(consulta.calculo)


@dataclass
class Resultado:
    filas: int                              # filas que entraron en la cuenta
    total: float                            # el cálculo sin abrir por nada
    tabla: pd.Series | pd.DataFrame | None  # abierto por grupos (DataFrame si son dos)
    completa: pd.Series | None = None       # la serie de un grupo antes de recortar al top


def ejecutar(df: pd.DataFrame, consulta: Consulta) -> Resultado:
    datos = _filtrar(df, consulta.filtros)
    total = float(len(datos)) if consulta.calculo == "count" else float(datos[consulta.medida].agg(consulta.calculo)) if len(datos) else np.nan
    if consulta.porcentaje and not consulta.grupos and not consulta.tiempo:
        # "¿Qué porcentaje de las ventas es de Ana?": lo de Ana sobre todo lo del mismo período.
        base = _filtrar(df, _filtros_de_periodo(consulta))
        denominador = len(base) if consulta.calculo == "count" else base[consulta.medida].sum()
        return Resultado(len(datos), total / denominador if denominador else np.nan, None)
    if datos.empty or not (consulta.grupos or consulta.tiempo):
        return Resultado(len(datos), total, None)

    claves = []
    if consulta.tiempo == "dia_semana":
        datos = datos.dropna(subset=[consulta.fecha])
        claves.append(datos[consulta.fecha].dt.day_of_week.rename("día"))
    elif consulta.tiempo:
        datos = datos.dropna(subset=[consulta.fecha])
        claves.append(pd.Grouper(key=consulta.fecha, freq=FRECUENCIA[consulta.tiempo], closed="left", label="left"))
    for col in consulta.grupos:
        serie = datos[col]
        claves.append((como_texto(serie) if pd.api.types.is_numeric_dtype(serie) else serie.astype(str)).where(serie.notna(), VACIO)
                      .astype(str).rename(col))
    if datos.empty:
        return Resultado(0, total, None)
    tabla = _agregar(datos.groupby(claves), consulta)
    if len(claves) == 2:
        tabla = tabla.unstack()
        if consulta.calculo in ("sum", "count", "nunique"):
            tabla = tabla.fillna(0)
        orden = _agregar(datos.groupby(claves[1]), consulta).sort_values(ascending=False).index
        tabla = tabla[orden]
        if not consulta.tiempo:
            filas = _agregar(datos.groupby(claves[0]), consulta).sort_values(ascending=consulta.ascendente).index
            tabla = tabla.loc[filas]
            tabla = tabla.head(consulta.top) if consulta.top else tabla
        elif consulta.top:
            tabla = tabla.iloc[:, :consulta.top]
        if consulta.porcentaje and total:
            tabla = tabla / total
        completa = None
    else:
        if consulta.porcentaje and total:
            tabla = tabla / total
        completa = tabla
        if not consulta.tiempo:
            tabla = tabla.sort_values(ascending=consulta.ascendente, kind="stable")
            vacios = tabla.index == VACIO  # lo que no tiene nombre va al final: no puede ganar un ranking
            tabla = completa = pd.concat([tabla[~vacios], tabla[vacios]]) if not (consulta.top and (~vacios).any()) else tabla[~vacios]
            tabla = tabla.head(consulta.top) if consulta.top else tabla
        elif consulta.top:  # "los 3 mejores meses": se eligen por valor y se muestran en orden de fecha
            tabla = tabla.dropna().sort_values(ascending=consulta.ascendente, kind="stable").head(consulta.top).sort_index()
    if consulta.tiempo == "dia_semana":
        tabla = tabla.set_axis([DIAS_LINDOS[d] for d in tabla.index])
        completa = None if completa is None else completa.set_axis([DIAS_LINDOS[d] for d in completa.index])
    return Resultado(len(datos), total, tabla, completa)


def _filtros_de_periodo(consulta: Consulta) -> list[Filtro]:
    return [f for f in consulta.filtros if f.columna == consulta.fecha]


# ---------------------------------------------------------------- 3) Explicar: en palabras, en DAX y en Pandas
NOMBRE_CALCULO = {"sum": "suma", "mean": "promedio", "median": "mediana", "max": "máximo", "min": "mínimo", "count": "cantidad",
                  "nunique": "valores distintos"}
NOMBRE_TIEMPO = {"dia": "día", "semana": "semana", "mes": "mes", "trimestre": "trimestre", "anio": "año", "dia_semana": "día de la semana"}


def _lista(cosas, y: str = "y") -> str:
    cosas = [str(c) for c in cosas]
    if len(cosas) > 6:
        cosas = [*cosas[:5], f"{len(cosas) - 5} más"]
    return cosas[0] if len(cosas) == 1 else f"{', '.join(cosas[:-1])} {y} {cosas[-1]}"


def _numero_entero(v: float) -> str:
    """5000.5 -> '5.000,5': sin abreviar, porque es lo que escribió la persona."""
    return f"{v:,.10g}".replace(",", "_").replace(".", ",").replace("_", ".")


def _describir_filtro(f: Filtro) -> str:
    negrita = [f"**{md(_numero_entero(v) if isinstance(v, float) else v)}**" for v in f.valores]
    match f.clase:
        case "valores":
            return f"{md(f.columna)} es {_lista(negrita, 'o')}"
        case "excluir":
            return f"{md(f.columna)} no es {_lista(negrita, 'ni')}"
        case "meses":
            return f"**{_lista(MESES[m - 1] for m in f.valores)}**"
        case "anios":
            return f"año {_lista(negrita)}"
        case "dias":
            return f"**{_lista(DIAS_LINDOS[d].lower() for d in f.valores)}**"
        case "fechas":
            return f"del **{f.valores[0]:%d/%m/%Y}** al **{f.valores[1]:%d/%m/%Y}**"
        case "entre":
            return f"{md(f.columna)} entre {negrita[0]} y {negrita[1]}"
        case _:
            return f"{md(f.columna)} {'mayor' if '>' in f.clase else 'menor'}{' o igual' if '=' in f.clase else ''} a {negrita[0]}"


def _que(consulta: Consulta) -> str:
    if consulta.calculo == "count":
        return "cantidad de registros"
    if consulta.calculo == "nunique":
        return f"cantidad de valores distintos de {consulta.medida}"
    return f"{NOMBRE_CALCULO[consulta.calculo]} de {consulta.medida}"


def describir(consulta: Consulta) -> str:
    """Lo que se entendió, en Markdown. Se muestra siempre, para que un malentendido salte a la vista."""
    texto = f"{'porcentaje de la ' if consulta.porcentaje else ''}**{md(_que(consulta))}**"
    por = ([NOMBRE_TIEMPO[consulta.tiempo]] if consulta.tiempo else []) + list(consulta.grupos)
    if por:
        texto += " por " + _lista(f"**{md(p)}**" for p in por)
    if consulta.top:
        texto += f", {'los más bajos' if consulta.ascendente else 'los más altos'} (**{consulta.top}**)"
    elif consulta.ascendente and por:
        texto += ", de menor a mayor"
    if consulta.filtros:
        texto += " · solo " + " · ".join(_describir_filtro(f) for f in consulta.filtros)
    return texto


def _dax_valor(v) -> str:
    if isinstance(v, (bool, np.bool_)):
        return "TRUE()" if v else "FALSE()"
    if isinstance(v, (int, float, np.number)):
        return f"{v:g}" if abs(v) < 1e6 else repr(int(v) if float(v).is_integer() else float(v))
    if isinstance(v, pd.Timestamp):
        return f"DATE({v.year}, {v.month}, {v.day})"
    return '"' + str(v).replace('"', '""') + '"'


def _dax_col(col: str) -> str:
    return f"Datos[{str(col).replace(']', ']]')}]"


def _dax_filtro(f: Filtro) -> str:
    col, valores = _dax_col(f.columna), [_dax_valor(v) for v in f.valores]
    izquierda = {"meses": f"MONTH({col})", "anios": f"YEAR({col})", "dias": f"WEEKDAY({col}, 2)"}.get(f.clase, col)
    if f.clase == "dias":
        valores = [str(v + 1) for v in f.valores]
    if f.clase in ("valores", "meses", "anios", "dias", "excluir"):
        condicion = f"{izquierda} = {valores[0]}" if len(valores) == 1 else f"{izquierda} IN {{ {', '.join(valores)} }}"
        return f"NOT ({condicion})" if f.clase == "excluir" else condicion
    if f.clase == "fechas":
        return f"{col} >= {valores[0]} && {col} < {_dax_valor(f.valores[1] + pd.Timedelta(days=1))}"
    if f.clase == "entre":
        a, b = sorted(f.valores)
        return f"{col} >= {_dax_valor(a)} && {col} <= {_dax_valor(b)}"
    return f"{col} {f.clase} {valores[0]}"


def a_dax(consulta: Consulta) -> str:
    """La misma cuenta como se escribiría en Power BI, con una tabla que se llama Datos."""
    funcion = {"sum": "SUM", "mean": "AVERAGE", "median": "MEDIAN", "max": "MAX", "min": "MIN", "nunique": "DISTINCTCOUNT"}
    base = "COUNTROWS(Datos)" if consulta.calculo == "count" else f"{funcion[consulta.calculo]}({_dax_col(consulta.medida)})"

    def calcular(filtros) -> str:
        if not filtros:
            return base
        return "CALCULATE(\n    " + ",\n    ".join([base, *map(_dax_filtro, filtros)]) + "\n)"

    medida = calcular(consulta.filtros)
    abre = [_dax_col(c) for c in consulta.grupos]
    if consulta.tiempo:
        # En Power BI el tiempo se abre con las columnas de una tabla Calendario relacionada con la fecha.
        nombres = {"dia": "Fecha", "semana": "Semana", "mes": "AñoMes", "trimestre": "AñoTrimestre", "anio": "Año", "dia_semana": "Día de la semana"}
        abre.insert(0, f"Calendario[{nombres[consulta.tiempo]}]")
    if not abre:
        if consulta.porcentaje:
            return f"Resultado =\nVAR parte = {medida}\nVAR todo = {calcular(_filtros_de_periodo(consulta))}\nRETURN DIVIDE(parte, todo)"
        return f"Resultado =\n{medida}"
    if consulta.porcentaje:
        todo = "CALCULATE(\n    " + ",\n    ".join([base, "ALLSELECTED(Datos)", *map(_dax_filtro, consulta.filtros)]) + "\n)"
        medida = f"VAR parte = {medida}\nVAR todo = {todo}\nRETURN DIVIDE(parte, todo)"
    definicion = f"DEFINE MEASURE Datos[Resultado] =\n{medida}\n\nEVALUATE\n"
    tabla = f"SUMMARIZECOLUMNS({', '.join(abre)}, \"Resultado\", [Resultado])"
    sentido = "ASC" if consulta.ascendente else "DESC"
    if consulta.top:
        tabla = f"TOPN({consulta.top}, {tabla}, [Resultado], {sentido})"
    return definicion + tabla + f"\nORDER BY {abre[0] if consulta.tiempo else f'[Resultado] {sentido}'}"


def _py(v) -> str:
    if isinstance(v, pd.Timestamp):
        return f'"{v:%Y-%m-%d}"'
    return repr(v.item() if isinstance(v, np.generic) else v)


def _pandas_filtro(f: Filtro) -> str:
    col = f"df[{_py(f.columna)}]"
    izquierda = {"meses": f"{col}.dt.month", "anios": f"{col}.dt.year", "dias": f"{col}.dt.day_of_week"}.get(f.clase, col)
    if f.clase in ("valores", "excluir", "meses", "anios", "dias"):
        lista = f"{izquierda}.isin([{', '.join(map(_py, f.valores))}])"
        return f"~{lista}" if f.clase == "excluir" else lista
    if f.clase == "fechas":
        return f"({col} >= {_py(f.valores[0])}) & ({col} < {_py(f.valores[1] + pd.Timedelta(days=1))})"
    if f.clase == "entre":
        return f"{col}.between({', '.join(map(_py, sorted(f.valores)))})"
    return f"({col} {f.clase} {_py(f.valores[0])})"


def a_pandas(consulta: Consulta) -> str:
    """La misma cuenta en Pandas. Es código que corre de verdad: las pruebas lo ejecutan y comparan."""
    lineas = []
    if consulta.filtros:
        lineas.append("datos = df[" + "\n          & ".join(_pandas_filtro(f) for f in consulta.filtros) + "]")
    else:
        lineas.append("datos = df")
    final = "size()" if consulta.calculo == "count" else f"[{_py(consulta.medida)}].{consulta.calculo}()"
    simple = "len(datos)" if consulta.calculo == "count" else f"datos{final}"
    if not (consulta.grupos or consulta.tiempo):
        if consulta.porcentaje:
            periodo = _filtros_de_periodo(consulta)
            lineas.append("todo = df[" + " & ".join(map(_pandas_filtro, periodo)) + "]" if periodo else "todo = df")
            simple += " / " + ("len(todo)" if consulta.calculo == "count" else f"todo{final}")
        return "\n".join([*lineas, f"resultado = {simple}"])
    claves = [_py(c) for c in consulta.grupos]
    if consulta.tiempo == "dia_semana":
        claves.insert(0, f"datos[{_py(consulta.fecha)}].dt.day_of_week")
    elif consulta.tiempo:
        claves.insert(0, f"pd.Grouper(key={_py(consulta.fecha)}, freq={_py(FRECUENCIA[consulta.tiempo])}, closed=\"left\", label=\"left\")")
    agrupado = f"datos.groupby([{', '.join(claves)}], dropna=False)" if len(claves) > 1 or not (consulta.tiempo or consulta.top) else f"datos.groupby({claves[0]})"
    lineas.append(f"resultado = {agrupado}{'.' if consulta.calculo == 'count' else ''}{final}")
    if consulta.porcentaje:
        lineas.append(f"resultado = resultado / {simple}")
    if len(claves) == 1 and (not consulta.tiempo or consulta.top):
        lineas.append(f"resultado = resultado.sort_values(ascending={consulta.ascendente})" + (f".head({consulta.top})" if consulta.top else ""))
    elif len(claves) == 2:
        lineas.append("resultado = resultado.unstack()")
    return "\n".join(lineas)


# ---------------------------------------------------------------- 4) Mostrar
def _periodo(valor, tiempo: str) -> str:
    if not isinstance(valor, pd.Timestamp):
        return str(valor).lower()
    if tiempo == "mes":
        return f"{MESES[valor.month - 1]} de {valor.year}"
    if tiempo == "trimestre":
        return f"trimestre {valor.quarter} de {valor.year}"
    if tiempo == "anio":
        return str(valor.year)
    return f"{'semana del ' if tiempo == 'semana' else ''}{valor:%d/%m/%Y}"


def responder(consulta: Consulta, r: Resultado) -> str:
    """La respuesta en una frase."""
    formato = (lambda v: formato_pct(v, 1)) if consulta.porcentaje else formato_numero
    if r.tabla is None:
        que = _que(consulta)
        if consulta.porcentaje:
            return f"Es el **{formato(r.total)}** de la {md(que)}."
        articulo = "El" if consulta.calculo in ("mean", "max", "min") else "La"
        return f"{articulo} {md(que)} es **{formato(r.total)}**."
    if isinstance(r.tabla, pd.DataFrame):
        apilada = r.tabla.stack().dropna()
        if apilada.empty:
            return "No hay valores para mostrar."
        fila, columna = apilada.idxmin() if consulta.ascendente else apilada.idxmax()
        valor = apilada[(fila, columna)]
        fila = _periodo(fila, consulta.tiempo) if consulta.tiempo else fila
        cual = f"**{md(columna)}** en **{md(fila)}**" if consulta.tiempo else f"**{md(fila)}** con **{md(columna)}**"
        return f"El valor más {'bajo' if consulta.ascendente else 'alto'} es el de {cual}: **{formato(valor)}**."
    serie = r.completa.dropna()
    if serie.empty:
        return "No hay valores para mostrar."
    if consulta.tiempo:
        alto, bajo = serie.idxmax(), serie.idxmin()
        if consulta.ascendente:
            alto, bajo = bajo, alto
        palabras = ("más bajo", "más alto") if consulta.ascendente else ("más alto", "más bajo")
        texto = f"El {'día' if consulta.tiempo == 'dia_semana' else 'período'} {palabras[0]} es **{md(_periodo(alto, consulta.tiempo))}**, con **{formato(serie[alto])}**."
        if len(serie) > 1:
            texto += f" El {palabras[1]}, {md(_periodo(bajo, consulta.tiempo))}, con {formato(serie[bajo])}."
        return texto
    primero = serie.index[0]
    parte = ""
    if consulta.calculo in ("sum", "count") and not consulta.porcentaje and r.total > 0 and serie.min() >= 0 and len(serie) > 1:
        parte = f" ({formato_pct(serie.iloc[0] / r.total)} del total)"
    texto = f"**{md(primero)}** tiene el valor más {'bajo' if consulta.ascendente else 'alto'}: **{formato(serie.iloc[0])}**{parte}."
    empatados = int((serie == serie.iloc[0]).sum())
    if empatados > 1:
        texto = f"Hay {empatados} empatados en **{formato(serie.iloc[0])}**: {_lista(f'**{md(v)}**' for v in serie.index[:empatados])}."
    elif len(serie) > 1:
        texto += f" Le sigue {md(serie.index[1])}, con {formato(serie.iloc[1])}."
    return texto


def _graficar(consulta: Consulta, r: Resultado):
    tabla, eje = r.tabla, _que(consulta)
    formato = (lambda v: formato_pct(v, 1)) if consulta.porcentaje else formato_numero
    numero = "%{y:.1%}" if consulta.porcentaje else "%{y:,.2f}"
    eje = f"% de {eje}" if consulta.porcentaje else eje
    seccion("Tu pregunta")
    fig = go.Figure()
    if consulta.tiempo and isinstance(tabla.index, pd.DatetimeIndex) and not consulta.top or isinstance(tabla, pd.DataFrame) and consulta.tiempo:
        series = tabla.iloc[:, :MAX_LINEAS] if isinstance(tabla, pd.DataFrame) else tabla.to_frame(eje)
        colores = paletas.mapa_colores(consulta.grupos[0], series.columns) if consulta.grupos else {eje: paletas.principal()}
        for nombre in series.columns:
            fig.add_scatter(x=series.index, y=series[nombre], mode="lines+markers", name=str(nombre),
                            line=dict(width=2.5, color=colores[str(nombre)]), marker=dict(size=7, line=dict(width=2, color="white")),
                            hovertemplate=numero)
        fig.update_layout(hovermode="x unified", yaxis_title=eje, yaxis_rangemode="tozero", showlegend=bool(consulta.grupos))
        if consulta.tiempo == "anio":
            fig.update_xaxes(tickformat="%Y", dtick="M12")
        alto = 340
        recortadas = tabla.shape[1] - MAX_LINEAS if isinstance(tabla, pd.DataFrame) else 0
    elif isinstance(tabla, pd.DataFrame):
        vista = tabla.iloc[:MAX_BARRAS, :8].iloc[::-1]
        colores = paletas.mapa_colores(consulta.grupos[1], vista.columns)
        for nombre in vista.columns:
            fig.add_bar(y=vista.index.astype(str), x=vista[nombre], orientation="h", name=str(nombre), marker_color=colores[str(nombre)],
                        hovertemplate="%{y}: " + numero.replace("%{y", "%{x") + f"<extra>{nombre}</extra>")
        apilar = consulta.calculo in ("sum", "count") and (vista.fillna(0) >= 0).all().all()
        fig.update_layout(barmode="stack" if apilar else "group", xaxis_title=eje, legend_traceorder="normal")
        fig.update_yaxes(type="category")
        alto = max(260, (38 if apilar else 22 * vista.shape[1]) * len(vista) + 100)
        recortadas = len(tabla) - MAX_BARRAS
    else:
        vista = tabla if consulta.tiempo else tabla.head(MAX_BARRAS)
        nombres = [_periodo(v, consulta.tiempo).capitalize() for v in vista.index] if consulta.tiempo else vista.index.astype(str)
        colores = [paletas.principal()] * len(vista) if consulta.tiempo else list(
            map(paletas.mapa_colores(consulta.grupos[0], vista.index).get, vista.index.astype(str)))
        fig.add_bar(y=list(nombres)[::-1], x=vista.values[::-1], orientation="h", marker_color=colores[::-1], marker_cornerradius=6,
                    text=[formato(v) for v in vista.values[::-1]], textposition="outside", cliponaxis=False,
                    hovertemplate="%{y}: " + numero.replace("%{y", "%{x") + "<extra></extra>")
        maximo, minimo = vista.max(), min(vista.min(), 0)
        if pd.notna(maximo) and maximo > 0:
            fig.update_xaxes(range=[minimo * 1.2, maximo * 1.2])
        fig.update_layout(xaxis_title=eje, xaxis_showticklabels=False)
        fig.update_yaxes(type="category")
        alto = max(200, 34 * len(vista) + 60)
        recortadas = len(tabla) - len(vista)
    if consulta.porcentaje and isinstance(tabla, (pd.DataFrame, pd.Series)):
        fig.update_layout(**({"yaxis_tickformat": ".0%"} if consulta.tiempo and fig.data[0].type == "scatter" else {"xaxis_tickformat": ".0%"}))
    mostrar(fig, alto, key="grafico_pregunta")
    if recortadas > 0:
        st.caption(f"El gráfico muestra los primeros {MAX_LINEAS if consulta.tiempo else MAX_BARRAS}. Hay {recortadas} más en la tabla.")


def sugerencias(df: pd.DataFrame, tipos: dict[str, list[str]], principal: str | None, vende: bool) -> list[str]:
    """Preguntas de ejemplo armadas con las columnas de este archivo."""
    cosa = "ventas" if vende else (principal or "registros").replace("_", " ")
    categoricas = [c for c in tipos["categoricas"] if 1 < df[c].nunique() and _partes_de_nombre(c)]
    fecha = next((c for c in tipos["fechas"] if df[c].notna().any()), None)
    nombre = [c.replace("_", " ") for c in categoricas]
    ideas = []
    if categoricas:
        ultima = categoricas[-1]
        ideas.append(f"{cosa} por {nombre[-1]}, top 3".capitalize() if principal else f"Cuántos registros por {nombre[-1]}")
        if fecha:
            ideas.append(f"Evolución de {cosa} por {nombre[0]}")
        if principal:
            textos = [v for v in df[ultima].dropna().unique() if isinstance(v, str) and 2 < len(v) < 25 and any(p.isalpha() for p in _palabras(v))]
            if textos:
                ideas.append(f"Qué porcentaje de {cosa} es de {textos[0]}")
        if len(categoricas) > 1:
            ideas.append(f"Promedio de {cosa} por {nombre[0]} y {nombre[1]}" if principal else f"Registros por {nombre[0]} y {nombre[1]}")
    if fecha:
        ideas.append(f"Cuál fue el mejor mes de {cosa}")
    return ideas[:5]


def _usar_sugerencia(clave: str):
    elegida = st.session_state[f"{clave}_ideas"]
    if elegida:
        st.session_state[clave] = elegida
        st.session_state[f"{clave}_ideas"] = None


def tarjeta(df: pd.DataFrame, tipos: dict[str, list[str]], principal: str | None, promedios: list[str], vende: bool, clave: str,
            diccionario: Callable[[], Diccionario]):
    """El contenido de la tarjeta. `df` ya viene con los filtros de la barra lateral."""
    st.markdown("##### :material/chat: Preguntale a tus datos")
    pregunta = st.text_input("Tu pregunta", key=clave, max_chars=200, label_visibility="collapsed", icon=":material/search:",
                             placeholder="Escribí como hablás: ventas por mes en 2025, los 3 mejores vendedores…")
    ideas = sugerencias(df, tipos, principal, vende)
    if ideas:
        st.pills("Ideas", ideas, key=f"{clave}_ideas", on_change=_usar_sugerencia, args=(clave,), label_visibility="collapsed")
    if not pregunta.strip():
        return
    consulta = interpretar(pregunta, df, tipos, principal, promedios, diccionario())
    if consulta is None:
        nombres = [c for c in df.columns if c in tipos["categoricas"] + tipos["numericas"]][:8]
        st.info("No reconocimos esa pregunta. Probá nombrando tus columnas: " + ", ".join(f"**{md(c)}**" for c in nombres) + ".",
                icon=":material/help:")
        return
    r = ejecutar(df, consulta)
    if r.filas == 0:
        st.warning("No hay datos que cumplan eso.", icon=":material/search_off:")
    else:
        st.markdown(f"#### {responder(consulta, r)}")
    notas = f"**Entendimos:** {describir(consulta)}"
    if consulta.corregidas:
        notas += "  \n:material/spellcheck: Leímos " + _lista(f"«{md(a)}» como «{md(b)}»" for a, b in consulta.corregidas) + "."
    st.caption(notas)
    if consulta.sin_entender:
        st.caption(":orange[:material/warning: No tuvimos en cuenta: " + _lista(f"«{md(p)}»" for p in consulta.sin_entender)
                   + ". Fijate si la respuesta es lo que buscabas.]")
    if r.tabla is not None and r.filas:
        _graficar(consulta, r)
    with st.expander("Ver la tabla y cómo se hace en DAX y Pandas", icon=":material/code:"):
        if r.tabla is not None and r.filas:
            vista = r.tabla.to_frame(_que(consulta)) if isinstance(r.tabla, pd.Series) else r.tabla
            if isinstance(vista.index, pd.DatetimeIndex):
                vista = vista.set_axis([_periodo(v, consulta.tiempo).capitalize() for v in vista.index])
            vista = (vista * 100).add_suffix(" (%)") if consulta.porcentaje else vista
            st.dataframe(vista.round(2), width="stretch",
                         column_config={c: st.column_config.NumberColumn(format="localized") for c in vista.columns})
        c1, c2 = st.columns(2)
        c1.markdown("**DAX** (tu tabla se llama `Datos`)")
        c1.code(a_dax(consulta), language=None, wrap_lines=True)
        c2.markdown("**Pandas**")
        c2.code(a_pandas(consulta), language="python", wrap_lines=True)
        if consulta.tiempo:
            c1.caption("El tiempo se abre con una tabla `Calendario` relacionada con tu fecha.")
