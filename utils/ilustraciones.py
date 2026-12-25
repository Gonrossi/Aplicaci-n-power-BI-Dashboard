"""Ilustraciones propias en SVG: portada, íconos del menú y dibujos para cada rubro.

Están escritas a mano como SVG, así que no dependen de otra web, pesan muy poco, se ven nítidas
en cualquier pantalla y no tienen problemas de licencia.
"""
import re
import unicodedata
from base64 import b64encode


def uri(svg: str) -> str:
    """Convierte un SVG en una dirección `data:` para usarlo en <img> o en CSS."""
    return "data:image/svg+xml;base64," + b64encode(svg.encode("utf-8")).decode("ascii")


def _svg(contenido: str, ancho: int = 64, alto: int = 64) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {ancho} {alto}" '
            f'width="{ancho}" height="{alto}">{contenido}</svg>')


# ---------------------------------------------------------------- Portada
# Las animaciones van adentro del SVG y se apagan si la persona pidió "menos movimiento" en su sistema.
_ANIMACION = """<style>
.b{transform-box:fill-box;transform-origin:bottom;animation:crecer .9s cubic-bezier(.2,.9,.3,1.2) both}
.b2{animation-delay:.12s}.b3{animation-delay:.24s}.b4{animation-delay:.36s}
.f{animation:flotar 4s ease-in-out infinite}.f2{animation-delay:-1.4s}.f3{animation-delay:-2.6s}
.l{stroke-dasharray:420;animation:trazo 1.6s .4s ease-out both}
@keyframes crecer{from{transform:scaleY(0)}to{transform:scaleY(1)}}
@keyframes flotar{0%,100%{transform:translateY(0)}50%{transform:translateY(-8px)}}
@keyframes trazo{from{stroke-dashoffset:420}to{stroke-dashoffset:0}}
@media (prefers-reduced-motion:reduce){*{animation:none!important}}
</style>"""


def portada() -> str:
    """Escena de ventas: tablero con barras que crecen, bolsa de compras, monedas y una meta cumplida."""
    return _svg(_ANIMACION + """
<ellipse cx="210" cy="276" rx="180" ry="14" fill="#0f172a" opacity=".22"/>
<rect x="60" y="34" width="270" height="196" rx="18" fill="#fff"/>
<rect x="60" y="34" width="270" height="34" rx="18" fill="#e0e7ff"/><rect x="60" y="52" width="270" height="16" fill="#e0e7ff"/>
<circle cx="80" cy="51" r="5" fill="#f4633a"/><circle cx="96" cy="51" r="5" fill="#f2a600"/><circle cx="112" cy="51" r="5" fill="#0aa84f"/>
<path d="M82 206H308" stroke="#cbd5e1" stroke-width="2"/>
<rect class="b" x="94" y="160" width="32" height="46" rx="6" fill="#0aa5d6"/>
<rect class="b b2" x="142" y="136" width="32" height="70" rx="6" fill="#7c4ddb"/>
<rect class="b b3" x="190" y="146" width="32" height="60" rx="6" fill="#e2498a"/>
<rect class="b b4" x="238" y="108" width="32" height="98" rx="6" fill="#2563eb"/>
<path class="l" d="M88 146C120 128 140 112 164 116S214 122 236 98 276 82 296 82" fill="none" stroke="#f2a600" stroke-width="6" stroke-linecap="round"/>
<path d="M286 70l16 11-15 13" fill="none" stroke="#f2a600" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>
<rect x="180" y="230" width="30" height="26" fill="#cbd5e1"/><rect x="146" y="254" width="98" height="12" rx="6" fill="#e2e8f0"/>
<g class="f">
<path d="M300 172h82l9 96a8 8 0 0 1-8 9h-84a8 8 0 0 1-8-9z" fill="#f4633a"/><path d="M300 172h82l2 20h-86z" fill="#c2410c" opacity=".45"/>
<path d="M321 186v-22a20 20 0 0 1 40 0v22" fill="none" stroke="#fff" stroke-width="6" stroke-linecap="round"/>
<path d="M322 232l14 14 25-28" fill="none" stroke="#fff" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/></g>
<g class="f f2"><ellipse cx="44" cy="256" rx="30" ry="11" fill="#b45309"/><ellipse cx="44" cy="248" rx="30" ry="11" fill="#facc15"/>
<ellipse cx="44" cy="240" rx="30" ry="11" fill="#d97706"/><ellipse cx="44" cy="232" rx="30" ry="11" fill="#fde047"/>
<ellipse cx="44" cy="232" rx="19" ry="6" fill="none" stroke="#d97706" stroke-width="2.5"/></g>
<g class="f f3"><circle cx="366" cy="70" r="32" fill="#fff"/><circle cx="366" cy="70" r="24" fill="#e2498a"/><circle cx="366" cy="70" r="15" fill="#fff"/>
<circle cx="366" cy="70" r="7" fill="#e2498a"/><path d="M366 70l28-30m-9-1l9 1 1 9" stroke="#0f172a" stroke-width="4" fill="none" stroke-linecap="round" stroke-linejoin="round"/></g>
""", 420, 296)


# ---------------------------------------------------------------- Íconos del menú
MENU = {
    "Resumen": _svg('<rect x="6" y="8" width="52" height="48" rx="10" fill="#dbeafe"/><rect x="13" y="15" width="17" height="15" rx="4" fill="#2563eb"/>'
                    '<rect x="34" y="15" width="17" height="15" rx="4" fill="#f2a600"/><rect x="13" y="34" width="38" height="15" rx="4" fill="#0aa5d6"/>'
                    '<path d="M18 44l7-5 7 3 12-6" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>'),
    "Ventas": _svg('<path d="M13 20h38l4 32a5 5 0 0 1-5 6H14a5 5 0 0 1-5-6z" fill="#f4633a"/><path d="M13 20h38l1.3 10h-40.600z" fill="#c2410c" opacity=".5"/>'
                   '<path d="M22 27v-9a10 10 0 0 1 20 0v9" fill="none" stroke="#f2a600" stroke-width="4" stroke-linecap="round"/>'
                   '<path d="M22 43l7 7 13-14" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>'),
    "Análisis": _svg('<path d="M30 8a24 24 0 1 0 24 26H30z" fill="#7c4ddb"/><path d="M36 5a24 24 0 0 1 23 23H36z" fill="#f2a600"/>'
                     '<path d="M30 34L14 51A24 24 0 0 1 7 28z" fill="#e2498a"/>'),
    "Comparar": _svg('<path d="M32 12v40M20 54h24" stroke="#94a3b8" stroke-width="5" stroke-linecap="round"/><path d="M12 22l40-7" stroke="#64748b" stroke-width="5" stroke-linecap="round"/>'
                     '<path d="M3 38h20a10 10 0 0 1-20 0z" fill="#2563eb"/><path d="M41 31h20a10 10 0 0 1-20 0z" fill="#f2a600"/>'
                     '<path d="M13 22L4 38M13 22l9 16M51 15l-9 16M51 15l9 16" stroke="#94a3b8" stroke-width="2.5"/><circle cx="32" cy="12" r="5" fill="#e2498a"/>'),
    "Cruzar": _svg('<circle cx="24" cy="26" r="18" fill="#0aa5d6"/><circle cx="41" cy="39" r="18" fill="#e2498a" opacity=".88"/>'
                   '<path d="M24 34a18 18 0 0 1 17-13 18 18 0 0 1-18 23 18 18 0 0 1 1-10z" fill="#fff" opacity=".55"/>'),
    "Calidad": _svg('<path d="M32 5l23 8v17c0 15-10 24-23 29C19 54 9 45 9 30V13z" fill="#0aa84f"/><path d="M32 5l23 8v17c0 15-10 24-23 29z" fill="#0b7a3d" opacity=".55"/>'
                    '<path d="M21 32l8 8 15-17" fill="none" stroke="#fff" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>'),
    "Datos": _svg('<rect x="7" y="9" width="50" height="46" rx="8" fill="#ccfbf1"/><path d="M7 17a8 8 0 0 1 8-8h34a8 8 0 0 1 8 8v7H7z" fill="#00a88f"/>'
                  '<path d="M7 34h50M7 44h50M24 24v31M41 24v31" stroke="#00a88f" stroke-width="2.5" opacity=".6"/>'),
    "Exportar": _svg('<path d="M8 38h48v12a7 7 0 0 1-7 7H15a7 7 0 0 1-7-7z" fill="#2563eb"/><path d="M8 38h14l4 6h12l4-6h14v4H42l-4 6H26l-4-6H8z" fill="#1e3a8a" opacity=".5"/>'
                     '<path d="M32 6v26m-11-10l11 11 11-11" fill="none" stroke="#f2a600" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>'),
}

# ---------------------------------------------------------------- Dibujos para las tarjetas de arriba
TARJETA = {
    "total": _svg('<circle cx="26" cy="36" r="20" fill="#fff" opacity=".35"/><circle cx="38" cy="28" r="20" fill="#fff" opacity=".9"/>'
                  '<path d="M44 21c-2-3-11-4-11 1 0 6 12 3 12 9 0 5-10 5-13 1M38 14v28" fill="none" stroke="#2563eb" stroke-width="3.5" stroke-linecap="round"/>'),
    "ticket": _svg('<path d="M14 6h36v52l-6-5-6 5-6-5-6 5-6-5-6 5z" fill="#fff" opacity=".92"/><path d="M22 18h20M22 27h20M22 36h12" stroke="#0f766e" stroke-width="3.5" stroke-linecap="round"/>'),
    "operaciones": _svg('<path d="M6 10h8l7 30h27l7-22H18" fill="none" stroke="#422006" stroke-width="5" stroke-linecap="round" stroke-linejoin="round" opacity=".75"/>'
                        '<circle cx="25" cy="51" r="5" fill="#422006" opacity=".75"/><circle cx="44" cy="51" r="5" fill="#422006" opacity=".75"/>'),
    "lider": _svg('<path d="M18 8h28v16a14 14 0 0 1-28 0z" fill="#fff" opacity=".95"/><path d="M18 12H8c0 10 4 15 11 15M46 12h10c0 10-4 15-11 15" fill="none" stroke="#fff" stroke-width="4" opacity=".7"/>'
                  '<path d="M29 37h6v9h-6z" fill="#fff" opacity=".8"/><rect x="19" y="46" width="26" height="9" rx="3" fill="#fff" opacity=".95"/>'
                  '<path d="M32 13l2.6 5.3 5.8.8-4.2 4.1 1 5.8-5.2-2.7-5.2 2.7 1-5.8-4.2-4.1 5.8-.8z" fill="#f2a600"/>'),
}

# ---------------------------------------------------------------- Rubros
_RUBROS = {
    "electronica": '<rect x="12" y="14" width="40" height="28" rx="4" fill="#1e293b"/><rect x="15" y="17" width="34" height="22" rx="2" fill="#38bdf8"/>'
                   '<path d="M20 34l7-8 6 5 10-10" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>'
                   '<path d="M6 44h52l-4 7H10z" fill="#94a3b8"/>',
    "ropa": '<path d="M23 10L8 18l5 13 6-3v26h26V28l6 3 5-13-15-8c-2 6-16 6-18 0z" fill="#e2498a"/><path d="M23 10c2 6 16 6 18 0l-3-1c-2 4-10 4-12 0z" fill="#9d174d"/>'
            '<path d="M19 40h26v5H19z" fill="#fbcfe8"/>',
    "hogar": '<path d="M12 30v24h40V30L32 13z" fill="#fde68a"/><path d="M5 32L32 8l27 24" fill="none" stroke="#c2410c" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>'
             '<rect x="27" y="37" width="11" height="17" rx="2" fill="#92400e"/><rect x="17" y="35" width="7" height="7" rx="1.5" fill="#38bdf8"/><rect x="41" y="35" width="7" height="7" rx="1.5" fill="#38bdf8"/>',
    "alimentos": '<path d="M32 21c-6-6-21-4-21 12 0 13 9 23 15 23 3 0 4-2 6-2s3 2 6 2c6 0 15-10 15-23 0-16-15-18-21-12z" fill="#ef4444"/>'
                 '<path d="M32 21c0-6 2-10 6-13" fill="none" stroke="#78350f" stroke-width="4" stroke-linecap="round"/><path d="M36 13c3-6 10-7 14-5-2 6-9 8-14 5z" fill="#22a355"/>'
                 '<path d="M18 31c0-4 2-6 5-7" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" opacity=".7"/>',
    "bebidas": '<path d="M18 14h28l-4 42H22z" fill="#bae6fd"/><path d="M19.5 26h25L42 56H22z" fill="#f4633a"/><path d="M34 26l6-20h8" fill="none" stroke="#0aa84f" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>'
               '<circle cx="28" cy="38" r="2.5" fill="#fff" opacity=".7"/><circle cx="35" cy="46" r="2.5" fill="#fff" opacity=".7"/>',
    "deportes": '<circle cx="32" cy="32" r="24" fill="#f97316"/><path d="M32 8v48M8 32h48M15 15c10 9 10 25 0 34M49 15c-10 9-10 25 0 34" fill="none" stroke="#7c2d12" stroke-width="3"/>',
    "libros": '<path d="M32 16C24 10 14 10 7 12v38c8-2 17-1 25 5 8-6 17-7 25-5V12c-7-2-17-2-25 4z" fill="#7c4ddb"/><path d="M32 18c-7-5-14-5-20-4v31c7-1 14 0 20 5 6-5 13-6 20-5V14c-6-1-13-1-20 4z" fill="#fff"/>'
              '<path d="M32 18v32M17 23c4 0 7 1 10 3M17 31c4 0 7 1 10 3M47 23c-4 0-7 1-10 3M47 31c-4 0-7 1-10 3" fill="none" stroke="#7c4ddb" stroke-width="2.5" stroke-linecap="round"/>',
    "belleza": '<rect x="22" y="32" width="20" height="25" rx="3" fill="#1e293b"/><rect x="24" y="24" width="16" height="9" fill="#f2a600"/><path d="M26 24V13l12-6v17z" fill="#e11d48"/>',
    "salud": '<rect x="8" y="16" width="48" height="38" rx="7" fill="#fff" stroke="#e2e8f0" stroke-width="2"/><path d="M24 16v-4a4 4 0 0 1 4-4h8a4 4 0 0 1 4 4v4" fill="none" stroke="#94a3b8" stroke-width="4"/>'
             '<path d="M32 24v22M21 35h22" stroke="#ef4444" stroke-width="8" stroke-linecap="round"/>',
    "juguetes": '<rect x="9" y="26" width="46" height="30" rx="4" fill="#2563eb"/><rect x="6" y="18" width="52" height="12" rx="3" fill="#1d4ed8"/><path d="M27 18h10v38H27z" fill="#f2a600"/>'
                '<path d="M32 18c-4-11-18-11-15-3 1 3 8 3 15 3zm0 0c4-11 18-11 15-3-1 3-8 3-15 3z" fill="none" stroke="#f2a600" stroke-width="4"/>',
    "autos": '<path d="M8 36l7-16a6 6 0 0 1 6-4h22a6 6 0 0 1 6 4l7 16v12H8z" fill="#ef4444"/><path d="M17 33l4-10a3 3 0 0 1 3-2h16a3 3 0 0 1 3 2l4 10z" fill="#bae6fd"/>'
             '<circle cx="17" cy="41" r="3.5" fill="#fde047"/><circle cx="47" cy="41" r="3.5" fill="#fde047"/><rect x="11" y="47" width="10" height="9" rx="3" fill="#1e293b"/><rect x="43" y="47" width="10" height="9" rx="3" fill="#1e293b"/>',
    "herramientas": '<path d="M12 50L38 24l6 6-26 26a4 4 0 0 1-6-6z" fill="#f2a600"/><path d="M52 14l-8 8-5-1-1-5 8-8a14 14 0 0 0-18 17 14 14 0 0 0 11 9 14 14 0 0 0 13-20z" fill="#64748b"/>',
    "mascotas": '<ellipse cx="32" cy="42" rx="14" ry="12" fill="#b45309"/><ellipse cx="13" cy="30" rx="6" ry="8" fill="#b45309"/><ellipse cx="51" cy="30" rx="6" ry="8" fill="#b45309"/>'
                '<ellipse cx="24" cy="17" rx="6" ry="8" fill="#b45309"/><ellipse cx="40" cy="17" rx="6" ry="8" fill="#b45309"/>',
    "viajes": '<rect x="9" y="20" width="46" height="35" rx="6" fill="#0d9488"/><path d="M23 20v-6a5 5 0 0 1 5-5h8a5 5 0 0 1 5 5v6" fill="none" stroke="#0f766e" stroke-width="5"/>'
              '<path d="M19 20v35M45 20v35" stroke="#f2a600" stroke-width="4"/>',
    "servicios": '<rect x="7" y="20" width="50" height="34" rx="6" fill="#475569"/><path d="M24 20v-5a5 5 0 0 1 5-5h6a5 5 0 0 1 5 5v5" fill="none" stroke="#94a3b8" stroke-width="4"/>'
                 '<path d="M7 34h50" stroke="#94a3b8" stroke-width="3"/><rect x="27" y="30" width="10" height="9" rx="2" fill="#f2a600"/>',
    "lugar": '<path d="M32 5a20 20 0 0 1 20 20c0 14-20 34-20 34S12 39 12 25A20 20 0 0 1 32 5z" fill="#ef4444"/><circle cx="32" cy="25" r="8" fill="#fff"/>',
    "caja": '<path d="M32 7l25 12v27L32 58 7 46V19z" fill="#d97706"/><path d="M32 32L7 19l25-12 25 12z" fill="#fbbf24"/><path d="M32 32v26L7 46V19z" fill="#f59e0b"/><path d="M19 13l25 12v9l-6-3v-3L13 16z" fill="#fff" opacity=".65"/>',
}

# Raíces de palabras (sin acentos) que identifican cada rubro. Se compara desde el comienzo de cada palabra.
_PALABRAS = {
    "electronica": "electr tecno compu notebook laptop celular telef tablet audio tv informatic gadget phone",
    "ropa": "ropa indument vest calzad zapat remera camis pantal moda textil cloth apparel shoe fashion",
    "hogar": "hogar casa mueble deco cocina bazar jardin home furnit kitchen garden",
    "alimentos": "aliment comida fruta verdura almacen carne panader lacteo snack golos food grocer supermerc",
    "bebidas": "bebida vino cerveza gaseosa jugo cafe drink beverage",
    "deportes": "deport sport fitness gimnas futbol outdoor",
    "libros": "libro librer papel escolar educac curso book office stationery",
    "belleza": "belleza cosmet perfum maquill beauty",
    "salud": "salud farma medic health pharma higiene",
    "juguetes": "jugue regalo infantil bebe toy gift kids baby",
    "autos": "auto vehic moto repuesto car cars automotive",
    "herramientas": "herramient ferreter construc tool hardware",
    "mascotas": "mascota veterin pet pets animal",
    "viajes": "viaje turismo hotel travel",
    "servicios": "servicio service consult suscrip software",
}


def _normalizar(texto: str) -> list[str]:
    sin_acentos = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode().lower()
    return re.findall(r"[a-z]+", sin_acentos)


def rubro(texto: str) -> str | None:
    """'Electrónica' -> 'electronica'. None si ninguna palabra conocida coincide."""
    for palabra in _normalizar(texto):
        for nombre, raices in _PALABRAS.items():
            # Las raíces cortas (tv, pet, car) tienen que coincidir enteras, para no confundir "carta" con "car".
            if any(palabra == r or (len(r) > 3 and palabra.startswith(r)) for r in raices.split()):
                return nombre
    return None


def dibujo(nombre: str) -> str:
    """Dirección `data:` del dibujo de un rubro ('caja' si no existe)."""
    return uri(_svg(_RUBROS.get(nombre, _RUBROS["caja"])))
