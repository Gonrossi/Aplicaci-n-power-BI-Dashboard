"""Combinar tablas: sumar las filas de otro archivo, o traer columnas de otra tabla.

Son los dos botones de Power Query para juntar datos:
- "Anexar consultas" (apilar): enero, febrero y marzo uno abajo del otro. En Pandas es `pd.concat`.
- "Combinar consultas" (cruzar): a cada venta le trae los datos de su vendedor. Es el BUSCARV de Excel o el
  RELATED de DAX; en Pandas, un `merge` por la izquierda.

Cruzar nunca duplica filas: si una clave está repetida en la otra tabla, se usa la primera (como BUSCARV).
"""
import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

from utils.carga import EXTENSIONES, ErrorDeCarga
from utils.formulas import como_texto
from utils.graficos import formato_pct
from utils.hallazgos import md
from utils.preparar import ErrorDePaso, convertir
from utils.textos import normalizar

MAX_UNIONES = 24
MAX_FILAS = 2_000_000   # en la app online la memoria es poca
MIN_COMPATIBLES = 0.9   # valores que tienen que poder convertirse para respetar el tipo de la primera tabla


class ErrorDeUnion(ValueError):
    """Error con un mensaje pensado para mostrarle al usuario."""


@dataclass
class Union:
    """Una tabla sumada. `df` es la tabla ya leída y limpia."""
    nombre: str
    df: pd.DataFrame
    huella: str                      # identifica el archivo y la hoja: sirve para no sumar dos veces lo mismo
    modo: str                        # "apilar" o "cruzar"
    clave: str | None = None         # cruzar: la columna de la tabla principal
    clave_otra: str | None = None    # cruzar: la columna equivalente en la otra tabla
    columnas: list[str] = field(default_factory=list)  # cruzar: qué columnas traer
    con_origen: bool = False         # apilar: agregar una columna que diga de qué archivo vino cada fila


@dataclass
class Combinado:
    df: pd.DataFrame
    detalles: list[str]              # qué pasó con cada unión, en el mismo orden
    avisos: list[str | None]
    errores: dict[int, str]          # nº de unión -> por qué no se pudo aplicar
    promedios: list[str]             # números traídos de otra tabla: sumarlos fila por fila no tiene sentido


def _nombre_simple(nombre: str) -> str:
    """'Precio Unitario ' y 'precio_unitario' son la misma columna."""
    return re.sub(r"[\s_\-.]+", " ", normalizar(nombre)).strip()


def _equivalencias(principal: pd.DataFrame, otra: pd.DataFrame) -> dict[str, str]:
    """Columna de la otra tabla -> columna de la principal que se llama igual (sin mirar mayúsculas ni acentos)."""
    libres = {}
    for col in principal.columns:
        libres.setdefault(_nombre_simple(col), col)
    pares = {c: c for c in otra.columns if c in principal.columns}
    for col in otra.columns:
        destino = libres.get(_nombre_simple(col))
        if col not in pares and destino is not None and destino not in pares.values():
            pares[col] = destino
    return pares


def _numero(n) -> str:
    return f"{n:,}".replace(",", ".")


def _cuantas(n: int, singular: str, plural: str) -> str:
    return f"{_numero(n)} {singular if n == 1 else plural}"


def _sin_usar(nombre: str, ocupados) -> str:
    base, n = nombre, 2
    while nombre in ocupados:
        nombre, n = f"{base} {n}", n + 1
    return nombre


# ---------------------------------------------------------------- Apilar
def _familia(serie: pd.Series) -> str:
    if pd.api.types.is_datetime64_any_dtype(serie):
        return "fechas"
    if pd.api.types.is_numeric_dtype(serie) and not pd.api.types.is_bool_dtype(serie):
        return "numericas"
    return "texto"


def _igualar_tipo(arriba: pd.Series, abajo: pd.Series) -> tuple[pd.Series, pd.Series, bool]:
    """Deja las dos series con el mismo tipo. El último valor dice si hubo que pasarlas a texto."""
    tipo = _familia(arriba)
    if arriba.isna().all() or abajo.isna().all() or tipo == _familia(abajo):
        return arriba, abajo, False
    if tipo != "texto":
        try:
            convertida = convertir(abajo, tipo)
            if convertida.notna().sum() >= MIN_COMPATIBLES * abajo.notna().sum():
                return arriba, convertida, False
        except ErrorDePaso:
            pass
    return (como_texto(arriba).where(arriba.notna(), np.nan), como_texto(abajo).where(abajo.notna(), np.nan),
            tipo != "texto")


def apilar(principal: pd.DataFrame, union: Union) -> tuple[pd.DataFrame, str, str | None]:
    pares = _equivalencias(principal, union.df)
    if not pares:
        raise ErrorDeUnion("No tiene ninguna columna en común con tu tabla, así que no se puede poner abajo.")
    if len(principal) + len(union.df) > MAX_FILAS:
        raise ErrorDeUnion(f"Juntas pasan las {_numero(MAX_FILAS)} filas: es demasiado para esta app.")
    otra = union.df.rename(columns=pares)
    arriba, a_texto = principal.copy(), []
    for col in pares.values():
        arriba[col], otra[col], cambio = _igualar_tipo(arriba[col], otra[col])
        if cambio:
            a_texto.append(col)
    # Una columna sin ningún dato no aporta tipo: si se incluye, Pandas arruina el de la otra tabla.
    partes = [parte.dropna(axis=1, how="all") for parte in (arriba, otra)]
    orden = [*arriba.columns, *(c for c in otra.columns if c not in arriba.columns)]
    junta = pd.concat(partes, ignore_index=True).reindex(columns=orden)
    avisos = []
    nuevas = [c for c in otra.columns if c not in principal.columns]
    faltan = [c for c in principal.columns if c not in otra.columns]
    if faltan:
        avisos.append(f"No trae {_lista(faltan)}: en esas filas queda vacío.")
    if nuevas:
        avisos.append(f"Agrega {_lista(nuevas)}, que tu tabla no tenía.")
    if a_texto:
        avisos.append(f"{_lista(a_texto)} pasó a texto: no era del mismo tipo en las dos tablas.")
    return junta, "+" + _cuantas(len(otra), "fila", "filas"), " ".join(avisos) or None


def _lista(columnas: list[str], maximo: int = 4) -> str:
    texto = ", ".join(f"«{c}»" for c in columnas[:maximo])
    return texto + (f" y {len(columnas) - maximo} más" if len(columnas) > maximo else "")


# ---------------------------------------------------------------- Cruzar
def _clave(serie: pd.Series) -> pd.Series:
    """La clave como texto comparable: 'ANA ' = 'ana', y el 10 de un archivo = el 10,0 del otro."""
    texto = como_texto(serie).astype(str).map(normalizar)
    return texto.where(serie.notna() & texto.ne(""))


def coincidencia(principal: pd.Series, otra: pd.Series) -> float:
    """Qué parte de las filas de la principal encuentra su valor en la otra tabla (0 a 1)."""
    claves = _clave(principal)
    return float(claves.isin(set(_clave(otra).dropna())).sum() / len(claves)) if len(claves) else 0.0


def sugerir_claves(principal: pd.DataFrame, otra: pd.DataFrame) -> tuple[str, str]:
    """El par de columnas que mejor une las dos tablas.

    Una buena clave encuentra pareja en casi todas las filas y no se repite en la otra tabla. A igualdad,
    gana la que se llama igual.
    """
    muestra = principal.sample(min(len(principal), 500), random_state=0)
    izquierdas = {c: _clave(muestra[c]) for c in principal.columns if _familia(principal[c]) != "fechas"}
    pares = _equivalencias(principal, otra)
    mejor, puntaje_mejor = None, -1.0
    for col_otra in otra.columns:
        claves = _clave(otra[col_otra]).dropna()
        if claves.empty:
            continue
        conocidas, unicidad = set(claves), claves.nunique() / len(claves)
        for col, izquierda in izquierdas.items():
            encontradas = izquierda.isin(conocidas).mean()
            # Dos columnas de números chicos (cantidad y puntaje) coinciden de casualidad: por eso pesa el nombre.
            puntaje = encontradas * unicidad * (1.5 if pares.get(col_otra) == col else 1.0)
            if _familia(principal[col]) == "numericas" and pares.get(col_otra) != col:
                puntaje *= 0.5
            if puntaje > puntaje_mejor:
                mejor, puntaje_mejor = (col, col_otra), puntaje
    return mejor or (principal.columns[0], otra.columns[0])


def cruzar(principal: pd.DataFrame, union: Union) -> tuple[pd.DataFrame, str, str | None]:
    for col, tabla, cual in ((union.clave, principal, "Tu tabla"), (union.clave_otra, union.df, "La otra tabla")):
        if col not in tabla.columns:
            raise ErrorDeUnion(f"{cual} no tiene la columna «{col}».")
    traer = [c for c in union.columnas if c in union.df.columns]
    if not traer:
        raise ErrorDeUnion("Elegí al menos una columna para traer.")
    claves_otra = _clave(union.df[union.clave_otra])
    con_clave = union.df[claves_otra.notna()].assign(_clave=claves_otra.dropna())
    repetidas = int(con_clave["_clave"].duplicated().sum())
    referencia = con_clave.drop_duplicates("_clave").set_index("_clave")[traer]
    claves = _clave(principal[union.clave])
    encontradas = int(claves.isin(referencia.index).sum())
    if not encontradas:
        raise ErrorDeUnion(f"Ningún valor de «{union.clave}» aparece en «{union.clave_otra}» de la otra tabla.")
    junta = principal.copy()
    for col in traer:
        junta[_sin_usar(col, junta.columns)] = claves.map(referencia[col])
    avisos = []
    if encontradas < len(principal):
        avisos.append(_cuantas(len(principal) - encontradas, "fila no encontró pareja y quedó vacía",
                               "filas no encontraron pareja y quedaron vacías") + " en lo nuevo.")
    if repetidas:
        avisos.append("En la otra tabla hay " + _cuantas(repetidas, "fila con la clave repetida", "filas con la clave repetida")
                      + ": se usó la primera de cada una.")
    detalle = f"{_lista(traer)} según «{union.clave}» · {_numero(encontradas)} de {_numero(len(principal))} filas encontraron pareja"
    return junta, detalle, " ".join(avisos) or None


# ---------------------------------------------------------------- Todas juntas
def sugerir_modo(principal: pd.DataFrame, otra: pd.DataFrame) -> str:
    """Si comparten casi todas las columnas son la misma planilla de otro mes; si no, es una tabla de referencia."""
    return "apilar" if len(_equivalencias(principal, otra)) >= 0.7 * min(principal.shape[1], otra.shape[1]) \
        and otra.shape[1] >= 0.5 * principal.shape[1] else "cruzar"


def aplicar(df: pd.DataFrame, uniones: list[Union], nombre: str) -> Combinado:
    """Aplica las uniones en orden. Si una falla, se saltea y se informa. `nombre` es el del archivo principal."""
    detalles, avisos, errores, promedios, col_origen = [], [], {}, [], None
    marcar_origen = any(u.con_origen for u in uniones)
    for i, union in enumerate(uniones):
        filas, columnas = len(df), set(df.columns)
        try:
            df, detalle, aviso = (cruzar if union.modo == "cruzar" else apilar)(df, union)
        except ErrorDeUnion as error:  # por ejemplo, la clave venía de otra tabla que se quitó
            errores[i] = str(error)
            detalle, aviso = "", None
        else:
            if union.modo == "cruzar":
                promedios += [c for c in df.columns if c not in columnas and _familia(df[c]) == "numericas"]
            elif marcar_origen:
                if col_origen is None:
                    col_origen = _sin_usar("archivo", df.columns)
                    df[col_origen] = nombre
                df[col_origen] = df[col_origen].where(df.index < filas, union.nombre).astype(object)
        detalles.append(detalle)
        avisos.append(aviso)
    return Combinado(df, detalles, avisos, errores, promedios)


def firma(uniones: list[Union]) -> str:
    """Un texto corto que cambia si cambia cualquier unión (para la caché y para reiniciar los filtros)."""
    if not uniones:
        return ""
    partes = [f"{u.huella}|{u.nombre}|{u.modo}|{u.clave}|{u.clave_otra}|{u.columnas}|{u.con_origen}" for u in uniones]
    return hashlib.md5("\n".join(partes).encode()).hexdigest()[:8]


# ---------------------------------------------------------------- Pantalla
APILAR, CRUZAR = "Poner las filas abajo", "Traer columnas"


@dataclass
class Origen:
    """El archivo principal y cómo leer otros. Las funciones de lectura vienen con caché desde app.py."""
    contenido: bytes
    nombre: str
    hoja: str | None
    hojas: Callable[[bytes, str], tuple[list[str], int]]
    leer: Callable[[bytes, str, str | None], pd.DataFrame]
    ejemplo: Path | None = None      # tabla de muestra, solo con los datos de ejemplo


def _huella(contenido: bytes, hoja: str | None) -> str:
    return hashlib.md5(contenido + f"|{hoja}".encode()).hexdigest()


def _sumar(clave: str, zona: str, nuevas: list[Union], actual: pd.DataFrame, nombre: str):
    uniones = st.session_state[clave]
    if len(uniones) + len(nuevas) > MAX_UNIONES:
        st.session_state[f"{zona}error"] = f"Podés sumar hasta {MAX_UNIONES} tablas."
        return
    resultado = aplicar(actual, nuevas, nombre)  # se prueba antes: una tabla que no sirve no entra en la lista
    if resultado.errores:
        i, motivo = next(iter(resultado.errores.items()))
        st.session_state[f"{zona}error"] = f"{nuevas[i].nombre}: {motivo}"
        return
    st.session_state[clave] = [*uniones, *nuevas]
    st.session_state[f"{zona}vuelta"] = st.session_state.get(f"{zona}vuelta", 0) + 1  # vacía el selector de archivos
    st.toast("Listo: ya podés usar los datos nuevos en todo el tablero.", icon=":material/check_circle:")


def _quitar(clave: str, i: int):
    st.session_state[clave] = [u for j, u in enumerate(st.session_state[clave]) if j != i]


def _elegir_tablas(origen: Origen, zona: str) -> list[tuple[str, pd.DataFrame, str]]:
    """Las tablas elegidas para sumar: (nombre, tabla, huella)."""
    hermanas = [h for h in origen.hojas(origen.contenido, origen.nombre)[0] if h != origen.hoja] if origen.hoja else []
    fuentes = ["Otro archivo"] + (["Otra hoja de este Excel"] if hermanas else []) + (["Tabla de ejemplo"] if origen.ejemplo else [])
    fuente = fuentes[0]
    if len(fuentes) > 1:
        fuente = st.segmented_control("De dónde", fuentes, default=fuentes[0], required=True, key=f"{zona}fuente")
    vuelta = st.session_state.get(f"{zona}vuelta", 0)
    if fuente == "Tabla de ejemplo":
        elegidos = [(origen.ejemplo.read_bytes(), origen.ejemplo.name, None)]
    elif fuente == "Otra hoja de este Excel":
        hojas = st.multiselect("Hojas", hermanas, key=f"{zona}hermanas_{vuelta}", placeholder="Elegí una o varias")
        elegidos = [(origen.contenido, origen.nombre, h) for h in hojas]
    else:
        archivos = st.file_uploader("Archivos para sumar", type=EXTENSIONES, accept_multiple_files=True, key=f"{zona}archivos_{vuelta}",
                                    help="Podés elegir varios de una vez si tienen las mismas columnas, por ejemplo uno por mes.")
        elegidos = []
        for archivo in archivos:
            contenido = archivo.getvalue()
            hojas, sugerida = origen.hojas(contenido, archivo.name)
            if len(archivos) == 1 and len(hojas) > 1:
                marcadas = st.multiselect("Hojas", hojas, default=[hojas[sugerida]], key=f"{zona}hojas_{archivo.file_id}")
                elegidos += [(contenido, archivo.name, h) for h in marcadas]
            else:
                elegidos.append((contenido, archivo.name, hojas[sugerida] if hojas else None))
    tablas = []
    for contenido, nombre, hoja in elegidos:
        varias = hoja and len(origen.hojas(contenido, nombre)[0]) > 1
        tablas.append((f"{nombre} · {hoja}" if varias else nombre, origen.leer(contenido, nombre, hoja), _huella(contenido, hoja)))
    return tablas


def panel(actual: pd.DataFrame, combinado: Combinado, origen: Origen, clave: str, zona: str):
    """La tarjeta "Sumar otra tabla". `actual` es la tabla con lo ya sumado; `clave`, dónde se guardan las uniones."""
    uniones = st.session_state[clave]
    st.markdown("##### :material/join_left: Sumar otra tabla")
    st.caption("Juntá varios meses en uno, o traé datos de una lista de productos, clientes o vendedores. "
               "Son *Anexar* y *Combinar consultas* de Power Query.")
    error = st.session_state.pop(f"{zona}error", None)
    if error:
        st.error(md(error), icon=":material/error:")
    for i, union in enumerate(uniones):
        texto, boton = st.columns([12, 1], vertical_alignment="center")
        icono = ":material/table_rows:" if union.modo == "apilar" else ":material/join_left:"
        linea = f"{i + 1}. {icono} **{md(union.nombre)}**"
        if i in combinado.errores:
            linea += f"  \n:red[:material/error: No se aplicó: {md(combinado.errores[i])}]"
        else:
            linea += f": {md(combinado.detalles[i])}"
            if combinado.avisos[i]:
                linea += f"  \n:orange[:material/warning: {md(combinado.avisos[i])}]"
        texto.markdown(linea)
        boton.button("", icon=":material/delete:", key=f"{zona}quitar_{i}", type="tertiary", help="Quitar esta tabla",
                     on_click=_quitar, args=(clave, i))

    try:
        tablas = _elegir_tablas(origen, zona)
    except ErrorDeCarga as problema:
        st.error(md(problema), icon=":material/error:")
        return
    if not tablas:
        return
    usadas = {_huella(origen.contenido, origen.hoja), *(u.huella for u in uniones)}
    repetidas = [nombre for nombre, _, huella in tablas if huella in usadas]
    if repetidas:  # sumar dos veces el mismo archivo duplicaría los totales
        st.info(f"{_lista(repetidas)} ya está en el tablero. Para sumarla de otra forma, primero quitala de la lista.",
                icon=":material/check_circle:")
    tablas = [t for t in tablas if t[2] not in usadas]
    if not tablas:
        return

    nombre, otra, huella = tablas[0]
    marca = f"{zona}{huella[:8]}_"
    if len(tablas) == 1:
        sugerido = APILAR if sugerir_modo(actual, otra) == "apilar" else CRUZAR
        modo = st.segmented_control("Qué hacer", [APILAR, CRUZAR], default=sugerido, required=True, key=f"{marca}modo",
                                    help="Abajo: la misma planilla de otro mes. Traer columnas: una lista con más datos de "
                                         "cada producto, cliente, etc. (como BUSCARV).")
    else:
        modo = APILAR

    if modo == APILAR:
        filas = sum(len(t) for _, t, _ in tablas)
        st.caption(f"Se agregan {_cuantas(filas, 'fila', 'filas')} a las {_numero(len(actual))} que ya tenés.")
        con_origen = st.checkbox("Agregar una columna que diga de qué archivo viene cada fila", value=True, key=f"{marca}origen")
        nuevas = [Union(n, t, h, "apilar", con_origen=con_origen) for n, t, h in tablas]
    else:
        clave_sugerida, otra_sugerida = sugerir_claves(actual, otra)
        c1, c2, c3 = st.columns([2, 2, 3])
        propia = c1.selectbox("Columna de tu tabla", list(actual.columns), index=list(actual.columns).index(clave_sugerida),
                              key=f"{marca}clave")
        ajena = c2.selectbox(f"Es igual a (en {nombre})", list(otra.columns), index=list(otra.columns).index(otra_sugerida),
                             key=f"{marca}clave_otra")
        candidatas = [c for c in otra.columns if c != ajena]
        repetidas_nombre = _equivalencias(actual, otra)
        traer = c3.multiselect("Columnas para traer", candidatas, key=f"{marca}traer_{ajena}", placeholder="Elegí columnas",
                               default=[c for c in candidatas if c not in repetidas_nombre][:20])
        parte = coincidencia(actual[propia], otra[ajena])
        color, icono = ("green", "check_circle") if parte >= 0.9 else ("orange", "warning") if parte > 0 else ("red", "error")
        st.markdown(f":{color}[:material/{icono}: {formato_pct(parte)} de tus filas encuentra su pareja.]")
        nuevas = [Union(nombre, otra, huella, "cruzar", propia, ajena, traer)]
    with st.expander(f"Ver las primeras filas de {md(nombre)}", icon=":material/table_view:"):
        st.dataframe(otra.head(5), width="stretch", hide_index=True)
    st.button("Sumar al tablero", icon=":material/add:", type="primary", key=f"{zona}sumar", on_click=_sumar,
              args=(clave, zona, nuevas, actual, origen.nombre))
