"""Capa visual: CSS propio y bloques HTML (encabezados, menú ilustrado, tarjetas).

El tema de .streamlit/config.toml define tipografías y fondos; acá va lo que el tema no cubre
(degradés, sombras, menú con dibujos). Los colores salen de la paleta elegida (utils/paletas.py).
Todo el HTML que lleva datos del usuario pasa por `html.escape`, así un CSV no puede inyectar código.
"""
import logging
from contextlib import contextmanager
from html import escape

import streamlit as st

from utils import ilustraciones, paletas

# Menú: nombre de la pestaña y la ayuda corta que se lee debajo.
MENU = [("Resumen", "Lo esencial"), ("Ventas", "Metas y podio"), ("Análisis", "Los porqués"), ("Comparar", "Uno contra otro"),
        ("Cruzar", "Armá tu gráfico"), ("Calidad", "Datos sanos"), ("Datos", "La tabla"), ("Exportar", "Llevátelo")]

_log = logging.getLogger(__name__)


@contextmanager
def tarjeta(clave: str, **opciones):
    """Una tarjeta que se banca sus propios errores.

    Si un gráfico no puede con los datos del archivo, avisa ahí mismo y el resto del tablero sigue andando.
    El detalle técnico queda en el log de la app (en Streamlit Cloud: "Manage app").
    """
    with st.container(key=clave, **opciones):
        try:
            yield
        except Exception as error:  # st.stop() y los reruns no son Exception: pasan de largo
            _log.exception("Falló la tarjeta %s", clave)
            st.warning(f"No pudimos armar esta parte con tus datos ({type(error).__name__}). "
                       "El resto del tablero funciona igual.", icon=":material/warning:")


_CSS = """
<style>
:root {
  --card: #ffffff; --card-borde: rgba(15,23,42,.07); --sombra: 0 1px 2px rgba(15,23,42,.04), 0 8px 24px -12px rgba(15,23,42,.12);
  --sombra-hover: 0 2px 4px rgba(15,23,42,.05), 0 18px 36px -16px rgba(29,78,216,.35); --suave: #64748b;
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
[class*="st-key-kpis"] [data-testid="stMetric"] {
  background: var(--card); border: 1px solid var(--card-borde); border-radius: 1.1rem; box-shadow: var(--sombra);
  position: relative; overflow: hidden; padding: 1.1rem 1.2rem .4rem; transition: transform .2s ease, box-shadow .2s ease;
}
[class*="st-key-kpis"] [data-testid="stMetric"]::before {
  content: ""; position: absolute; inset: 0 0 auto 0; height: 4px; background: var(--acento, var(--c1));
}
[class*="st-key-kpis"] [data-testid="stColumn"]:nth-child(4n+1) { --acento: var(--c1); }
[class*="st-key-kpis"] [data-testid="stColumn"]:nth-child(4n+2) { --acento: var(--c2); }
[class*="st-key-kpis"] [data-testid="stColumn"]:nth-child(4n+3) { --acento: var(--c3); }
[class*="st-key-kpis"] [data-testid="stColumn"]:nth-child(4n+4) { --acento: var(--c4); }
.st-key-kpis_comparar [data-testid="stColumn"]:nth-child(n) { --acento: var(--c1); }  /* acá el amarillo es "B" */
[class*="st-key-kpis"] [data-testid="stMetric"]:hover, .st-key-top [data-testid="stMetric"]:hover { transform: translateY(-3px); box-shadow: var(--sombra-hover); }
[data-testid="stMetricLabel"] p { font-weight: 600; letter-spacing: .01em; }
[data-testid="stMetricValue"] { font-family: "Plus Jakarta Sans", Inter, sans-serif; font-weight: 800; letter-spacing: -.02em; }

/* Las 4 tarjetas de arriba: degradés llenos con texto blanco */
.st-key-top [data-testid="stMetric"] {
  border: none; border-radius: 1.2rem; padding: 1.1rem 1.3rem; color: #fff; transition: transform .2s ease, box-shadow .2s ease;
  box-shadow: 0 14px 30px -16px var(--t); position: relative; overflow: hidden;
  background: linear-gradient(135deg, var(--t), color-mix(in srgb, var(--t) 82%, white));
}
/* Dibujo decorativo de cada tarjeta */
.st-key-top [data-testid="stMetric"]::after { content: ""; position: absolute; right: .8rem; top: 50%; width: 4.2rem; height: 4.2rem;
  transform: translateY(-50%); background: var(--dibujo) center/contain no-repeat; opacity: .32; transition: transform .3s ease, opacity .3s ease; pointer-events: none; }
.st-key-top [data-testid="stMetric"] > * { position: relative; z-index: 1; }
.st-key-top [data-testid="stMetric"]:hover::after { transform: translateY(-50%) scale(1.12) rotate(-6deg); opacity: .5; }
.st-key-top [data-testid="stColumn"]:nth-child(1) [data-testid="stMetric"] { --t: var(--t1); --dibujo: var(--dibujo1); }
.st-key-top [data-testid="stColumn"]:nth-child(2) [data-testid="stMetric"] { --t: var(--t2); --dibujo: var(--dibujo2); }
.st-key-top [data-testid="stColumn"]:nth-child(3) [data-testid="stMetric"] { --t: var(--t3); --dibujo: var(--dibujo3); }
.st-key-top [data-testid="stColumn"]:nth-child(4) [data-testid="stMetric"] { --t: var(--t4); --dibujo: var(--dibujo4); }
.st-key-top [data-testid="stMetric"] * { color: #fff !important; }
.st-key-top [data-testid="stColumn"]:nth-child(3) [data-testid="stMetric"] * { color: #422006 !important; }
.st-key-top [data-testid="stMetricLabel"] p { opacity: .9; text-transform: uppercase; font-size: .78rem; letter-spacing: .08em; }
.st-key-top [data-testid="stMetricValue"] { font-size: 2rem; }
.st-key-top [data-testid="stMetricDelta"] { background: rgba(255,255,255,.2) !important; }
.st-key-top [data-testid="stMetricDelta"] svg { fill: #fff; }

/* Los números nunca se cortan: si no entran, bajan de renglón, y con poco ancho las tarjetas van de a dos.
   Se mide el ancho del tablero y no el de la ventana, porque la barra lateral abierta le saca lugar. */
[data-testid="stMetricValue"], [data-testid="stMetricValue"] *, [data-testid="stMetricLabel"] p {
  white-space: normal !important; overflow: visible !important; text-overflow: clip !important; overflow-wrap: break-word; }
[data-testid="stMetricValue"] { line-height: 1.2; }
.st-key-top, [class*="st-key-kpis"] { container-type: inline-size; }
@container (max-width: 900px) {
  [data-testid="stHorizontalBlock"] { flex-wrap: wrap; }
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] { flex: 1 1 calc(50% - 1rem); min-width: calc(50% - 1rem); }
}
@container (max-width: 380px) {
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] { flex-basis: 100%; min-width: 100%; }
}

/* Menú: las pestañas son tarjetas con un dibujo, un título y una ayuda corta */
.stTabs [role="tablist"] { gap: .5rem; padding: .5rem .25rem 1rem; border-bottom: none; width: 100%; overflow-x: auto; }
.stTabs [role="tablist"]::after, .stTabs [role="tablist"]::before { display: none; }
.stTabs [data-testid="stTab"] { flex: 1 0 6.4rem; height: auto; padding: .85rem .3rem .75rem; border-radius: 1.1rem; display: flex; flex-direction: column;
  align-items: center; justify-content: center; gap: .1rem; background: var(--card); border: 1px solid var(--card-borde); box-shadow: var(--sombra);
  transition: transform .2s ease, box-shadow .2s ease, background .2s ease; }
.stTabs [data-testid="stTab"]::before { content: ""; width: 2.7rem; height: 2.7rem; margin-bottom: .35rem; background: var(--dibujo) center/contain no-repeat;
  transition: transform .3s cubic-bezier(.3,1.6,.5,1); }
.stTabs [data-testid="stTab"]::after { content: var(--ayuda); font-size: .74rem; color: var(--suave); line-height: 1.2; }
.stTabs [data-testid="stTab"] p { font-weight: 700; font-size: .95rem; }
.stTabs [data-testid="stTab"]:hover { transform: translateY(-4px); box-shadow: 0 16px 30px -14px var(--tab); border-color: var(--tab); }
.stTabs [data-testid="stTab"]:hover::before { transform: scale(1.18) rotate(-6deg); }
.stTabs [data-testid="stTab"][aria-selected="true"] { background: color-mix(in srgb, var(--tab) 13%, var(--card)); border: 2px solid var(--tab);
  box-shadow: 0 14px 28px -16px var(--tab); }
.stTabs [data-testid="stTab"][aria-selected="true"]::before { transform: scale(1.12); }
.stTabs [data-testid="stTab"] p { color: var(--titulo) !important; }
.stTabs .react-aria-SelectionIndicator { display: none; }
.stTabs [role="tabpanel"] { padding-top: .4rem; }

/* Hallazgos: tarjetitas con borde de color a la izquierda */
[class*="st-key-hallazgo_"] { background: var(--card); border: 1px solid var(--card-borde); border-left: 4px solid var(--acento-h, var(--c1));
  border-radius: .9rem; padding: .8rem 1rem .95rem !important; box-shadow: var(--sombra); height: auto; min-height: 100%; }
.st-key-hallazgo_1 { --acento-h: var(--c2); } .st-key-hallazgo_2 { --acento-h: var(--c3); }
.st-key-hallazgo_3 { --acento-h: var(--c4); } .st-key-hallazgo_4 { --acento-h: var(--c5); }
[class*="st-key-hallazgo_"] p { margin: 0; line-height: 1.45; }
[class*="st-key-hallazgo_"] [data-testid="stMarkdownContainer"] { margin-bottom: 0; }  /* sin esto el texto toca el borde */

/* Botones primarios con degradé */
[data-testid="stBaseButton-primary"] { background: linear-gradient(135deg, var(--h1), var(--h2)); border: none;
  box-shadow: 0 10px 22px -10px rgba(59,130,246,.75); transition: transform .15s ease, box-shadow .15s ease, filter .15s ease; }
[data-testid="stBaseButton-primary"]:hover { transform: translateY(-1px); filter: brightness(1.06); box-shadow: 0 14px 28px -10px rgba(6,182,212,.6); }

/* Barra lateral */
[data-testid="stSidebar"] { border-right: 1px solid var(--card-borde); }
.marca { display: flex; align-items: center; gap: .7rem; margin: .2rem 0 1rem; }
.marca .logo { width: 2.5rem; height: 2.5rem; border-radius: .8rem; display: grid; place-items: center; font-size: 1.3rem;
  background: linear-gradient(135deg, var(--h1), var(--h3)); box-shadow: 0 8px 18px -8px rgba(59,130,246,.8); color: #fff; }
.marca .nombre { font-family: "Plus Jakarta Sans", sans-serif; font-weight: 800; font-size: 1.15rem; line-height: 1.1; }
.marca .sub { font-size: .78rem; color: var(--suave); }

/* Encabezados con degradé */
.hero { position: relative; overflow: hidden; border-radius: 1.4rem; padding: 2rem 2.3rem; color: #fff;
  background: linear-gradient(120deg, var(--h1) 0%, var(--h2) 50%, var(--h3) 100%); box-shadow: 0 24px 50px -24px rgba(29,78,216,.7); }
.hero::after { content: ""; position: absolute; width: 420px; height: 420px; right: -120px; top: -180px; border-radius: 50%;
  background: radial-gradient(circle, rgba(255,255,255,.22), transparent 65%); }
.hero::before { content: ""; position: absolute; width: 300px; height: 300px; left: 35%; bottom: -220px; border-radius: 50%;
  background: radial-gradient(circle, rgba(255,255,255,.12), transparent 65%); }
.hero h1 { color: #fff !important; margin: 0 0 .35rem; font-size: 2.4rem; line-height: 1.1; padding: 0; }
.hero p { color: rgba(255,255,255,.88); margin: 0; font-size: 1.05rem; max-width: 48rem; }
.hero .chip { display: inline-flex; align-items: center; gap: .35rem; background: rgba(255,255,255,.16); border: 1px solid rgba(255,255,255,.28);
  padding: .25rem .75rem; border-radius: 999px; font-size: .8rem; margin: 0 .35rem .8rem 0; backdrop-filter: blur(6px); }
.hero .fila { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-end; gap: 1rem; position: relative; z-index: 1; }

.hero .textos { flex: 1 1 22rem; }
.hero .portada { width: clamp(180px, 26vw, 300px); height: auto; margin: -.6rem 0; }
.hero.grande .portada { width: clamp(240px, 34vw, 420px); }
.hero .logo-propio { max-height: 3.4rem; max-width: 12rem; background: #fff; border-radius: .8rem; padding: .4rem .6rem; margin-bottom: .8rem; display: block; }

/* Pasos de la bienvenida */
.paso { background: var(--card); border: 1px solid var(--card-borde); border-radius: 1.2rem; padding: 1.4rem; box-shadow: var(--sombra);
  height: 100%; transition: transform .2s ease, box-shadow .2s ease; }
.paso:hover { transform: translateY(-4px); box-shadow: var(--sombra-hover); }
.paso img { width: 3.8rem; height: 3.8rem; margin-bottom: .7rem; }
.paso h3 { margin: 0 0 .35rem; font-size: 1.2rem; padding: 0; }
.paso p { margin: 0; color: var(--suave); font-size: .93rem; line-height: 1.5; }

/* Podio */
.podio { display: flex; justify-content: center; align-items: flex-end; gap: .7rem; margin: .4rem 0 1rem; }
.podio .escalon { flex: 1 1 0; max-width: 10rem; min-width: 0; text-align: center; }
.podio .medalla { font-size: 1.5rem; line-height: 1.2; }
.avatar { display: inline-grid; place-items: center; border-radius: 50%; font-weight: 800; width: 3.1rem; height: 3.1rem; font-size: 1.05rem;
  border: 3px solid var(--card); box-shadow: 0 6px 16px -6px rgba(15,23,42,.45); }
.podio .p1 .avatar { width: 4rem; height: 4rem; font-size: 1.35rem; }
.podio .quien { font-weight: 700; margin-top: .3rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.podio .cuanto { font-weight: 800; font-size: 1.05rem; }
.podio .base { border-radius: .8rem .8rem 0 0; margin-top: .45rem; font-weight: 800; font-size: 1.5rem; display: grid; place-items: center; }
.podio .p1 .base { height: 6rem; font-size: 2.1rem; } .podio .p2 .base { height: 4.3rem; } .podio .p3 .base { height: 3.1rem; }
.var { font-size: .78rem; font-weight: 700; white-space: nowrap; } .var.sube { color: var(--sube); } .var.baja { color: var(--baja); }
.puesto { display: flex; align-items: center; gap: .7rem; padding: .35rem .2rem; border-top: 1px solid var(--card-borde); }
.puesto .n { width: 1.2rem; font-weight: 800; color: var(--suave); text-align: right; }
.puesto .avatar { width: 2.1rem; height: 2.1rem; font-size: .78rem; border-width: 2px; flex: none; }
.puesto .quien { flex: 0 1 7rem; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.puesto .cuanto { font-weight: 700; white-space: nowrap; } .puesto .var { width: 3.6rem; text-align: right; }
.pista { display: block; flex: 1; height: .55rem; border-radius: 99px; background: rgba(128,128,128,.16); overflow: hidden; }
.pista span { display: block; height: 100%; border-radius: 99px; background: var(--c); }

/* Vitrina */
[class*="st-key-vitrina_"] { border: 1px solid var(--card-borde); border-radius: 1.1rem; padding: 0 0 .8rem !important; overflow: hidden; background: var(--card);
  box-shadow: var(--sombra); transition: transform .2s ease, box-shadow .2s ease; }
[class*="st-key-vitrina_"]:hover { transform: translateY(-5px); box-shadow: var(--sombra-hover); }
[class*="st-key-vitrina_"] .stButton { padding: 0 .9rem; }
.producto .foto { height: 8rem; display: grid; place-items: center; overflow: hidden;
  background: radial-gradient(circle at 50% 35%, color-mix(in srgb, var(--c) 14%, var(--card)), color-mix(in srgb, var(--c) 34%, var(--card))); }
.producto .foto img { max-height: 6rem; max-width: 86%; object-fit: contain; filter: drop-shadow(0 8px 10px rgba(15,23,42,.22)); transition: transform .3s cubic-bezier(.3,1.6,.5,1); }
[class*="st-key-vitrina_"]:hover .foto img { transform: scale(1.13) rotate(-3deg); }
.producto .nombre { font-weight: 700; padding: .75rem .9rem 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.producto .valor { font-weight: 800; font-size: 1.5rem; padding: 0 .9rem .35rem; letter-spacing: -.02em; }
.producto .pista { margin: 0 .9rem; } .producto .detalle { padding: .4rem .9rem 0; font-size: .8rem; color: var(--suave); }

@media (max-width: 640px) { .hero { padding: 1.4rem 1.3rem; } .hero h1 { font-size: 1.8rem; } .puesto .pista { display: none; } .puesto .quien { flex: 1; } }
@media (prefers-reduced-motion: reduce) { * { transition: none !important; } }
</style>
"""

_OSCURO = """--card: #121933; --card-borde: rgba(148,163,184,.14); --sombra: 0 1px 2px rgba(0,0,0,.3), 0 10px 30px -12px rgba(0,0,0,.6);
  --sombra-hover: 0 2px 4px rgba(0,0,0,.3), 0 18px 40px -14px rgba(59,130,246,.45); --suave: #94a3b8; --titulo: #e2e8f0; --sube: #4ade80; --baja: #fca5a5;"""


def _variables() -> str:
    """Las variables CSS que dependen de la paleta y del tema (claro u oscuro) elegidos."""
    paleta = paletas.activa()
    partes = [f"--c{i}: {c};" for i, c in enumerate(paleta["colores"], 1)]
    partes += [f"--h{i}: {c};" for i, c in enumerate(paleta["hero"], 1)]
    partes += [f"--t{i}: {c};" for i, c in enumerate(paleta["tarjetas"], 1)]
    partes += [f"--dibujo{i}: url({ilustraciones.uri(svg)});" for i, svg in enumerate(ilustraciones.TARJETA.values(), 1)]
    css = f":root {{ --titulo: #0f172a; --sube: #15803d; --baja: #b91c1c; {' '.join(partes)} }}"
    oscuro = paletas.es_oscuro()
    if oscuro is None:  # todavía no sabemos el tema de Streamlit: seguimos el del sistema
        css += f"@media (prefers-color-scheme: dark) {{ :root {{ {_OSCURO} }} }}"
    elif oscuro:
        css += f":root {{ {_OSCURO} }}"
    for i, (nombre, ayuda) in enumerate(MENU, 1):
        css += (f'.stTabs [data-testid="stTab"]:nth-of-type({i}) {{ --dibujo: url({ilustraciones.uri(ilustraciones.MENU[nombre])}); '
                f'--ayuda: "{ayuda}"; --tab: var(--c{i}); }}')
    return f"<style>{css}</style>"


# Streamlit declara todas las páginas en inglés. Por eso Chrome ofrecía traducir la app y cambiaba hasta los
# nombres de las columnas ("importe" pasaba a "importar"). Online la app vive dentro de otra página: se avisa en las dos.
_IDIOMA = """
<script>
for (const ventana of [window, window.parent]) {
  try {
    const pagina = ventana.document;
    pagina.documentElement.lang = "es";
    pagina.documentElement.translate = false;
    if (!pagina.querySelector('meta[name="google"][content="notranslate"]')) {
      const aviso = pagina.createElement("meta");
      aviso.name = "google";
      aviso.content = "notranslate";
      pagina.head.append(aviso);
    }
  } catch (error) { /* la página de afuera es de otro sitio y no se deja tocar */ }
}
</script>
"""


def aplicar():
    st.html(_CSS)
    st.html(_IDIOMA, unsafe_allow_javascript=True)  # texto fijo: nunca lleva datos del archivo
    st.html(_variables())


def marca():
    st.html('<div class="marca"><div class="logo">📊</div><div><div class="nombre">CSV Dashboard</div>'
            '<div class="sub">Tus datos, en un tablero</div></div></div>')


def _portada() -> str:
    return f'<img class="portada" src="{ilustraciones.uri(ilustraciones.portada())}" alt="">'


def encabezado(nombre_archivo: str, chips: list[str], titulo: str = "Dashboard", logo: str | None = None):
    """Banner con degradé arriba del tablero. `chips` son textos cortos (se escapan); `logo`, una dirección data:."""
    chips_html = "".join(f'<span class="chip">{escape(c)}</span>' for c in chips)
    logo_html = f'<img class="logo-propio" src="{escape(logo, quote=True)}" alt="Logo">' if logo else ""
    st.html(f"""
    <div class="hero"><div class="fila" style="align-items:center">
      <div class="textos">{logo_html}<span class="chip">📄 {escape(nombre_archivo)}</span>
           <h1>{escape(titulo)}</h1>
           <p style="margin-bottom:.9rem">Todo se calcula solo a partir de tu archivo. Usá los filtros de la izquierda para enfocarte.</p>
           {chips_html}</div>
      {_portada()}
    </div></div>""")


def bienvenida():
    st.html(f"""
    <div class="hero grande" style="padding:2.4rem 2.6rem">
      <div class="fila" style="align-items:center"><div class="textos">
        <span class="chip">✨ Streamlit · Pandas · Plotly</span>
        <h1 style="font-size:2.9rem">Convertí tu CSV en un tablero que vende</h1>
        <p>Subí un archivo y en segundos tenés metas, podio de vendedores, vitrina de productos, gráficos interactivos
           y hallazgos automáticos. Sin Power BI, sin DAX, sin configurar nada.</p>
      </div>{_portada()}</div>
    </div>""")


def paso(dibujo: str, titulo: str, texto: str):
    """Tarjeta de la bienvenida. `dibujo` es el nombre de un ícono del menú."""
    st.html(f'<div class="paso"><img src="{ilustraciones.uri(ilustraciones.MENU[dibujo])}" alt="">'
            f'<h3>{escape(titulo)}</h3><p>{escape(texto)}</p></div>')
