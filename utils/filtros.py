"""Filtros dinámicos en la barra lateral, armados según el tipo de cada columna.

Equivale al panel de segmentaciones (slicers) de Power BI, pero se genera solo:
no hay que arrastrar cada campo a mano.
"""
import pandas as pd
import streamlit as st


def filtros_sidebar(df: pd.DataFrame, tipos: dict[str, list[str]]) -> pd.DataFrame:
    """Dibuja un filtro por columna en la sidebar y devuelve el DataFrame filtrado."""
    st.sidebar.header("🔎 Filtros")
    mascara = pd.Series(True, index=df.index)  # empieza "todo seleccionado"

    # --- Categóricas: selector múltiple (vacío = sin filtro) ---
    for col in tipos["categoricas"]:
        opciones = sorted(df[col].dropna().unique().tolist(), key=str)
        elegidos = st.sidebar.multiselect(col, opciones, key=f"cat_{col}")
        if elegidos:
            mascara &= df[col].isin(elegidos)

    # --- Numéricas: rango con slider ---
    for col in tipos["numericas"]:
        minimo, maximo = df[col].min(), df[col].max()
        if pd.isna(minimo) or minimo == maximo:
            continue  # columna vacía o con un solo valor: no tiene sentido filtrar
        entero = pd.api.types.is_integer_dtype(df[col])
        desde, hasta = st.sidebar.slider(
            col,
            min_value=int(minimo) if entero else float(minimo),
            max_value=int(maximo) if entero else float(maximo),
            value=(int(minimo), int(maximo)) if entero else (float(minimo), float(maximo)),
            key=f"num_{col}",
        )
        if (desde, hasta) != (minimo, maximo):
            mascara &= df[col].between(desde, hasta)

    # --- Fechas: rango de fechas ---
    for col in tipos["fechas"]:
        minimo, maximo = df[col].min(), df[col].max()
        if pd.isna(minimo):
            continue
        rango = st.sidebar.date_input(
            col,
            value=(minimo.date(), maximo.date()),
            min_value=minimo.date(),
            max_value=maximo.date(),
            key=f"fecha_{col}",
        )
        if isinstance(rango, tuple) and len(rango) == 2:  # mientras elegís, puede venir 1 sola fecha
            desde, hasta = pd.Timestamp(rango[0]), pd.Timestamp(rango[1]) + pd.Timedelta(days=1)
            if (rango[0], rango[1]) != (minimo.date(), maximo.date()):
                mascara &= (df[col] >= desde) & (df[col] < hasta)

    return df[mascara]
