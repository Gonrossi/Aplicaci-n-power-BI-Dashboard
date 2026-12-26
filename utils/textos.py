"""Ayudas de texto que comparten varias partes de la app."""
import unicodedata


def normalizar(texto) -> str:
    """Sin acentos, sin mayúsculas y sin espacios de más: '  Electrónica ' -> 'electronica'."""
    sin_acentos = unicodedata.normalize("NFKD", str(texto))
    return " ".join("".join(c for c in sin_acentos if not unicodedata.combining(c)).casefold().split())
