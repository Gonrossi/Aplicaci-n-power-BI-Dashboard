<picture>
  <source media="(prefers-color-scheme: dark)" srcset="marca/logo-oscuro.svg">
  <img src="marca/logo.svg" alt="Vistazo" height="64">
</picture>

# Vistazo

**Tus datos, de un vistazo.** App web en Python que recibe **cualquier archivo CSV o Excel** y genera automáticamente un dashboard interactivo:
KPIs, gráficos, filtros y exportación. Hecha con Streamlit, Pandas y Plotly, sin Power BI ni DAX.

![Captura del dashboard](docs/captura.png)

## Qué hace
- **Carga flexible:** CSV con cualquier separador (`,` `;` tab `|`), encoding UTF-8, UTF-16 o Windows/Latin-1, y también Excel (`.xlsx` y `.xls`) y Parquet. Convierte solo los números escritos a la argentina (`$ 1.234,50`, `15%`) y las fechas (`15/06/2025`).
- **Cualquier Excel:** si tiene varias hojas elegís cuál analizar, y la app encuentra sola la fila de los títulos aunque arriba haya un membrete o filas vacías (también en CSV). Si no acierta, la cambiás a mano.
- **Detección de tipos:** numérica, categórica, fecha o texto/ID. Los identificadores (número de cliente, DNI…) no se suman como KPI.
- **Preparar los datos** (en *Datos*), como el editor de Power Query: cambiás a mano el tipo de una columna, agregás columnas calculadas con fórmulas al estilo DAX (`[total] / [cantidad]`, `SI([total] > 1000; "Grande"; "Chica")`) y ves los pasos aplicados. Los pasos se guardan en un archivo y se reusan con los datos del mes siguiente.
- **Sumar otra tabla** (en *Datos*): ponés varios meses uno abajo del otro (*Anexar consultas*) o traés columnas de una lista de productos, clientes o vendedores (*Combinar consultas* o BUSCARV). La app sugiere qué columna une las tablas, nunca duplica filas y te avisa cuáles no encontraron pareja.
- **Preguntale a tus datos** (en *Resumen*): escribís `top 5 vendedores en Norte en 2025` y te responde con una frase y un gráfico. No usa IA ni tiene costo: reconoce tus columnas, tus valores y un vocabulario fijo. Siempre dice qué entendió, qué palabras no tuvo en cuenta, y cómo se hace lo mismo en DAX y en Pandas.
- **Filtros automáticos** en la barra lateral: elegís por qué columnas filtrar, ves cuántos filtros hay activos y los limpiás con un botón.
- **Menú ilustrado:** cada sección tiene su dibujo y queda en la dirección de la página (`?menu=Ventas`), así podés compartir el link a una sección.
- **Sección Ventas**, inspirada en los tableros comerciales más usados:
  - **Meta del período:** velocímetro contra una meta automática (que se ajusta a los filtros) o fija.
  - **Podio** de vendedores, clientes o la categoría que elijas, con la variación del último período.
  - **Vitrina:** una tarjeta con imagen por rubro o producto y un botón para filtrar. Si el CSV trae una columna con links a fotos, usa tus fotos.
  - **Burbujas** (volumen contra valor), **rosa de estacionalidad**, **carrera de posiciones**, **flujo** (Sankey) y **embudo** si hay una columna de etapas.
- **Paletas de colores** (Vistazo, Vibrante, Océano, Atardecer, Selva) que cambian toda la app. Cada categoría conserva su color en todos los gráficos, aunque filtres.
- **Tu marca:** título y logo propios en el encabezado.
- **Hallazgos automáticos** en lenguaje natural (categoría que más aporta, mejor mes, variación del último período, correlaciones, Pareto).
- **KPIs con tendencia:** total o promedio, variación contra el período anterior y mini gráfico de evolución.
- **Gráficos automáticos:** evolución en el tiempo con **pronóstico** de los próximos períodos y **marcado de anomalías**, ranking por categoría (Top 5/10/20, suma o promedio de cualquier medida) e histograma con mediana.
- **Clic para filtrar (filtrado cruzado):** tocás una barra del ranking y todo el dashboard se filtra por esa categoría, como en Power BI.
- **Pestaña Análisis** con visuales "de analista", cada uno con su conclusión escrita:
  - **Pareto 80/20:** qué pocas categorías explican la mayor parte del total.
  - **¿Qué explicó el cambio?:** cascada (waterfall) del período anterior al último, abierta por categoría.
  - **Árbol de descomposición:** abrí el total por varias categorías en cadena y profundizá con clics.
  - **Calendario de calor:** día de la semana × mes, para ver cuándo se concentra la actividad.
  - **Matriz dinámica:** tabla dinámica con totales y escala de colores (la "Matriz" de Power BI).
- **Comparar** dos grupos (Norte contra Sur) o dos períodos (últimos 30 días contra los 30 anteriores): totales, promedios, dónde está la diferencia y las dos evoluciones superpuestas.
- **Cruce de dos columnas** con varios tipos de gráfico (barras, puntos, radar, cajas, violín, treemap, flujo, sol, dispersión con tendencia, densidad, matriz) y **mapa de correlaciones**.
- **Calidad de datos:** puntaje de 0 a 100 y alertas de vacíos, duplicados, columnas constantes, IDs y valores atípicos.
- **Detalle de columna** en un diálogo con sus estadísticas y su gráfico.
- **Exportación** a Excel (`.xlsx`) o CSV, incluido un reporte completo con datos, resumen y alertas en 3 hojas.
- **Reporte interactivo en HTML:** KPIs, hallazgos y todos los gráficos en un solo archivo que se abre en cualquier navegador (para mandar por mail o WhatsApp).
- **Modo claro y oscuro** con tema propio (tipografía Inter).

![Preguntale a tus datos](docs/captura-preguntar.png)

![Sección Ventas](docs/captura-ventas.png)

![Sección Comparar](docs/captura-comparar.png)

![Sección Análisis](docs/captura-analisis.png)

![Modo oscuro](docs/captura-oscuro.png)

## Estructura
```
├── app.py                  ← pantalla principal y layout
├── utils/
│   ├── carga.py            ← lectura robusta de CSV / Excel / Parquet
│   ├── tabla.py            ← detecta en qué fila empieza la tabla
│   ├── columnas.py         ← detección de tipos, números y fechas
│   ├── preparar.py         ← pasos: cambio de tipo, columnas calculadas, guardar y cargar
│   ├── formulas.py         ← lenguaje de fórmulas (seguro: nunca ejecuta código)
│   ├── combinar.py         ← sumar otras tablas: filas abajo o columnas al costado
│   ├── preguntas.py        ← entiende preguntas en español y las pasa a una consulta
│   ├── textos.py           ← comparar textos sin acentos ni mayúsculas
│   ├── comparar.py         ← sección Comparar: dos grupos o dos períodos
│   ├── filtros.py          ← filtros de la barra lateral
│   ├── graficos.py         ← KPIs, gráficos, pronóstico y plantilla visual de Plotly
│   ├── ventas.py           ← sección Ventas: meta, podio, vitrina, burbujas, estacionalidad, carrera, flujo
│   ├── paletas.py          ← paletas de colores y color fijo por categoría
│   ├── marca.py            ← nombre, lema y logo de la app
│   ├── ilustraciones.py    ← dibujos SVG: portada, menú y rubros
│   ├── estilo.py           ← CSS y bloques visuales (encabezado, menú, tarjetas)
│   ├── analisis.py         ← Pareto, cascada, árbol de descomposición, calendario y matriz
│   ├── reporte.py          ← reporte HTML interactivo descargable
│   ├── calidad.py          ← puntaje y alertas de calidad de datos
│   ├── hallazgos.py        ← hallazgos automáticos en texto
│   └── exportar.py         ← descarga en Excel/CSV y resumen
├── marca/                  ← logo, ícono, imagen para redes y guía de marca
├── tests/                  ← pruebas automáticas (python -m pytest)
├── data/                   ← datos de ejemplo (ventas y vendedores)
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

Para correr las pruebas: `pip install pytest` y `python -m pytest`.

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
- [x] Fase 6: análisis avanzado (clic para filtrar, pronóstico, Pareto, cascada, árbol, calendario, matriz) y reporte HTML
- [x] Fase 7: menú ilustrado, sección Ventas, paletas de colores, logo propio y más formas de gráfico
- [x] Fase 8: preparar los datos (tipos a mano, columnas calculadas, pasos guardados) y sección Comparar
- [x] Fase 9: preguntas en español, sumar otras tablas y ejes de fecha sin meses en inglés
- [x] Fase 10: marca propia: nombre, logo, ícono y colores
