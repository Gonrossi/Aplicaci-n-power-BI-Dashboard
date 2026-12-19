# 📊 CSV Dashboard

App web en Python que recibe **cualquier archivo CSV** y genera automáticamente un dashboard interactivo:
KPIs, gráficos, filtros y exportación. Hecha con Streamlit, Pandas y Plotly, sin Power BI ni DAX.

![Captura del dashboard](docs/captura.png)

## Qué hace
- **Carga flexible:** detecta solo el separador (`,` o `;`) y el encoding (UTF-8 o Latin-1).
- **Detección de tipos:** clasifica cada columna en numérica, categórica, fecha u otra. Reconoce fechas ISO y con el día primero (`15/06/2025`).
- **Filtros automáticos** en la barra lateral según el tipo de cada columna.
- **KPIs** con total o promedio por columna, configurables.
- **Gráficos automáticos:** barras por categoría, histograma y evolución en el tiempo.
- **Cruce de dos columnas:** elige solo el gráfico adecuado (barras, líneas, dispersión o matriz de calor).
- **Exportación** de los datos filtrados y de un resumen por columna, en formato Excel en español (`;`) o CSV estándar.

## Estructura
```
├── app.py                  ← pantalla principal y layout
├── utils/
│   ├── columnas.py         ← detección de tipos y fechas
│   ├── filtros.py          ← filtros de la barra lateral
│   ├── graficos.py         ← KPIs y gráficos con Plotly
│   └── exportar.py         ← descarga en CSV y resumen
├── data/ventas_ejemplo.csv ← datos de ejemplo
├── .streamlit/config.toml  ← tema y límite de subida
└── requirements.txt
```

## Correrla en tu PC
```bash
python -m venv .venv
.venv\Scripts\activate        # Windows (en Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt
streamlit run app.py
```

## Publicarla en internet (gratis)
1. Entrá a [share.streamlit.io](https://share.streamlit.io) e iniciá sesión con GitHub.
2. *Create app* → *Deploy a public app from GitHub*.
3. Repositorio: este repo, rama `main`, archivo principal `app.py`.
4. En *Advanced settings* elegí Python 3.12 o 3.13 y dale *Deploy*.

## Fases del proyecto
- [x] Fase 1: carga de CSV, vista previa y resumen
- [x] Fase 2: detección de tipos de columna y filtros
- [x] Fase 3: KPIs y gráficos
- [x] Fase 4: exportación y layout
