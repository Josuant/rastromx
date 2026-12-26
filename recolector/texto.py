"""Limpieza común a todas las fuentes."""
import re
import unicodedata

MESES = {m: i + 1 for i, m in enumerate(
    "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split())}


def limpio(s):
    return re.sub(r"\s+", " ", (s or "").replace("\xa0", " ")).strip()


def llano(s):
    """Minúsculas, sin acentos ni signos: para comparar, nunca para mostrar."""
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def fecha_iso(s):
    """«8-Septiembre-2024» o «8 Septiembre 2024» → 2024-09-08. None si no es fecha válida."""
    m = re.search(r"(\d{1,2})[\s-]+([A-Za-zé]+)[\s-]+(\d{4})", s or "")
    if not m or m[2].lower() not in MESES:
        return None
    d, mes, a = int(m[1]), MESES[m[2].lower()], int(m[3])
    return f"{a}-{mes:02d}-{d:02d}" if 1 <= d <= 31 else None
