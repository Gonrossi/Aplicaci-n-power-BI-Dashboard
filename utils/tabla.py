"""Detecta en qué fila empieza la tabla.

Muchas planillas traen arriba un título, el logo, la fecha del reporte o filas vacías. Es lo que en
Power Query resolvés a mano con "Quitar filas superiores" + "Usar la primera fila como encabezado".
"""
import datetime as dt
import math
import re

# Con mirar el principio alcanza: los títulos nunca están en la fila 500.
FILAS_A_MIRAR = 100
# Cuántas filas de datos se miran debajo de un título para confirmar que lo es.
FILAS_DEBAJO = 10
# Una fila es "ancha" (de la tabla, no del membrete) si llena al menos esta parte de las columnas.
MIN_ANCHO = 0.6

_NUMERO_O_FECHA = re.compile(r"^[-+(]?(US\$|[$€])?\s*[-+]?\d[\d.,\s]*[%)]?$|^\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}([ T].*)?$")


def _vacia(valor) -> bool:
    return valor is None or valor != valor or (isinstance(valor, str) and not valor.strip())  # NaN != NaN


def _es_dato(valor) -> bool:
    """True si la celda es un número o una fecha (también si viene escrita como texto)."""
    if isinstance(valor, str):
        return bool(_NUMERO_O_FECHA.match(valor.strip()))
    return isinstance(valor, (int, float, dt.date, dt.time)) and not isinstance(valor, bool)


def _es_anio(valor) -> bool:
    """Los años sí pueden ser títulos: Producto | 2023 | 2024."""
    try:
        return float(valor) in range(1900, 2101)
    except (TypeError, ValueError):
        return False


def _parece_titulos(filas: list[list], i: int) -> bool:
    """Una fila de títulos es de texto, no se repite y tiene números o fechas debajo."""
    llenas = [(c, v) for c, v in enumerate(filas[i]) if not _vacia(v)]
    if any(_es_dato(v) and not _es_anio(v) for _, v in llenas) or len({str(v).strip() for _, v in llenas}) < len(llenas):
        return False
    debajo = []
    for fila in filas[i + 1:]:
        if not all(map(_vacia, fila)):
            debajo.append(fila)
        elif debajo:  # un renglón vacío corta el bloque (salvo que esté pegado a los títulos)
            break
    debajo = debajo[:FILAS_DEBAJO]
    for c, _ in llenas:
        valores = [f[c] for f in debajo if c < len(f) and not _vacia(f[c])]
        if valores and sum(map(_es_dato, valores)) > len(valores) / 2:
            return True
    return False


def fila_de_titulos(filas: list[list]) -> int:
    """Posición (desde 0) de la fila de títulos entre las primeras filas del archivo.

    1. El membrete llena pocas celdas: la tabla empieza en la primera fila ancha.
    2. Después de un renglón vacío puede venir la tabla de verdad: gana si parece de títulos y la
       primera no, o si es más ancha (arriba había datos sueltos, como "Cliente | Juan").
    """
    anchos = [sum(not _vacia(v) for v in fila) for fila in filas]
    maximo = max(anchos, default=0)
    if maximo == 0:
        return 0
    minimo = max(math.ceil(maximo * MIN_ANCHO), min(maximo, 2))
    anchas = [i for i, ancho in enumerate(anchos) if ancho >= minimo]
    primera = anchas[0]
    dudosa = not _parece_titulos(filas, primera)
    for i in anchas[1:]:
        if anchos[i - 1] == 0 and (dudosa or anchos[i] > anchos[primera]) and _parece_titulos(filas, i):
            return i
    return primera


def tiene_tabla(filas: list[list]) -> bool:
    """True si hay al menos dos filas con dos o más celdas (descarta portadas y hojas vacías)."""
    return sum(sum(not _vacia(v) for v in fila) >= 2 for fila in filas) >= 2
