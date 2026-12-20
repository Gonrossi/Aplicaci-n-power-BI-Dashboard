"""Capa visual: CSS propio y bloques HTML (encabezados, tarjetas).

El tema de .streamlit/config.toml define colores y tipografías; acá va lo que el
tema no cubre (degradés, sombras, pestañas tipo "pastilla"). Todo el HTML que
lleva datos del usuario pasa por `html.escape`, así un CSV no puede inyectar código.
"""
from html import escape

import streamlit as st

# Degradés de la marca: índigo → violeta → rosa, y variantes para las tarjetas.
DEGRADES = [
    "linear-gradient(135deg, #3b82f6 0%, #0ea5e9 100%)",
    "linear-gradient(135deg, #0ea5e9 0%, #14b8a6 100%)",
    "linear-gradient(135deg, #facc15 0%, #eab308 100%)",
    "linear-gradient(135deg, #06b6d4 0%, #6366f1 100%)",
]
ACENTOS = ["#3b82f6", "#14b8a6", "#facc15", "#06b6d4", "#0ea5e9", "#84cc16", "#eab308", "#6366f1"]

_CSS = """
<style>
:root {
  --card: #ffffff; --card-borde: rgba(15,23,42,.07); --sombra: 0 1px 2px rgba(15,23,42,.04), 0 8px 24px -12px rgba(15,23,42,.12);
  --sombra-hover: 0 2px 4px rgba(15,23,42,.05), 0 18px 36px -16px rgba(29,78,216,.35); --suave: #64748b;
}
@media (prefers-color-scheme: dark) {
  :root { --card: #121933; --card-borde: rgba(148,163,184,.14); --sombra: 0 1px 2px rgba(0,0,0,.3), 0 10px 30px -12px rgba(0,0,0,.6);
          --sombra-hover: 0 2px 4px rgba(0,0,0,.3), 0 18px 40px -14px rgba(59,130,246,.45); --suave: #94a3b8; }
}

/* Fondo con manchas de color muy suaves */
[data-testid="stAppViewContainer"] {
  background-image: radial-gradient(900px 500px at 100% -10%, rgba(6,182,212,.10), transparent 60%),
                    radial-gradient(800px 500px at -10% 10%, rgba(59,130,246,.12), transparent 60%),
                    radial-gradient(700px 600px at 50% 120%, rgba(20,184,166,.08), transparent 60%);
  background-attachment: fixed;
}
[data-testid="stHeader"] { background: transparent; }
[data-testid="stMainBlockContainer"] { padding-top: 2.2rem; max-width: 1400px; }

/* Tarjetas: todo contenedor con key "card_..." */
[class*="st-key-card_"] {
  background: var(--card); border: 1px solid var(--card-borde) !important; border-radius: 1.1rem !important;
  box-shadow: var(--sombra); padding: 1.1rem 1.25rem 1rem !important; transition: box-shadow .2s ease, transform .2s ease;
}
[class*="st-key-card_"]:hover { box-shadow: var(--sombra-hover); }
[class*="st-key-card_"] h5 { font-size: 1.05rem; margin-bottom: .15rem; }

/* Tarjetas KPI blancas con franja de color arriba */
.st-key-kpis [data-testid="stMetric"] {
  background: var(--card); border: 1px solid var(--card-borde); border-radius: 1.1rem; box-shadow: var(--sombra);
  position: relative; overflow: hidden; padding: 1.1rem 1.2rem .4rem; transition: transform .2s ease, box-shadow .2s ease;
}
.st-key-kpis [data-testid="stMetric"]::before {
  content: ""; position: absolute; inset: 0 0 auto 0; height: 4px; background: var(--acento, #3b82f6);
}
.st-key-kpis [data-testid="stColumn"]:nth-child(4n+1) { --acento: linear-gradient(90deg,#3b82f6,#0ea5e9); }
.st-key-kpis [data-testid="stColumn"]:nth-child(4n+2) { --acento: linear-gradient(90deg,#0ea5e9,#14b8a6); }
.st-key-kpis [data-testid="stColumn"]:nth-child(4n+3) { --acento: linear-gradient(90deg,#facc15,#eab308); }
.st-key-kpis [data-testid="stColumn"]:nth-child(4n+4) { --acento: linear-gradient(90deg,#06b6d4,#6366f1); }
.st-key-kpis [data-testid="stMetric"]:hover, .st-key-top [data-testid="stMetric"]:hover { transform: translateY(-3px); box-shadow: var(--sombra-hover); }
[data-testid="stMetricLabel"] p { font-weight: 600; letter-spacing: .01em; }
[data-testid="stMetricValue"] { font-family: "Plus Jakarta Sans", Inter, sans-serif; font-weight: 800; letter-spacing: -.02em; }

/* Las 4 tarjetas de arriba: degradés llenos con texto blanco */
.st-key-top [data-testid="stMetric"] {
  border: none; border-radius: 1.2rem; padding: 1.1rem 1.3rem; color: #fff; transition: transform .2s ease, box-shadow .2s ease;
  box-shadow: 0 14px 30px -16px rgba(29,78,216,.6);
}
.st-key-top [data-testid="stColumn"]:nth-child(1) [data-testid="stMetric"] { background: #3b82f6; background-image: linear-gradient(135deg,#3b82f6,#0ea5e9); }
.st-key-top [data-testid="stColumn"]:nth-child(2) [data-testid="stMetric"] { background: #0ea5e9; background-image: linear-gradient(135deg,#0ea5e9,#14b8a6); }
.st-key-top [data-testid="stColumn"]:nth-child(3) [data-testid="stMetric"] { background: #facc15; background-image: linear-gradient(135deg,#facc15,#eab308); }
.st-key-top [data-testid="stColumn"]:nth-child(4) [data-testid="stMetric"] { background: #06b6d4; background-image: linear-gradient(135deg,#06b6d4,#6366f1); }
.st-key-top [data-testid="stMetric"] * { color: #fff !important; }
.st-key-top [data-testid="stColumn"]:nth-child(3) [data-testid="stMetric"] * { color: #422006 !important; }
.st-key-top [data-testid="stMetricLabel"] p { opacity: .9; text-transform: uppercase; font-size: .78rem; letter-spacing: .08em; }
.st-key-top [data-testid="stMetricValue"] { font-size: 2.3rem; }
.st-key-top [data-testid="stMetricDelta"] { background: rgba(255,255,255,.2) !important; }
.st-key-top [data-testid="stMetricDelta"] svg { fill: #fff; }

/* Pestañas tipo pastilla */
.stTabs [role="tablist"] { gap: .35rem; background: var(--card); padding: .35rem; border-radius: 999px; border-bottom: none;
  border: 1px solid var(--card-borde); box-shadow: var(--sombra); width: fit-content; max-width: 100%; overflow-x: auto; }
.stTabs [role="tablist"]::after, .stTabs [role="tablist"]::before { display: none; }
.stTabs [data-testid="stTab"] { border-radius: 999px; padding: .5rem 1.1rem; height: auto; transition: background .2s ease; }
.stTabs [data-testid="stTab"]:hover { background: rgba(59,130,246,.10); }
.stTabs [data-testid="stTab"][aria-selected="true"] { background: linear-gradient(135deg,#3b82f6,#0ea5e9);
  box-shadow: 0 8px 18px -8px rgba(59,130,246,.8); }
.stTabs [data-testid="stTab"][aria-selected="true"] p, .stTabs [data-testid="stTab"][aria-selected="true"] span { color: #fff !important; }
.stTabs .react-aria-SelectionIndicator { display: none; }
.stTabs [role="tabpanel"] { padding-top: 1.2rem; }

/* Hallazgos: tarjetitas con borde de color a la izquierda */
[class*="st-key-hallazgo_"] { background: var(--card); border: 1px solid var(--card-borde); border-left: 4px solid var(--acento-h, #3b82f6);
  border-radius: .9rem; padding: .8rem 1rem .95rem !important; box-shadow: var(--sombra); height: 100%; }
.st-key-hallazgo_1 { --acento-h: #14b8a6; } .st-key-hallazgo_2 { --acento-h: #facc15; }
.st-key-hallazgo_3 { --acento-h: #06b6d4; } .st-key-hallazgo_4 { --acento-h: #0ea5e9; }
[class*="st-key-hallazgo_"] p { margin: 0; line-height: 1.45; }

/* Botones primarios con degradé */
[data-testid="stBaseButton-primary"] { background: linear-gradient(135deg,#3b82f6,#0ea5e9 60%,#06b6d4); border: none;
  box-shadow: 0 10px 22px -10px rgba(59,130,246,.75); transition: transform .15s ease, box-shadow .15s ease, filter .15s ease; }
[data-testid="stBaseButton-primary"]:hover { transform: translateY(-1px); filter: brightness(1.06); box-shadow: 0 14px 28px -10px rgba(6,182,212,.6); }

/* Barra lateral */
[data-testid="stSidebar"] { border-right: 1px solid var(--card-borde); }
.marca { display: flex; align-items: center; gap: .7rem; margin: .2rem 0 1rem; }
.marca .logo { width: 2.5rem; height: 2.5rem; border-radius: .8rem; display: grid; place-items: center; font-size: 1.3rem;
  background: linear-gradient(135deg,#3b82f6,#06b6d4); box-shadow: 0 8px 18px -8px rgba(59,130,246,.8); color: #fff; }
.marca .nombre { font-family: "Plus Jakarta Sans", sans-serif; font-weight: 800; font-size: 1.15rem; line-height: 1.1; }
.marca .sub { font-size: .78rem; color: var(--suave); }

/* Encabezados con degradé */
.hero { position: relative; overflow: hidden; border-radius: 1.4rem; padding: 2rem 2.3rem; color: #fff;
  background: linear-gradient(120deg, #1d4ed8 0%, #2563eb 50%, #0891b2 100%); box-shadow: 0 24px 50px -24px rgba(29,78,216,.7); }
.hero::after { content: ""; position: absolute; width: 420px; height: 420px; right: -120px; top: -180px; border-radius: 50%;
  background: radial-gradient(circle, rgba(255,255,255,.22), transparent 65%); }
.hero::before { content: ""; position: absolute; width: 300px; height: 300px; left: 35%; bottom: -220px; border-radius: 50%;
  background: radial-gradient(circle, rgba(255,255,255,.12), transparent 65%); }
.hero h1 { color: #fff !important; margin: 0 0 .35rem; font-size: 2.4rem; line-height: 1.1; padding: 0; }
.hero p { color: rgba(255,255,255,.88); margin: 0; font-size: 1.05rem; max-width: 48rem; }
.hero .chip { display: inline-flex; align-items: center; gap: .35rem; background: rgba(255,255,255,.16); border: 1px solid rgba(255,255,255,.28);
  padding: .25rem .75rem; border-radius: 999px; font-size: .8rem; margin: 0 .35rem .8rem 0; backdrop-filter: blur(6px); }
.hero .fila { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-end; gap: 1rem; position: relative; z-index: 1; }

/* Pasos de la bienvenida */
.paso { background: var(--card); border: 1px solid var(--card-borde); border-radius: 1.2rem; padding: 1.4rem; box-shadow: var(--sombra);
  height: 100%; transition: transform .2s ease, box-shadow .2s ease; }
.paso:hover { transform: translateY(-4px); box-shadow: var(--sombra-hover); }
.paso .icono { width: 3rem; height: 3rem; border-radius: 1rem; display: grid; place-items: center; font-size: 1.5rem; margin-bottom: .9rem; color: #fff; }
.paso h3 { margin: 0 0 .35rem; font-size: 1.2rem; padding: 0; }
.paso p { margin: 0; color: var(--suave); font-size: .93rem; line-height: 1.5; }
</style>
"""


def aplicar():
    st.html(_CSS)


def marca():
    st.html('<div class="marca"><div class="logo">📊</div><div><div class="nombre">CSV Dashboard</div>'
            '<div class="sub">Tus datos, en un tablero</div></div></div>')


def encabezado(nombre_archivo: str, chips: list[str], titulo: str = "Dashboard"):
    """Banner con degradé arriba del tablero. `chips` son textos cortos (se escapan)."""
    chips_html = "".join(f'<span class="chip">{escape(c)}</span>' for c in chips)
    st.html(f"""
    <div class="hero"><div class="fila">
      <div><span class="chip">📄 {escape(nombre_archivo)}</span>
           <h1>{escape(titulo)}</h1>
           <p>Todo se calcula solo a partir de tu archivo. Usá los filtros de la izquierda para enfocarte.</p></div>
      <div>{chips_html}</div>
    </div></div>""")


def bienvenida():
    st.html("""
    <div class="hero" style="padding:2.8rem 2.6rem">
      <div class="fila"><div>
        <span class="chip">✨ Streamlit · Pandas · Plotly</span>
        <h1 style="font-size:2.9rem">Tu dashboard, a partir de cualquier CSV</h1>
        <p>Subí un archivo y en segundos tenés KPIs, gráficos interactivos, filtros, hallazgos automáticos
           y un control de calidad de datos. Sin Power BI, sin DAX, sin configurar nada.</p>
      </div></div>
    </div>""")


def paso(icono: str, titulo: str, texto: str, i: int):
    st.html(f'<div class="paso"><div class="icono" style="background:{DEGRADES[i % 4]}">{icono}</div>'
            f'<h3>{escape(titulo)}</h3><p>{escape(texto)}</p></div>')
