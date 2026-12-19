# 📊 CSV Dashboard

App web en Python que recibe **cualquier archivo CSV o Excel** y genera automáticamente un dashboard interactivo:
KPIs, gráficos, filtros y exportación. Hecha con Streamlit, Pandas y Plotly, sin Power BI ni DAX.

![Captura del dashboard](docs/captura.png)

## Qué hace
- **Carga flexible:** CSV con cualquier separador (`,` `;` tab `|`), encoding UTF-8, UTF-16 o Windows/Latin-1, y también Excel (`.xlsx`) y Parquet. Convierte solo los números escritos a la argentina (`$ 1.234,50`, `15%`) y las fechas (`15/06/2025`).
- **Detección de tipos:** numérica, categórica, fecha o texto/ID. Los identificadores (número de cliente, DNI…) no se suman como KPI.
- **Filtros automáticos** en la barra lateral: elegís por qué columnas filtrar, ves cuántos filtros hay activos y los limpiás con un botón.
- **Hallazgos automáticos** en lenguaje natural (categoría que más aporta, mejor mes, variación del último período, correlaciones, Pareto).
- **KPIs con tendencia:** total o promedio, variación contra el período anterior y mini gráfico de evolución.
- **Gráficos automáticos:** evolución en el tiempo, ranking por categoría (Top 5/10/20, suma o promedio de cualquier medida) e histograma con mediana.
- **Cruce de dos columnas** con varios tipos de gráfico (barras, cajas, treemap, dispersión con tendencia, densidad, matriz) y **mapa de correlaciones**.
- **Calidad de datos:** puntaje de 0 a 100 y alertas de vacíos, duplicados, columnas constantes, IDs y valores atípicos.
- **Detalle de columna** en un diálogo con sus estadísticas y su gráfico.
- **Exportación** a Excel (`.xlsx`) o CSV, incluido un reporte completo con datos, resumen y alertas en 3 hojas.
- **Modo claro y oscuro** con tema propio (tipografía Inter, paleta índigo).

![Modo oscuro](docs/captura-oscuro.png)

## Estructura
```
├── app.py                  ← pantalla principal y layout
├── utils/
│   ├── carga.py            ← lectura robusta de CSV / Excel / Parquet
│   ├── columnas.py         ← detección de tipos, números y fechas
│   ├── filtros.py          ← filtros de la barra lateral
│   ├── graficos.py         ← KPIs, gráficos y plantilla visual de Plotly
│   ├── calidad.py          ← puntaje y alertas de calidad de datos
│   ├── hallazgos.py        ← hallazgos automáticos en texto
│   └── exportar.py         ← descarga en Excel/CSV y resumen
├── data/ventas_ejemplo.csv ← datos de ejemplo
├── .streamlit/config.toml  ← tema (claro/oscuro) y límite de subida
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
- [x] Fase 5: auditoría, calidad de datos, hallazgos automáticos y rediseño visual
