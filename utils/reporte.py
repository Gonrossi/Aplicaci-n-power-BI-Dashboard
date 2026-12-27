"""Reporte HTML interactivo: el dashboard en un solo archivo para mandar por mail o WhatsApp.

Equivale a "Exportar a PDF" o "Publicar en la Web" de Power BI, pero los gráficos siguen
siendo interactivos (zoom, hover) y se abre con cualquier navegador, sin instalar nada.
"""
import re
from datetime import datetime
from html import escape

import plotly.graph_objects as go
import plotly.io as pio
from plotly.offline import get_plotlyjs_version

from utils import marca

_NEGRITA = re.compile(r"\*\*(.+?)\*\*")
_CURSIVA = re.compile(r"\*(.+?)\*")
_ESCAPES = re.compile(r"\\(.)")
_MATERIAL = re.compile(r":material/([a-z_]+):")
# Los íconos de Streamlit (":material/...:") no existen fuera de la app: los cambiamos por emojis.
_EMOJIS = {"leaderboard": "🏆", "trending_up": "📈", "trending_down": "📉", "hub": "🔗", "pie_chart": "🥧",
           "calendar_month": "📅", "warning": "⚠️", "insights": "💡", "report": "⚠️"}


def _md_a_html(texto: str) -> str:
    """Convierte el poco Markdown que usan los hallazgos (**negrita** y escapes) a HTML seguro."""
    # Los caracteres escapados (\*) se protegen para que no se confundan con negrita o cursiva.
    texto = _ESCAPES.sub(lambda m: f"\x00{ord(m.group(1))}\x00", texto)
    texto = _CURSIVA.sub(r"<i>\1</i>", _NEGRITA.sub(r"<b>\1</b>", escape(texto)))
    return re.sub("\x00(\\d+)\x00", lambda m: escape(chr(int(m.group(1)))), texto)


def _icono(icono: str) -> str:
    return _MATERIAL.sub(lambda m: _EMOJIS.get(m.group(1), "💡"), icono)


_CSS = """
*{box-sizing:border-box} body{margin:0;font-family:Inter,system-ui,sans-serif;background:#f8fafc;color:#0f172a}
.envoltura{max-width:1200px;margin:0 auto;padding:28px 24px 48px}
.hero{border-radius:22px;padding:30px 34px;color:#fff;background:linear-gradient(120deg,#172e7c,#1d4ed8 50%,#2563eb);
  box-shadow:0 24px 50px -24px rgba(29,78,216,.7)}
.hero svg{width:44px;height:44px;margin-bottom:12px;border-radius:12px;box-shadow:0 0 0 2px rgba(255,255,255,.35)}
.hero h1{margin:0 0 6px;font-size:30px;font-weight:800;letter-spacing:-.02em} .hero p{margin:0;opacity:.9}
.chips{margin-top:14px;display:flex;flex-wrap:wrap;gap:8px}
.chip{background:rgba(255,255,255,.18);border:1px solid rgba(255,255,255,.25);padding:4px 12px;border-radius:999px;font-size:13px}
h2{font-size:18px;margin:30px 0 12px}
.kpis{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:14px}
.kpi{background:#fff;border-radius:16px;padding:16px 18px;border:1px solid rgba(15,23,42,.07);position:relative;overflow:hidden;
  box-shadow:0 8px 24px -12px rgba(15,23,42,.12)}
.kpi::before{content:"";position:absolute;inset:0 0 auto 0;height:4px;background:linear-gradient(90deg,#3b82f6,#0ea5e9)}
.kpi:nth-child(3n+2)::before{background:linear-gradient(90deg,#0ea5e9,#14b8a6)}
.kpi:nth-child(3n)::before{background:linear-gradient(90deg,#facc15,#eab308)}
.kpi .etiqueta{font-size:13px;color:#64748b;font-weight:600} .kpi .valor{font-size:28px;font-weight:800;margin-top:4px}
.kpi .delta{font-size:13px;margin-top:2px;color:#0f766e} .kpi .delta.baja{color:#b45309}
.hallazgos{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px}
.hallazgo{background:#fff;border-left:4px solid #facc15;border-radius:12px;padding:12px 14px;box-shadow:0 8px 24px -14px rgba(15,23,42,.18)}
.grafico{background:#fff;border-radius:18px;padding:16px 18px;margin-bottom:16px;border:1px solid rgba(15,23,42,.07);
  box-shadow:0 8px 24px -12px rgba(15,23,42,.12)} .grafico h3{margin:0 0 6px;font-size:16px}
footer{margin-top:26px;color:#64748b;font-size:12px;text-align:center}
"""


def generar_html(nombre: str, chips: list[str], kpis: list[tuple[str, str, str | None]],
                 hallazgos: list[tuple[str, str]], figuras: list[tuple[str, object]]) -> bytes:
    """Arma el HTML completo. Plotly se carga desde internet (CDN) para que el archivo pese poco."""
    partes = [f"<!DOCTYPE html><html lang='es'><head><meta charset='utf-8'>"
              f"<meta name='viewport' content='width=device-width, initial-scale=1'>"
              f"<title>Reporte · {escape(nombre)}</title>"
              f"<link href='https://fonts.googleapis.com/css2?family=Inter:wght@400;600;800&display=swap' rel='stylesheet'>"
              f"<script src='https://cdn.plot.ly/plotly-{get_plotlyjs_version()}.min.js' charset='utf-8'></script>"
              f"<style>{_CSS}</style></head><body><div class='envoltura'>",
              f"<div class='hero'>{marca.ICONO_SVG}<h1>Reporte de {escape(nombre)}</h1>"
              f"<p>Generado el {datetime.now():%d/%m/%Y a las %H:%M} con {marca.NOMBRE}</p><div class='chips'>"
              + "".join(f"<span class='chip'>{escape(c)}</span>" for c in chips) + "</div></div>"]
    if kpis:
        partes.append("<h2>Indicadores principales</h2><div class='kpis'>")
        for etiqueta, valor, delta in kpis:
            clase = "delta baja" if delta and delta.startswith("-") else "delta"
            partes.append(f"<div class='kpi'><div class='etiqueta'>{escape(etiqueta)}</div>"
                          f"<div class='valor'>{escape(valor)}</div>"
                          + (f"<div class='{clase}'>{escape(delta)}</div>" if delta else "") + "</div>")
        partes.append("</div>")
    if hallazgos:
        partes.append("<h2>Hallazgos principales</h2><div class='hallazgos'>")
        partes += [f"<div class='hallazgo'>{escape(_icono(icono))} {_md_a_html(frase)}</div>" for icono, frase in hallazgos]
        partes.append("</div>")
    if figuras:
        partes.append("<h2>Gráficos</h2>")
        for titulo, fig in figuras:
            fig = go.Figure(fig).update_layout(font_color="#475569")  # el reporte siempre va sobre fondo blanco
            cuerpo = pio.to_html(fig, full_html=False, include_plotlyjs=False,
                                 config={"displaylogo": False, "responsive": True})
            partes.append(f"<div class='grafico'><h3>{escape(titulo)}</h3>{cuerpo}</div>")
    partes.append("<footer>Los gráficos son interactivos: pasá el mouse para ver valores y arrastrá para hacer zoom.</footer>"
                  "</div></body></html>")
    return "".join(partes).encode("utf-8")
