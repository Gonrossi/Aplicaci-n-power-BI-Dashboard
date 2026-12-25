"""Filtros dinámicos en la barra lateral, armados según el tipo de cada columna.

Equivale al panel de segmentaciones (slicers) de Power BI, pero se genera solo:
no hay que arrastrar cada campo a mano.
"""
import pandas as pd
import streamlit as st

VACIO = "(vacío)"  # opción para filtrar las filas sin valor en una categoría


def _extremos(serie: pd.Series) -> tuple:
    """Mínimo y máximo como los piden el slider (números) y el selector de fechas."""
    minimo, maximo = serie.min(), serie.max()
    if pd.api.types.is_datetime64_any_dtype(serie):
        return minimo.date(), maximo.date()
    conv = int if pd.api.types.is_integer_dtype(serie) else float
    return conv(minimo), conv(maximo)


def limpiar_filtros(prefijo: str, df: pd.DataFrame):
    """Callback del botón 'Limpiar filtros': deja cada filtro como al principio.

    Se escribe el valor inicial en vez de borrar la clave. Si se borra, el navegador vuelve a mandar
    el valor viejo en el clic siguiente y el filtro reaparece solo.
    """
    for col in df.columns:
        if f"{prefijo}cat_{col}" in st.session_state:
            st.session_state[f"{prefijo}cat_{col}"] = []
        for tipo in ("num_", "fecha_"):
            if f"{prefijo}{tipo}{col}" in st.session_state:
                st.session_state[f"{prefijo}{tipo}{col}"] = _extremos(df[col])


def _sugeridas(tipos: dict[str, list[str]]) -> list[str]:
    """Filtros que se muestran de entrada: fechas y hasta 4 categorías."""
    return tipos["fechas"][:1] + tipos["categoricas"][:4]


def filtros_sidebar(df: pd.DataFrame, tipos: dict[str, list[str]], prefijo: str) -> tuple[pd.DataFrame, int]:
    """Dibuja los filtros en la sidebar. Devuelve el DataFrame filtrado y cuántos filtros hay activos.

    `prefijo` identifica al archivo: así, si cambiás de CSV, no quedan filtros viejos colgados.
    """
    filtrables = tipos["fechas"] + tipos["categoricas"] + tipos["numericas"]
    mascara = pd.Series(True, index=df.index)  # empieza "todo seleccionado"
    activos = 0

    with st.sidebar:
        encabezado = st.container()
        elegidas = st.multiselect(
            "Filtrar por", filtrables, default=_sugeridas(tipos), key=f"{prefijo}columnas_filtro",
            placeholder="Elegí columnas para filtrar",
            help="Como el panel de filtros de Power BI: sumá solo las columnas que te interesan.")

        for col in elegidas:
            serie = df[col]
            # --- Categóricas: selector múltiple (vacío = sin filtro) ---
            if col in tipos["categoricas"]:
                opciones = sorted(serie.dropna().unique().tolist(), key=str)
                if serie.isna().any():
                    opciones.append(VACIO)
                elegidos = st.multiselect(col, opciones, key=f"{prefijo}cat_{col}", placeholder="Todos")
                if elegidos:
                    activos += 1
                    mascara &= serie.isin(elegidos) | (serie.isna() if VACIO in elegidos else False)

            # --- Numéricas: rango con slider ---
            elif col in tipos["numericas"]:
                minimo, maximo = serie.min(), serie.max()
                if pd.isna(minimo) or minimo == maximo:
                    st.caption(f"**{col}**: tiene un único valor, no hay nada para filtrar.")
                    continue
                entero = pd.api.types.is_integer_dtype(serie)
                conv = int if entero else float
                desde, hasta = st.slider(col, min_value=conv(minimo), max_value=conv(maximo),
                                         value=(conv(minimo), conv(maximo)), key=f"{prefijo}num_{col}")
                if desde > conv(minimo) or hasta < conv(maximo):
                    activos += 1
                    mascara &= serie.between(desde, hasta)

            # --- Fechas: rango de fechas ---
            elif col in tipos["fechas"]:
                minimo, maximo = serie.min(), serie.max()
                if pd.isna(minimo):
                    continue
                rango = st.date_input(col, value=(minimo.date(), maximo.date()), min_value=minimo.date(),
                                      max_value=maximo.date(), key=f"{prefijo}fecha_{col}", format="DD/MM/YYYY")
                # Mientras elegís, el widget puede devolver una sola fecha: esperamos a tener las dos.
                if isinstance(rango, tuple) and len(rango) == 2 and rango != (minimo.date(), maximo.date()):
                    activos += 1
                    desde, hasta = pd.Timestamp(rango[0]), pd.Timestamp(rango[1]) + pd.Timedelta(days=1)
                    mascara &= (serie >= desde) & (serie < hasta)

        with encabezado:
            izquierda, derecha = st.columns([3, 2], vertical_alignment="center")
            izquierda.markdown("#### :material/filter_alt: Filtros")
            if activos:
                derecha.badge(f"{activos} activo{'s' if activos > 1 else ''}", color="primary")
            st.button("Limpiar filtros", icon=":material/filter_alt_off:", on_click=limpiar_filtros,
                      args=(prefijo, df), disabled=activos == 0, width="stretch", key=f"{prefijo}limpiar")

    return df[mascara], activos
