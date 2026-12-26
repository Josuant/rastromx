"""Iniciativas que su autor ya había presentado casi con las mismas palabras.

Se comparan solo textos completos de la Gaceta, del mismo autor, con al menos 30 días entre una y otra y el
mismo título en lo esencial. Las que presenta el mismo día para varias leyes no cuentan.
"""
from collections import defaultdict
from datetime import date

from . import almacen
from .enlaces import sin_ajenas
from .fuentes.gaceta_textos import SITIO, leer_dia, partes
from .texto import llano

DIAS = 30
IGUAL = 0.9        # parte de los trozos de 9 palabras que debe estar en ambos textos
TITULO = 0.7       # palabras del título más corto que deben estar en el otro
MINIMO = 250       # palabras: menos es un texto incompleto
SIN_NOMBRE = ("Grupos", "Senadores", "Congreso", "Ejecutivo")      # no dicen quién la presentó, o no es una persona ni un grupo


def _palabras(t):
    return {w for w in llano(t).split() if len(w) > 4}


def _mismo_titulo(a, b):
    a, b = _palabras(a["titulo"]), _palabras(b["titulo"])
    return bool(a and b) and len(a & b) >= TITULO * min(len(a), len(b))


def _lejos(a, b):
    return (date.fromisoformat(b["fecha"]) - date.fromisoformat(a["fecha"])).days >= DIAS


def anteriores(datos):
    """{clave: clave de la vez anterior más reciente}."""
    autores = defaultdict(list)
    for r in sin_ajenas(datos, almacen.leer(datos / "iniciativas.jsonl")):
        if r["fecha"] and r["autor"] and not r["autor"].startswith(SIN_NOMBRE) and partes(r["gaceta_url"])[2]:
            autores[r["autor"]].append(r)
    # Los pares por comparar, sin leer todavía ningún texto
    pares = [(a, b) for l in autores.values() for b in l for a in l
             if a["gaceta_url"] != b["gaceta_url"] and _lejos(a, b) and _mismo_titulo(a, b)]
    usadas = {r["clave"]: r["gaceta_url"] for p in pares for r in p}
    dias, trozos = defaultdict(list), {}
    for k, u in usadas.items():
        dias[partes(u)[2]].append((k, u.replace(SITIO, "")))
    for dia, l in dias.items():
        textos = leer_dia(datos, dia)
        for k, u in l:
            w = llano(textos.get(u, "")).split()
            if len(w) >= MINIMO:
                trozos[k] = {hash(tuple(w[i:i + 9])) for i in range(len(w) - 8)}
    salida = {}
    for a, b in sorted(pares, key=lambda p: (p[0]["fecha"], p[0]["clave"])):         # la última que quede es la más reciente
        x, y = trozos.get(a["clave"]), trozos.get(b["clave"])
        if x and y and min(len(x), len(y)) >= IGUAL * max(len(x), len(y)) and len(x & y) >= IGUAL * max(len(x), len(y)):
            salida[b["clave"]] = a["clave"]
    return salida
