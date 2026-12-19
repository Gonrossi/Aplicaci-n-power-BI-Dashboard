"""Exportación: datos filtrados y resumen por columna, en CSV o Excel.

Equivale a "Exportar datos" de un visual de Power BI, pero de toda la tabla
filtrada y con un resumen estadístico que armamos nosotros.
"""
import io

import pandas as pd
from openpyxl.styles import Font, PatternFill

from utils.columnas import NOMBRE_TIPO, tipo_de

FORMATOS = {
    "Excel (.xlsx)": {},
    "CSV para Excel en español (;)": {"sep": ";", "decimal": ","},
    "CSV estándar (,)": {"sep": ",", "decimal": "."},
}
_PELIGROSOS = ("=", "+", "-", "@", "\t", "\r")


def _proteger(df: pd.DataFrame) -> pd.DataFrame:
    """Evita la 'inyección de fórmulas': un texto como =HYPERLINK(...) se ejecutaría al abrirlo en Excel.

    Solo toca celdas de texto que empiezan con esos símbolos, agregándoles un apóstrofo adelante.
    """
    df = df.copy()
    for col in df.columns:
        if pd.api.types.is_object_dtype(df[col]) or pd.api.types.is_string_dtype(df[col]):
            texto = df[col].astype("string")
            riesgo = texto.str.startswith(_PELIGROSOS).fillna(False)
            if riesgo.any():
                df[col] = df[col].where(~riesgo, "'" + texto)
    return df


def a_csv(df: pd.DataFrame, formato: str) -> bytes:
    """Convierte a CSV en bytes. utf-8-sig hace que Excel muestre bien los acentos."""
    return _proteger(df).to_csv(index=False, **FORMATOS[formato]).encode("utf-8-sig")


def a_excel(hojas: dict[str, pd.DataFrame]) -> bytes:
    """Un .xlsx con una hoja por tabla, encabezado fijo, filtros y columnas con ancho automático."""
    salida = io.BytesIO()
    with pd.ExcelWriter(salida, engine="openpyxl") as writer:
        for nombre, df in hojas.items():
            _proteger(df).to_excel(writer, sheet_name=nombre[:31], index=False)
            hoja = writer.sheets[nombre[:31]]
            hoja.freeze_panes = "A2"
            hoja.auto_filter.ref = hoja.dimensions
            for celda in hoja[1]:
                celda.font = Font(bold=True, color="FFFFFF")
                celda.fill = PatternFill("solid", fgColor="4F46E5")
            for i, col in enumerate(df.columns, start=1):
                muestra = df[col].head(200).astype(str).str.len().max() if len(df) else 0
                ancho = min(max(len(str(col)), int(muestra or 0)) + 2, 50)
                hoja.column_dimensions[hoja.cell(row=1, column=i).column_letter].width = ancho
    return salida.getvalue()


def resumen_columnas(df: pd.DataFrame, tipos: dict[str, list[str]]) -> pd.DataFrame:
    """Una fila por columna con tipo, nulos, distintos y estadísticas si es numérica."""
    filas = []
    for col in df.columns:
        tipo = tipo_de(col, tipos)
        fila = {
            "columna": col,
            "tipo": NOMBRE_TIPO[tipo],
            "registros": int(df[col].notna().sum()),
            "nulos": int(df[col].isna().sum()),
            "pct_nulos": round(df[col].isna().mean() * 100, 1) if len(df) else 0.0,
            "valores_distintos": int(df[col].nunique()),
        }
        if tipo == "numericas":
            fila.update(suma=df[col].sum(), promedio=df[col].mean(), mediana=df[col].median(),
                        minimo=df[col].min(), maximo=df[col].max())
        elif tipo == "fechas":
            fila.update(fecha_desde=df[col].min(), fecha_hasta=df[col].max())
        elif tipo == "categoricas" and df[col].notna().any():
            fila.update(valor_mas_frecuente=str(df[col].mode().iloc[0]))
        filas.append(fila)
    return pd.DataFrame(filas)
