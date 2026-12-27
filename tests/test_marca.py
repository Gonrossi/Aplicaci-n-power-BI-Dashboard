"""Pruebas de la marca: que los archivos existan y que el nombre llegue al reporte."""
from pathlib import Path

from utils import marca
from utils.reporte import generar_html


def test_los_archivos_de_la_marca_existen():
    for archivo in (marca.ICONO_PNG, marca.logo(True), marca.logo(False), marca.logo(None)):
        assert Path(archivo).is_file()


def test_el_reporte_lleva_la_marca():
    html = generar_html("ventas.csv", [], [], [], []).decode("utf-8")
    assert f"con {marca.NOMBRE}" in html and marca.ICONO_SVG in html
