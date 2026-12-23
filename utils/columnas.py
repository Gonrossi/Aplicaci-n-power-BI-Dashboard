"""Detección automática del tipo de cada columna.

Es lo que en Power Query hace el paso "Tipo cambiado" (Changed Type),
pero con reglas que escribimos nosotros y podemos ajustar.
"""
import re
import warnings

import pandas as pd

# Si una columna de texto tiene más valores distintos que esto, no la tratamos
# como categoría (seguramente es un ID, un nombre o texto libre).
MAX_CATEGORIAS = 50
# Porcentaje mínimo de valores que tienen que encajar para convertir la columna.
MIN_PROPORCION = 0.9

# Números escritos "a la argentina": 1.234.567,89 o 99,90 (con $ o % opcionales).
_NUMERO_AR = re.compile(r"^[-+]?\d{1,3}(\.\d{3})*(,\d+)?$|^[-+]?\d+(,\d+)?$")
_SIMBOLOS = re.compile(r"[$€%\s]|US\$|ARS")
# Algo que parece fecha: tiene separadores de fecha/hora o nombres de mes.
_PARECE_FECHA = re.compile(r"\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}|\d{1,2}:\d{2}|[A-Za-z]{3,}")
# Nombres típicos de columnas identificadoras.
_NOMBRE_ID = re.compile(r"(^id$|^id[_ ]|[_ ]id$|^cod(igo)?[_ ]|dni|cuit|cuil|uuid|legajo)", re.I)


# Importes y cantidades: aunque no se repita ningún valor, no son un identificador (salvo "nro_venta" y similares).
_NOMBRE_MEDIDA = re.compile(r"total|importe|monto|venta|ingreso|facturac|precio|costo|cantidad|revenue|amount|sales|price|"
                            r"cost|quantity", re.I)
_NOMBRE_NUMERO_DE = re.compile(r"(^|[_ ])(nro|num|numero|número|number|no|orden|order|ticket|factura)([_ ]|$)", re.I)
# Links a fotos: https://.../producto.jpg (con o sin parámetros al final).
_LINK_IMAGEN = re.compile(r"^https?://\S+\.(png|jpe?g|webp|gif)(\?\S*)?$", re.I)


def _es_texto(serie: pd.Series) -> bool:
    return pd.api.types.is_object_dtype(serie) or pd.api.types.is_string_dtype(serie)


def _proporcion(mascara: pd.Series, total: int) -> float:
    return mascara.sum() / total if total else 0.0


# ---------------------------------------------------------------- Números con formato local
def _intentar_numero(serie: pd.Series) -> pd.Series | None:
    """Convierte '1.234,50', '$ 99,90' o '15%' a número. None si la columna no es numérica."""
    valores = serie.dropna().astype(str)
    if valores.empty:
        return None
    limpios = valores.str.replace(_SIMBOLOS, "", regex=True)
    # 1) Formato estándar (1234.5) con símbolos sacados.
    estandar = pd.to_numeric(limpios, errors="coerce")
    if _proporcion(estandar.notna(), len(valores)) >= MIN_PROPORCION and limpios.ne(valores).any():
        return pd.to_numeric(serie.astype(str).str.replace(_SIMBOLOS, "", regex=True), errors="coerce")
    # 2) Formato argentino: solo si alguna celda usa coma decimal, para no confundir 1.234 (mil) con 1,234.
    if limpios.str.contains(",").any() and _proporcion(limpios.str.match(_NUMERO_AR), len(valores)) >= MIN_PROPORCION:
        texto = serie.astype(str).str.replace(_SIMBOLOS, "", regex=True)
        return pd.to_numeric(texto.str.replace(".", "", regex=False).str.replace(",", ".", regex=False),
                             errors="coerce")
    return None


def convertir_numeros(df: pd.DataFrame) -> pd.DataFrame:
    """Convierte a número las columnas de texto que en realidad son importes o porcentajes."""
    df = df.copy()
    for col in df.columns:
        if _es_texto(df[col]):
            convertida = _intentar_numero(df[col])
            if convertida is not None:
                df[col] = convertida
    return df


# ---------------------------------------------------------------- Fechas
def _intentar_fecha(serie: pd.Series) -> pd.Series | None:
    """Devuelve la serie convertida a fecha, o None si no parece una fecha."""
    valores = serie.dropna().astype(str)
    if valores.empty:
        return None
    # Evita que "99,90" o "2024" se lean como fechas: tiene que tener forma de fecha.
    if _proporcion(valores.str.contains(_PARECE_FECHA), len(valores)) < MIN_PROPORCION:
        return None
    # 1º formato ISO (2025-06-15), 2º formato argentino con el día primero (15/06/2025)
    for opciones in ({"format": "ISO8601"}, {"format": "mixed", "dayfirst": True}):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                convertida = pd.to_datetime(serie, errors="coerce", **opciones)
            except (ValueError, TypeError, OverflowError):
                continue
        if _proporcion(convertida.notna(), len(valores)) >= MIN_PROPORCION:
            if getattr(convertida.dt, "tz", None) is not None:
                convertida = convertida.dt.tz_localize(None)  # Excel no acepta zonas horarias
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


# ---------------------------------------------------------------- Clasificación
def es_identificador(serie: pd.Series, nombre: str) -> bool:
    """Un ID: todos los valores distintos (y enteros o texto), o un nombre típico como 'id_cliente'."""
    valores = serie.dropna()
    if (pd.api.types.is_numeric_dtype(serie) and _NOMBRE_MEDIDA.search(nombre) and not _NOMBRE_ID.search(nombre)
            and not _NOMBRE_NUMERO_DE.search(nombre)):
        return False
    if len(valores) < 20:
        return bool(_NOMBRE_ID.search(nombre)) and valores.is_unique
    unicos = valores.is_unique
    entero = pd.api.types.is_integer_dtype(serie) or _es_texto(serie)
    return (unicos and entero) or (bool(_NOMBRE_ID.search(nombre)) and valores.nunique() / len(valores) > 0.9)


def es_link_imagen(serie: pd.Series) -> bool:
    """True si la columna trae links a fotos (la "Dirección URL de la imagen" de Power BI)."""
    valores = serie.dropna()
    return (not valores.empty and _es_texto(serie)
            and _proporcion(valores.astype(str).str.match(_LINK_IMAGEN), len(valores)) >= MIN_PROPORCION)


def clasificar_columnas(df: pd.DataFrame) -> dict[str, list[str]]:
    """Clasifica las columnas en numéricas, categóricas, fechas y otras (IDs, texto libre)."""
    tipos = {"numericas": [], "categoricas": [], "fechas": [], "otras": []}
    for col in df.columns:
        serie = df[col]
        if pd.api.types.is_bool_dtype(serie):
            tipos["categoricas"].append(col)
        elif pd.api.types.is_datetime64_any_dtype(serie):
            tipos["fechas"].append(col)
        elif pd.api.types.is_numeric_dtype(serie):
            # Un número de cliente o de factura no se suma: va a "otras".
            tipos["otras" if es_identificador(serie, col) else "numericas"].append(col)
        elif es_link_imagen(serie):
            tipos["otras"].append(col)  # fotos: se muestran, no se filtran
        elif serie.nunique() <= MAX_CATEGORIAS:
            tipos["categoricas"].append(col)
        else:
            tipos["otras"].append(col)  # IDs, nombres, texto libre: no se filtran
    return tipos


NOMBRE_TIPO = {"numericas": "Numérica", "categoricas": "Categórica", "fechas": "Fecha", "otras": "Texto / ID"}
COLOR_TIPO = {"numericas": "blue", "categoricas": "violet", "fechas": "green", "otras": "gray"}
ICONO_TIPO = {"numericas": ":material/numbers:", "categoricas": ":material/label:",
              "fechas": ":material/calendar_month:", "otras": ":material/notes:"}


def tipo_de(col: str, tipos: dict[str, list[str]]) -> str:
    for tipo, columnas in tipos.items():
        if col in columnas:
            return tipo
    return "otras"
