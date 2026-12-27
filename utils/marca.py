"""La marca de la app: nombre, lema y logo en un solo lugar.

Si algún día cambia el nombre, se cambia acá y en los archivos de `marca/`. La guía de uso está en `marca/README.md`.
No confundir con "Tu marca" de la barra lateral, que es el título y el logo de quien usa la app.
"""
from pathlib import Path

NOMBRE = "Vistazo"
LEMA = "Tus datos, de un vistazo"

_CARPETA = Path(__file__).parent.parent / "marca"
ICONO_PNG = str(_CARPETA / "icono.png")  # el ícono de la pestaña del navegador
ICONO_SVG = (_CARPETA / "icono.svg").read_text(encoding="utf-8")


def logo(oscuro: bool | None) -> str:
    """La versión del logo que se lee bien en el tema actual."""
    return str(_CARPETA / ("logo-oscuro.svg" if oscuro else "logo.svg"))
