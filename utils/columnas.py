"""Detección automática del tipo de cada columna.

Es lo que en Power Query hace el paso "Tipo cambiado" (Changed Type),
pero con reglas que escribimos nosotros y podemos ajustar.
"""
import warnings

import pandas as pd

# Si una columna de texto tiene más valores distintos que esto, no la tratamos
# como categoría (seguramente es un ID, un nombre o texto libre).
MAX_CATEGORIAS = 50
# Porcentaje mínimo de valores que tienen que parecer fechas para convertir la columna.
MIN_PROPORCION_FECHAS = 0.9


def _es_texto(serie: pd.Series) -> bool:
    return pd.api.types.is_object_dtype(serie) or pd.api.types.is_string_dtype(serie)


def _intentar_fecha(serie: pd.Series) -> pd.Series | None:
    """Devuelve la serie convertida a fecha, o None si no parece una fecha."""
    valores = serie.dropna()
    if valores.empty:
        return None
    # 1º formato ISO (2025-06-15), 2º formato argentino con el día primero (15/06/2025)
    for opciones in ({"format": "ISO8601"}, {"format": "mixed", "dayfirst": True}):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            convertida = pd.to_datetime(serie, errors="coerce", **opciones)
        if convertida.notna().sum() / len(valores) >= MIN_PROPORCION_FECHAS:
            return convertida
    return None


def convertir_fechas(df: pd.DataFrame) -> pd.DataFrame:
    """Convierte a datetime las columnas de texto que en realidad son fechas."""
    df = df.copy()
    for col in df.columns:
        if _es_texto(df[col]):
            convertida = _intentar_fecha(df[col])
            if convertida is not None:
                df[col] = convertida
    return df


def clasificar_columnas(df: pd.DataFrame) -> dict[str, list[str]]:
    """Clasifica las columnas en numéricas, categóricas, fechas y otras."""
    tipos = {"numericas": [], "categoricas": [], "fechas": [], "otras": []}
    for col in df.columns:
        serie = df[col]
        if pd.api.types.is_bool_dtype(serie):
            tipos["categoricas"].append(col)
        elif pd.api.types.is_datetime64_any_dtype(serie):
            tipos["fechas"].append(col)
        elif pd.api.types.is_numeric_dtype(serie):
            tipos["numericas"].append(col)
        elif serie.nunique() <= MAX_CATEGORIAS:
            tipos["categoricas"].append(col)
        else:
            tipos["otras"].append(col)  # IDs, nombres, texto libre: no se filtran
    return tipos
