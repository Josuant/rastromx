"""Datos para «Relacionadas por significado»: lo que el navegador necesita para comparar temas.

Dos archivos fijos y uno que cambia cada día, todos en significado/:
  palabras.txt / palabras.bin  una dirección de 128 números por palabra (ver palabras.py). Fijos.
  coloquial.txt                habla común = términos de las iniciativas. Se edita a mano.
  iniciativas.bin              por iniciativa: su dirección y sus palabras con cuántas veces salen.
No se escribe ni se resume nada: solo se cuentan palabras del título, el resumen y el texto oficiales.
buscar.js hace las mismas cuentas con la búsqueda; raiz, palabras y huella deben coincidir."""
import re
import struct
from collections import Counter
from functools import lru_cache
from math import log, sqrt
from pathlib import Path

from .fuentes import gaceta_textos
from .texto import llano

CARPETA = Path(__file__).resolve().parent.parent / "significado"
DIM = 128
LARGO = 1500       # palabras del texto completo que se leen
DISTINTIVAS = 20   # cuántas de ellas se guardan
VACIAS = set("a al ante con contra de del desde el ella en entre es la las lo los me mi mis no o para pero por que se si sin "
             "sobre su sus un una y ya le les ha han hay como mas muy este esta esto ser son fue nos".split())
PALABRA = re.compile(r"[a-záéíóúüñ]+")


@lru_cache(None)
def raiz(w):
    if len(w) > 4 and re.search(r"[^aeiou]es$", w):
        w = w[:-2]
    elif len(w) > 3 and w.endswith("s"):
        w = w[:-1]
    return w[:-1] if len(w) > 4 and w[-1] in "aoe" else w


def palabras(t):
    return [raiz(w) for w in llano(t).split() if w not in VACIAS and not w.isdigit() and len(w) > 1]


@lru_cache(None)
def huella(w):
    """Número de 24 bits que identifica una palabra (FNV-1a)."""
    h = 2166136261
    for b in w.encode():
        h = (h ^ b) * 16777619 & 0xFFFFFFFF
    return h & 0xFFFFFF


@lru_cache(None)
def abrir_tabla():
    lista = (CARPETA / "palabras.txt").read_text(encoding="utf-8").split("\n")
    return {w: i for i, w in enumerate(lista)}, (CARPETA / "palabras.bin").read_bytes()


@lru_cache(None)
def de_palabra(w):
    """Los 128 números de una palabra, o None si no está en la tabla."""
    lista, b = abrir_tabla()
    i, m = lista.get(w), DIM // 2
    if i is None:
        return None
    peso, = struct.unpack_from("<H", b, 2 * i)
    k = 2 * len(lista) + i * m
    return [v * peso for x in b[k:k + m] for v in ((x & 15) - 8, (x >> 4) - 8)]


def direccion(texto):
    s = [0.0] * DIM
    for w, veces in Counter(PALABRA.findall(texto.lower())).items():
        v = de_palabra(w)
        if v:
            k = min(veces, 2)
            s = [a + k * b for a, b in zip(s, v)]
    largo = sqrt(sum(x * x for x in s)) or 1
    return struct.pack(f"{DIM}b", *(round(127 * x / largo) for x in s))


def armar(datos, registros):
    """bytes de iniciativas.bin, en el orden en que llegan los registros."""
    textos = dict(gaceta_textos.de_iniciativas(datos))
    propias = [r["titulo"] + ". " + (r.get("sinopsis") or "") for r in registros]
    cuerpo = [palabras(" ".join(textos.get(r["clave"], "").split()[:LARGO])) for r in registros]
    en = Counter(w for c in cuerpo for w in set(c))
    salida = []
    for p, c in zip(propias, cuerpo):
        cuenta = Counter(palabras(p))
        peso = {w: k * log(len(registros) / en[w]) for w, k in Counter(c).items() if k > 1 and en[w] > 3 and len(w) > 3}
        cuenta.update(sorted(peso, key=lambda w: (-peso[w], w))[:DISTINTIVAS])
        lista = sorted(cuenta.items(), key=lambda x: (-x[1], x[0]))[:255]
        salida.append(direccion(p) + bytes([len(lista)]) + b"".join(
            huella(w).to_bytes(3, "little") + bytes([min(k, 255)]) for w, k in lista))
    return b"".join(salida)
