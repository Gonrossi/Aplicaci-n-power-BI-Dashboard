# CSV Dashboard

App web en Python (Streamlit + Pandas + Plotly) que recibe cualquier CSV y genera un dashboard resumen.

## Cómo correrla

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt
streamlit run app.py
```

Probala con `data/ventas_ejemplo.csv`.

## Fases
- [x] Fase 1: carga de CSV, vista previa y resumen
- [x] Fase 2: detección de tipos de columna y filtros
- [ ] Fase 3: KPIs y gráficos
- [ ] Fase 4: exportación y layout
