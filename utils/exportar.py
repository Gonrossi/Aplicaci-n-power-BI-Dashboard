"""Exportación a CSV: datos filtrados y resumen por columna.

Equivale a "Exportar datos" de un visual de Power BI, pero de toda la tabla
filtrada y con un resumen estadístico que armamos nosotros.
"""
import pandas as pd

FORMATOS = {
    "Excel en español (separador ;)": {"sep": ";", "decimal": ","},
    "CSV estándar (separador ,)": {"sep": ",", "decimal": "."},
}


def a_csv(df: pd.DataFrame, formato: str) -> bytes:
    """Convierte a CSV en bytes. utf-8-sig hace que Excel muestre bien los acentos."""
    return df.to_csv(index=False, encoding="utf-8-sig", **FORMATOS[formato]).encode("utf-8-sig")


def resumen_columnas(df: pd.DataFrame, tipos: dict[str, list[str]]) -> pd.DataFrame:
    """Una fila por columna con tipo, nulos, distintos y estadísticas si es numérica."""
    nombre_tipo = {"numericas": "Numérica", "categoricas": "Categórica", "fechas": "Fecha", "otras": "Texto"}
    filas = []
    for col in df.columns:
        tipo = next((t for t, cols in tipos.items() if col in cols), "otras")
        fila = {
            "columna": col,
            "tipo": nombre_tipo[tipo],
            "registros": int(df[col].notna().sum()),
            "nulos": int(df[col].isna().sum()),
            "pct_nulos": round(df[col].isna().mean() * 100, 1),
            "valores_distintos": int(df[col].nunique()),
        }
        if tipo == "numericas":
            fila.update(suma=df[col].sum(), promedio=df[col].mean(), mediana=df[col].median(),
                        minimo=df[col].min(), maximo=df[col].max())
        elif tipo == "fechas":
            fila.update(fecha_desde=df[col].min(), fecha_hasta=df[col].max())
        elif tipo == "categoricas" and df[col].notna().any():
            fila.update(valor_mas_frecuente=df[col].mode().iloc[0])
        filas.append(fila)
    return pd.DataFrame(filas)
