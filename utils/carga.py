"""Lectura robusta de archivos: el paso "Origen" de Power Query.

Acepta CSV (con cualquier separador y encoding común), Excel y Parquet, y deja
la tabla lista para analizar: nombres de columna limpios, números con coma
decimal convertidos, fechas detectadas e infinitos tratados como nulos.
"""
import csv
import io
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from utils.columnas import convertir_fechas, convertir_numeros

EXTENSIONES = ["csv", "txt", "tsv", "xlsx", "xls", "parquet"]
SEPARADORES = [",", ";", "\t", "|"]


class ErrorDeCarga(ValueError):
    """Error con un mensaje pensado para mostrarle al usuario."""


@dataclass
class Resultado:
    df: pd.DataFrame
    avisos: list[str] = field(default_factory=list)


def _decodificar(contenido: bytes) -> str:
    """Pasa los bytes a texto detectando el encoding (UTF-8, UTF-16 o Windows/Latin-1)."""
    if contenido.startswith((b"\xff\xfe", b"\xfe\xff")):
        return contenido.decode("utf-16")
    if b"\x00" in contenido[:4096]:
        raise ErrorDeCarga("El archivo parece binario, no un CSV de texto. ¿Es una planilla de Excel? "
                           "Probá guardarla como .xlsx o como CSV.")
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return contenido.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ErrorDeCarga("No se pudo reconocer el encoding del archivo.")


def _detectar_separador(texto: str) -> str:
    muestra = texto[:65536]
    try:
        return csv.Sniffer().sniff(muestra, delimiters="".join(SEPARADORES)).delimiter
    except csv.Error:
        # El Sniffer falla con archivos de una sola columna: elegimos el más frecuente en la 1ª línea.
        primera = muestra.splitlines()[0] if muestra.strip() else ""
        return max(SEPARADORES, key=primera.count) if any(s in primera for s in SEPARADORES) else ","


def _leer_texto(contenido: bytes) -> Resultado:
    texto = _decodificar(contenido)
    if not texto.strip():
        raise ErrorDeCarga("El archivo está vacío.")
    sep = _detectar_separador(texto)
    avisos = []
    try:
        df = pd.read_csv(io.StringIO(texto), sep=sep, skipinitialspace=True)
    except pd.errors.ParserError:
        # Filas con más columnas que el encabezado: las salteamos y avisamos.
        df = pd.read_csv(io.StringIO(texto), sep=sep, skipinitialspace=True, on_bad_lines="skip")
        filas_texto = max(len(texto.strip().splitlines()) - 1, 0)
        avisos.append(f"Se omitieron {filas_texto - len(df):,} filas mal formadas "
                      "(con más columnas que el encabezado).".replace(",", "."))
    except pd.errors.EmptyDataError as error:
        raise ErrorDeCarga("El archivo no tiene datos.") from error
    return Resultado(df, avisos)


def _tipos_simples(df: pd.DataFrame) -> pd.DataFrame:
    """Lleva los tipos especiales de Parquet y Excel a los que usa el resto de la app."""
    df = df.copy()
    for col in df.columns:
        serie = df[col]
        if isinstance(serie.dtype, pd.DatetimeTZDtype):  # fechas con zona horaria: queda la hora local
            df[col] = serie.dt.tz_localize(None)
        elif isinstance(serie.dtype, pd.BooleanDtype):
            df[col] = serie.astype(object).where(serie.notna(), np.nan) if serie.isna().any() else serie.astype(bool)
        elif pd.api.types.is_extension_array_dtype(serie.dtype) and pd.api.types.is_numeric_dtype(serie):
            entero = pd.api.types.is_integer_dtype(serie) and not serie.isna().any()
            df[col] = serie.astype(serie.dtype.numpy_dtype if entero else float)
        elif pd.api.types.is_object_dtype(serie) and serie.map(lambda v: isinstance(v, bytes)).any():
            df[col] = serie.map(lambda v: v.decode("utf-8", errors="replace") if isinstance(v, bytes) else v)
    return df


def _limpiar(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    avisos = []
    # Nombres de columna: sin espacios sobrantes, sin vacíos y sin repetidos.
    nombres, vistos = [], set()
    for i, nombre in enumerate(df.columns):
        nombre = str(nombre).strip()
        if not nombre or nombre.startswith("Unnamed:"):
            nombre = f"columna_{i + 1}"
        base, n = nombre, 0
        while nombre in vistos:  # "a", "a", "a_1" -> "a", "a_1", "a_1_1": nunca quedan dos iguales
            n += 1
            nombre = f"{base}_{n}"
        vistos.add(nombre)
        nombres.append(nombre)
    df.columns = nombres

    # Filas y columnas totalmente vacías (típico de un Excel exportado con celdas de más).
    antes = df.shape
    df = df.dropna(how="all").dropna(axis=1, how="all")
    if df.shape[1] < antes[1]:
        avisos.append(f"Se quitaron {antes[1] - df.shape[1]} columnas completamente vacías.")

    df = _tipos_simples(df)

    # Texto: sin espacios al principio y al final; "" pasa a ser nulo.
    for col in df.columns:
        if pd.api.types.is_object_dtype(df[col]) or pd.api.types.is_string_dtype(df[col]):
            df[col] = df[col].astype("string").str.strip().replace("", pd.NA).astype(object)
            df[col] = df[col].where(df[col].notna(), np.nan)

    df = convertir_numeros(df)   # "1.234,50" -> 1234.5
    df = convertir_fechas(df)    # "15/06/2025" -> fecha

    # Infinitos (inf, -inf) rompen sliders y promedios: los tratamos como nulos.
    numericas = df.select_dtypes("number").columns
    if len(numericas):
        infinitos = int(np.isinf(df[numericas].to_numpy(dtype=float, na_value=np.nan)).sum())
        if infinitos:
            df[numericas] = df[numericas].replace([np.inf, -np.inf], np.nan)
            avisos.append(f"Se encontraron {infinitos} valores infinitos y se tomaron como vacíos.")
    return df.reset_index(drop=True), avisos


def leer_archivo(contenido: bytes, nombre: str) -> Resultado:
    """Lee el archivo según su extensión y devuelve la tabla limpia más los avisos."""
    extension = Path(nombre).suffix.lower().lstrip(".")
    try:
        if extension in ("xlsx", "xls"):
            resultado = Resultado(pd.read_excel(io.BytesIO(contenido)))
        elif extension == "parquet":
            resultado = Resultado(pd.read_parquet(io.BytesIO(contenido)))
        else:
            resultado = _leer_texto(contenido)
    except ErrorDeCarga:
        raise
    except Exception as error:  # cualquier otro problema de formato
        raise ErrorDeCarga(f"No se pudo leer el archivo ({type(error).__name__}). ¿Tiene el formato correcto?") from error

    df, avisos = _limpiar(resultado.df)
    if df.empty or df.shape[1] == 0:
        raise ErrorDeCarga("El archivo tiene encabezado pero ninguna fila con datos.")
    return Resultado(df, resultado.avisos + avisos)
