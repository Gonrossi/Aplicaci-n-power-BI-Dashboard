"""Preparar los datos: cambiar el tipo de una columna y agregar columnas calculadas.

Cada cambio es un "paso", como en el panel "Pasos aplicados" de Power Query: el archivo original no se
toca y los pasos se vuelven a aplicar en orden. Por eso se pueden sacar, o guardar en un archivo y usar
con los datos del mes que viene.
"""
import json
from dataclasses import dataclass

import numpy as np
import pandas as pd
import streamlit as st

from utils.columnas import ICONO_TIPO, NOMBRE_TIPO, SIMBOLOS, clasificar_columnas, tipo_de
from utils.formulas import AYUDA_FUNCIONES, ErrorDeFormula, calcular, como_texto
from utils.hallazgos import md

MAX_PASOS = 50
MAX_VALORES = 2000  # una categoría con más valores que esto haría lentísimo el filtro


class ErrorDePaso(ValueError):
    """Error con un mensaje pensado para mostrarle al usuario."""


@dataclass
class Preparado:
    df: pd.DataFrame
    tipos: dict[str, list[str]]
    promedios: list[str]             # calculadas que se promedian en vez de sumarse
    avisos: dict[int, str]           # nº de paso -> algo para tener en cuenta
    errores: dict[int, str]          # nº de paso -> por qué no se pudo aplicar
    originales: dict[str, list[str]]  # tipos detectados en el archivo, antes de los pasos


# ---------------------------------------------------------------- Cambio de tipo
def _a_numero(serie: pd.Series) -> pd.Series:
    if pd.api.types.is_bool_dtype(serie):
        return serie.astype(int)
    if pd.api.types.is_numeric_dtype(serie):
        return serie
    if pd.api.types.is_datetime64_any_dtype(serie):
        raise ErrorDePaso("Una fecha no se puede pasar a número. Probá con una columna calculada: AÑO([fecha]).")
    texto = serie.astype("string").str.replace(SIMBOLOS, "", regex=True)
    if texto.str.contains(",", regex=False).any():  # 1.234,50 -> 1234.50
        texto = texto.str.replace(".", "", regex=False).str.replace(",", ".", regex=False)
    return pd.to_numeric(texto, errors="coerce").astype(float).replace([np.inf, -np.inf], np.nan)


def _a_fecha(serie: pd.Series) -> pd.Series:
    if pd.api.types.is_datetime64_any_dtype(serie):
        return serie
    if pd.api.types.is_bool_dtype(serie):
        raise ErrorDePaso("Una columna de verdadero o falso no se puede pasar a fecha.")
    if pd.api.types.is_numeric_dtype(serie):
        # Los tres números que suelen ser fechas: 20250615, 2025 (año) y 45823 (como las guarda Excel).
        enteros = serie.where(serie % 1 == 0)

        def leer(desde: int, hasta: int, formato: str) -> pd.Series:
            texto = enteros.where(enteros.between(desde, hasta)).astype("Int64").astype("string")
            return pd.to_datetime(texto, format=formato, errors="coerce")
        resultado, anios = leer(19000101, 21001231, "%Y%m%d"), leer(1900, 2100, "%Y")
        excel = pd.to_datetime(serie.where(serie.between(10000, 80000)), unit="D", origin="1899-12-30", errors="coerce")
        return resultado.fillna(anios).fillna(excel)
    iso = pd.to_datetime(serie, format="ISO8601", errors="coerce", utc=True).dt.tz_localize(None)
    return iso.fillna(pd.to_datetime(serie, format="mixed", dayfirst=True, errors="coerce", utc=True).dt.tz_localize(None))


def convertir(serie: pd.Series, tipo: str) -> pd.Series:
    """Convierte la columna al tipo pedido. Lo que no se puede convertir queda vacío."""
    if tipo == "numericas":
        return _a_numero(serie)
    if tipo == "fechas":
        return _a_fecha(serie)
    if tipo == "categoricas":
        distintos = serie.nunique()
        if distintos > MAX_VALORES:
            raise ErrorDePaso(f"Tiene {distintos:,} valores distintos: son demasiados para una categoría.".replace(",", "."))
        return como_texto(serie).where(serie.notna(), np.nan)
    return serie  # texto / ID: queda igual, solo deja de sumarse y de filtrarse


# ---------------------------------------------------------------- Pasos
def paso_tipo(columna: str, tipo: str) -> dict:
    return {"accion": "tipo", "columna": columna, "tipo": tipo}


def paso_calculada(nombre: str, formula: str, promedio: bool = False) -> dict:
    return {"accion": "calculada", "columna": nombre, "formula": formula, "promedio": promedio}


def describir(paso: dict) -> str:
    if paso["accion"] == "tipo":
        return f"{paso['columna']} → {NOMBRE_TIPO[paso['tipo']]}"
    return f"{paso['columna']} = {paso['formula']}"


def _aplicar_uno(df: pd.DataFrame, paso: dict) -> tuple[pd.Series, str | None]:
    col = paso["columna"]
    if paso["accion"] == "calculada":
        if col in df.columns:
            raise ErrorDePaso(f"Ya hay una columna que se llama «{col}».")
        return calcular(df, paso["formula"]), None
    if col not in df.columns:
        raise ErrorDePaso(f"Este archivo no tiene la columna «{col}».")
    antes = int(df[col].notna().sum())
    nueva = convertir(df[col], paso["tipo"])
    perdidos = antes - int(nueva.notna().sum())
    if antes and perdidos == antes:
        raise ErrorDePaso(f"Ningún valor de «{col}» se puede leer como {NOMBRE_TIPO[paso['tipo']].lower()}.")
    aviso = f"{perdidos:,} de {antes:,} valores no se pudieron convertir y quedaron vacíos.".replace(",", ".")
    return nueva, aviso if perdidos else None


def aplicar(df: pd.DataFrame, pasos: list[dict]) -> Preparado:
    """Aplica los pasos en orden. Si uno falla, se saltea y se informa: el tablero sigue andando."""
    originales = clasificar_columnas(df)
    df = df.copy()
    elegidos: dict[str, str] = {}  # tipos que mandan sobre la detección automática
    promedios, avisos, errores = [], {}, {}
    for i, paso in enumerate(pasos):
        try:
            nueva, aviso = _aplicar_uno(df, paso)
        except (ErrorDePaso, ErrorDeFormula) as error:
            errores[i] = str(error)
            continue
        col = paso["columna"]
        df[col] = nueva
        if aviso:
            avisos[i] = aviso
        if paso["accion"] == "tipo":
            elegidos[col] = paso["tipo"]
        elif pd.api.types.is_numeric_dtype(nueva):
            elegidos[col] = "numericas"  # el resultado de una cuenta nunca es un ID
            if paso.get("promedio"):
                promedios.append(col)
    tipos = clasificar_columnas(df)
    for col, tipo in elegidos.items():
        for columnas in tipos.values():
            if col in columnas:
                columnas.remove(col)
        tipos[tipo].append(col)
    orden = {c: i for i, c in enumerate(df.columns)}
    return Preparado(df, {t: sorted(cs, key=orden.get) for t, cs in tipos.items()}, promedios, avisos,
                     errores, originales)


# ---------------------------------------------------------------- Guardar y volver a usar
def a_json(pasos: list[dict]) -> str:
    return json.dumps({"app": "csv-dashboard", "version": 1, "pasos": pasos}, ensure_ascii=False, indent=2)


def desde_json(contenido: bytes) -> list[dict]:
    """Lee un archivo de pasos. Se revisa campo por campo: puede venir de cualquier lado."""
    invalido = ErrorDePaso("Ese archivo no es de pasos guardados con esta app.")
    try:
        pasos = json.loads(contenido.decode("utf-8-sig"))["pasos"]
    except (ValueError, KeyError, TypeError, RecursionError) as error:
        raise invalido from error
    if not isinstance(pasos, list) or len(pasos) > MAX_PASOS:
        raise invalido
    limpios = []
    for paso in pasos:
        if not isinstance(paso, dict) or not isinstance(paso.get("columna"), str) or not paso["columna"].strip():
            raise invalido
        if paso.get("accion") == "tipo" and paso.get("tipo") in NOMBRE_TIPO:
            limpios.append(paso_tipo(paso["columna"], paso["tipo"]))
        elif paso.get("accion") == "calculada" and isinstance(paso.get("formula"), str):
            limpios.append(paso_calculada(paso["columna"], paso["formula"], paso.get("promedio") is True))
        else:
            raise invalido
    return limpios


# ---------------------------------------------------------------- Pantalla
AUTOMATICO = "Automático"


def _sincronizar(prefijo: str, col: str, tipo: str | None, promedio: bool = False):
    """Acomoda los controles que ya estaban en pantalla cuando una columna cambia de tipo, aparece o se va.

    Se escribe el valor nuevo en vez de borrar la clave: si se borra, el navegador vuelve a mandar el viejo.
    """
    for p in ("cat_", "num_", "fecha_"):
        st.session_state.pop(f"{prefijo}{p}{col}", None)  # un filtro viejo no sirve para el tipo nuevo
    for clave, va in ((f"{prefijo}kpis", tipo == "numericas"), (f"{prefijo}columnas_filtro", tipo not in (None, "otras"))):
        actuales = st.session_state.get(clave)
        if actuales is None:
            continue
        if not va:
            st.session_state[clave] = [c for c in actuales if c != col]
        elif col not in actuales and clave.endswith("kpis"):
            st.session_state[clave] = [*actuales, col]
    clave = f"{prefijo}kpis_promedio"
    if clave in st.session_state and (promedio or tipo != "numericas"):
        otras = [c for c in st.session_state[clave] if c != col]
        st.session_state[clave] = [*otras, col] if promedio and tipo == "numericas" else otras


def _guardar_pasos(clave: str, pasos: list[dict]) -> bool:
    if len(pasos) > MAX_PASOS:
        st.toast(f"Llegaste al máximo de {MAX_PASOS} pasos.", icon=":material/error:")
        return False
    st.session_state[clave] = pasos
    return True


def _tipo_original(listo: Preparado, col: str) -> str | None:
    return next((t for t, columnas in listo.originales.items() if col in columnas), None)


def _cambiar_tipo(clave: str, prefijo: str, listo: Preparado, col: str):
    df = listo.df
    tipo = st.session_state[f"{prefijo}prep_tipo_{col}"]
    pasos = st.session_state[clave]
    posicion = next((i for i, p in enumerate(pasos) if p["accion"] == "tipo" and p["columna"] == col), None)
    if tipo == AUTOMATICO:
        nuevos = [p for i, p in enumerate(pasos) if i != posicion]
    else:
        try:  # se prueba antes de agregarlo, así un cambio imposible no ensucia la lista
            if col in df.columns and convertir(df[col], tipo).notna().sum() == 0 < df[col].notna().sum():
                raise ErrorDePaso(f"Ningún valor de «{col}» se puede leer como {NOMBRE_TIPO[tipo].lower()}.")
        except ErrorDePaso as error:
            st.session_state[f"{prefijo}prep_error"] = str(error)
            return
        # Un solo tipo por columna: si ya había uno, se reemplaza en el mismo lugar.
        nuevos = [paso_tipo(col, tipo) if i == posicion else p for i, p in enumerate(pasos)]
        if posicion is None:
            nuevos.append(paso_tipo(col, tipo))
    if _guardar_pasos(clave, nuevos):
        _sincronizar(prefijo, col, _tipo_original(listo, col) if tipo == AUTOMATICO else tipo)


def _agregar_calculada(clave: str, prefijo: str, df: pd.DataFrame):
    nombre = st.session_state[f"{prefijo}prep_nombre"].strip()
    formula = st.session_state[f"{prefijo}prep_formula"].strip()
    try:
        if not nombre:
            raise ErrorDePaso("Ponele un nombre a la columna nueva.")
        if any(c in nombre for c in "[]"):
            raise ErrorDePaso("El nombre no puede llevar corchetes.")
        if nombre.casefold() in {c.casefold() for c in df.columns}:
            raise ErrorDePaso(f"Ya hay una columna que se llama «{nombre}».")
        resultado = calcular(df, formula)
    except (ErrorDePaso, ErrorDeFormula) as error:
        st.session_state[f"{prefijo}prep_error"] = str(error)
        return
    promedio = st.session_state[f"{prefijo}prep_promedio"]
    if _guardar_pasos(clave, [*st.session_state[clave], paso_calculada(nombre, formula, promedio)]):
        _sincronizar(prefijo, nombre, "numericas" if pd.api.types.is_numeric_dtype(resultado) else "categoricas", promedio)
        st.session_state[f"{prefijo}prep_nombre"] = st.session_state[f"{prefijo}prep_formula"] = ""
        st.session_state[f"{prefijo}prep_promedio"] = False
        st.toast(f"Agregamos la columna {nombre}. Ya la podés usar en todo el tablero.", icon=":material/check_circle:")


def _quitar(clave: str, prefijo: str, listo: Preparado, i: int):
    pasos = list(st.session_state[clave])
    quitado = pasos.pop(i)
    st.session_state[clave] = pasos
    st.session_state.pop(f"{prefijo}prep_tipo_{quitado['columna']}", None)
    _sincronizar(prefijo, quitado["columna"], _tipo_original(listo, quitado["columna"]))


def _cargar_pasos(clave: str, prefijo: str, original: pd.DataFrame):
    archivo = st.session_state[f"{prefijo}prep_archivo"]
    if archivo is None:
        return
    try:
        pasos = desde_json(archivo.getvalue())
    except ErrorDePaso as error:
        st.session_state[f"{prefijo}prep_error"] = str(error)
        return
    anteriores = st.session_state[clave]
    st.session_state[clave] = pasos
    nuevo = aplicar(original, pasos)
    for col in dict.fromkeys(p["columna"] for p in [*anteriores, *pasos]):
        _sincronizar(prefijo, col, tipo_de(col, nuevo.tipos) if col in nuevo.df.columns else None, col in nuevo.promedios)
    st.toast(f"Cargamos {len(pasos)} pasos.", icon=":material/check_circle:")


def _ejemplo(tipos: dict[str, list[str]]) -> str:
    """Una fórmula de muestra con las columnas de este archivo."""
    if len(tipos["numericas"]) >= 2:
        return f"[{tipos['numericas'][-1]}] / [{tipos['numericas'][0]}]"
    if tipos["numericas"]:
        return f"[{tipos['numericas'][0]}] * 1.21"
    return f"MES([{tipos['fechas'][0]}])" if tipos["fechas"] else '[columna] & " (2025)"'


def panel(original: pd.DataFrame, listo: Preparado, clave: str, prefijo: str, nombre_base: str):
    """La tarjeta "Preparar los datos". `clave` es dónde se guardan los pasos en la sesión."""
    df, tipos, pasos = listo.df, listo.tipos, st.session_state[clave]
    st.markdown("##### :material/tune: Preparar los datos")
    st.caption("Como el editor de Power Query: tu archivo no se modifica, los cambios se aplican encima y los podés sacar.")
    error = st.session_state.pop(f"{prefijo}prep_error", None)
    if error:
        st.error(md(error), icon=":material/error:")

    izquierda, derecha = st.columns([2, 3], gap="large")
    with izquierda:
        st.markdown("**Cambiar el tipo de una columna**")
        # Al cambiar un tipo cambian las opciones de la lista: recordamos cuál estaba elegida.
        if st.session_state.get(f"{prefijo}prep_ultima") in df.columns:
            st.session_state.setdefault(f"{prefijo}prep_col", st.session_state[f"{prefijo}prep_ultima"])
        col = st.selectbox("Columna a cambiar", list(df.columns), key=f"{prefijo}prep_col")
        st.session_state[f"{prefijo}prep_ultima"] = col
        elegido = next((p["tipo"] for p in pasos if p["accion"] == "tipo" and p["columna"] == col), AUTOMATICO)
        clave_tipo = f"{prefijo}prep_tipo_{col}"
        st.session_state[clave_tipo] = elegido  # siempre muestra lo que está aplicado de verdad
        st.selectbox("Tipo", [AUTOMATICO, *NOMBRE_TIPO], key=clave_tipo, on_change=_cambiar_tipo,
                 args=(clave, prefijo, listo, col), format_func=lambda t: NOMBRE_TIPO.get(t, t),
                 help="Un código postal es una categoría aunque sea un número. Un 20250615 puede ser una fecha.")
        muestra = df[col].dropna().head(3)
        st.caption(f"Ahora es {NOMBRE_TIPO[tipo_de(col, tipos)].lower()}. Ejemplos: " + " · ".join(md(como_texto(pd.Series([v])).iloc[0])[:40] for v in muestra))
    with derecha:
        st.markdown("**Agregar una columna calculada**")
        c1, c2 = st.columns([2, 3])
        c1.text_input("Nombre", key=f"{prefijo}prep_nombre", max_chars=60, placeholder="Ej.: margen")
        formula = c2.text_input("Fórmula", key=f"{prefijo}prep_formula", max_chars=500, placeholder=_ejemplo(tipos))
        if formula.strip():
            try:
                previa = calcular(df, formula)
                st.caption("Vista previa: " + " · ".join(md(v) for v in como_texto(previa.head(5)).replace("", "(vacío)")))
            except ErrorDeFormula as problema:
                st.caption(f":red[{md(problema)}]")
        c1, c2 = st.columns([3, 2], vertical_alignment="center")
        c1.checkbox("En las tarjetas, mostrar el promedio", key=f"{prefijo}prep_promedio",
                    help="Marcalo si es un precio, un porcentaje o un ratio: sumarlos no tiene sentido.")
        c2.button("Agregar columna", icon=":material/add:", type="primary", width="stretch", key=f"{prefijo}prep_agregar",
                  on_click=_agregar_calculada, args=(clave, prefijo, df))
        with st.expander("Qué puedo escribir", icon=":material/help:"):
            st.markdown("Las columnas van entre `[corchetes]` y los textos entre `\"comillas\"`.\n\n| | Acá | En DAX |\n|---|---|---|\n"
                        + "\n".join(f"| **{a}** | {b.replace('|', chr(92) + '|')} | {c} |" for a, b, c in AYUDA_FUNCIONES))

    if pasos:
        st.markdown("**Pasos aplicados**")
        for i, paso in enumerate(pasos):
            texto, boton = st.columns([12, 1], vertical_alignment="center")
            icono = ":material/function:" if paso["accion"] == "calculada" else ICONO_TIPO[paso["tipo"]]
            linea = f"{i + 1}. {icono} {md(describir(paso))}"
            if i in listo.errores:
                linea += f"  \n:red[:material/error: No se aplicó: {md(listo.errores[i])}]"
            elif i in listo.avisos:
                linea += f"  \n:orange[:material/warning: {listo.avisos[i]}]"
            texto.markdown(linea)
            boton.button("", icon=":material/delete:", key=f"{prefijo}prep_quitar_{i}", type="tertiary",
                         help="Quitar este paso", on_click=_quitar, args=(clave, prefijo, listo, i))
    with st.expander("Guardar los pasos o usar los de otro archivo", icon=":material/save:"):
        st.caption("Bajalos una vez y cargalos con los datos del mes que viene: los cambios se aplican solos si las columnas "
                   "se llaman igual.")
        c1, c2 = st.columns([1, 2], vertical_alignment="center")
        c1.download_button("Guardar pasos", a_json(pasos), file_name=f"{nombre_base}_pasos.json", mime="application/json",
                           icon=":material/download:", disabled=not pasos, on_click="ignore", width="stretch",
                           key=f"{prefijo}prep_bajar")
        c2.file_uploader("Cargar pasos guardados (reemplazan a los actuales)", type=["json"], key=f"{prefijo}prep_archivo",
                         on_change=_cargar_pasos, args=(clave, prefijo, original))
