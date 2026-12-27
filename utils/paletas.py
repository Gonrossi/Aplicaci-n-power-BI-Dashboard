"""Paletas de colores de la app: una sola fuente de verdad para gráficos e interfaz.

Es lo que en Power BI hace un "Tema": cambiás la paleta y cambia todo el informe.

- Los 8 colores de cada paleta se eligieron con un validador, no a ojo: dos colores vecinos se
  distinguen bien, también con los daltonismos más comunes (protanopia y deuteranopia).
- Cada categoría conserva su color en todos los gráficos, aunque filtres (ver `mapa_colores`).
"""
import pandas as pd
import streamlit as st

NEUTRO = "#94a3b8"  # para "Otros" y para las categorías que no entran en los 8 colores

PALETAS = {
    # La de la marca (ver marca/README.md): azul y amarillo. Los 8 colores son los validados de "Vibrante".
    "Vistazo": {
        "icono": "👁️", "colores": ["#2563eb", "#f2a600", "#e2498a", "#0aa5d6", "#f4633a", "#00a88f", "#7c4ddb", "#0aa84f"],
        "escala": ["#dbeafe", "#93c5fd", "#3b82f6", "#1e3a8a"], "hero": ["#172e7c", "#1d4ed8", "#2563eb"],
        "tarjetas": ["#1d4ed8", "#0f766e", "#f2a600", "#1e3a8a"],
    },
    "Vibrante": {
        "icono": "🎨", "colores": ["#2563eb", "#f2a600", "#e2498a", "#0aa5d6", "#f4633a", "#00a88f", "#7c4ddb", "#0aa84f"],
        "escala": ["#dbeafe", "#93c5fd", "#3b82f6", "#1e3a8a"], "hero": ["#1d4ed8", "#4f46e5", "#a21caf"],
        "tarjetas": ["#1d4ed8", "#0f766e", "#f2a600", "#be185d"],
    },
    "Océano": {
        "icono": "🌊", "colores": ["#2563eb", "#f2a600", "#12a594", "#5a52ea", "#0a9fc0", "#8a9a0b", "#5b9cf0", "#0d9488"],
        "escala": ["#dbeafe", "#93c5fd", "#3b82f6", "#1e3a8a"], "hero": ["#1d4ed8", "#2563eb", "#0e7490"],
        "tarjetas": ["#1d4ed8", "#0f766e", "#f2a600", "#4338ca"],
    },
    "Atardecer": {
        "icono": "🌇", "colores": ["#7c3aed", "#f2a600", "#b45309", "#f0708a", "#5a52ea", "#ea580c", "#c026d3", "#e11d48"],
        "escala": ["#ede9fe", "#c4b5fd", "#8b5cf6", "#4c1d95"], "hero": ["#6d28d9", "#be185d", "#c2410c"],
        "tarjetas": ["#6d28d9", "#be185d", "#f2a600", "#c2410c"],
    },
    "Selva": {
        "icono": "🌿", "colores": ["#15803d", "#f2a600", "#4d8a0f", "#7c4ddb", "#74b816", "#0b74b5", "#ea580c", "#0d9488"],
        "escala": ["#dcfce7", "#86efac", "#22a355", "#14532d"], "hero": ["#166534", "#0f766e", "#0369a1"],
        "tarjetas": ["#166534", "#0f766e", "#f2a600", "#0b5f96"],
    },
}
PREDETERMINADA = "Vistazo"


def activa() -> dict:
    """La paleta elegida en la barra lateral (cada persona conectada tiene la suya)."""
    return PALETAS.get(st.session_state.get("paleta"), PALETAS[PREDETERMINADA])


def colores() -> list[str]:
    return activa()["colores"]


def principal() -> str:
    return colores()[0]


def escala() -> list[str]:
    """Escala secuencial: más valor, más oscuro."""
    return activa()["escala"]


def es_oscuro() -> bool | None:
    """True/False según el tema que ve la persona. None si el navegador todavía no lo informó."""
    tipo = st.context.theme.type
    return None if tipo is None else tipo == "dark"


def color_texto() -> str:
    """Color de ejes y etiquetas con buen contraste en el tema actual."""
    return {True: "#cbd5e1", False: "#475569", None: "#64748b"}[es_oscuro()]


def con_alfa(color: str, alfa: float) -> str:
    """'#2563eb', 0.3 -> 'rgba(37,99,235,0.3)'."""
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return f"rgba({r},{g},{b},{alfa})"


def tinta(color: str) -> str:
    """Texto blanco o casi negro según qué tan claro es el fondo."""
    canales = []
    for i in (1, 3, 5):
        c = int(color[i:i + 2], 16) / 255
        canales.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    luminancia = 0.2126 * canales[0] + 0.7152 * canales[1] + 0.0722 * canales[2]
    return "#0f172a" if luminancia > 0.36 else "#ffffff"


def orden_categorias(df: pd.DataFrame, categoricas: list[str]) -> dict[str, list[str]]:
    """Los 8 valores más frecuentes de cada categoría en el archivo completo (sin filtros)."""
    return {c: df[c].dropna().astype(str).value_counts().head(8).index.tolist() for c in categoricas}


def mapa_colores(col: str, valores) -> dict[str, str]:
    """Color de cada valor. Sale del archivo completo, así filtrar no repinta lo que queda."""
    orden = st.session_state.get("_orden_categorias", {}).get(col)
    if orden is None:
        orden = [str(v) for v in valores if str(v) not in ("Otros", "(vacío)")][:8]
    fijos = dict(zip(orden, colores()))
    return {str(v): fijos.get(str(v), NEUTRO) for v in valores}
