"""Iniciativas que proponen algo parecido a otra de la legislatura anterior (archivo.py).

Se compara la sinopsis oficial de una con la de la otra: qué tanto comparten sus palabras y sus pares de palabras, con
más peso para las menos comunes. Las dos deben nombrar en el título al menos una misma ley. No entran las que declaran días,
monedas u homenajes: entre ellas cambia solo el nombre. Tampoco basta con la fórmula: la palabra más rara de la sinopsis
más corta debe estar en la otra («expedir leyes en materia de extorsión» no es «… en materia de humanidades»). Es una pista para revisar, no dice que el texto sea igual.
"""
import re
from collections import Counter, defaultdict
from functools import lru_cache
from heapq import nlargest
from math import log, sqrt

from . import almacen, archivo, cruces, temas
from .repetidas import SIN_NOMBRE
from .texto import llano

IGUAL = 0.5         # de 0 a 1
MINIMO = 6          # palabras con contenido: una sinopsis más corta no alcanza para comparar
COMUN = 0.015       # lo que está en más de esta parte del archivo no sirve para buscar candidatas, solo para medir
CANDIDATAS = 40     # cuántas se miden completas
RAIZ = 6            # letras: «vulnerables» y «vulnerabilidad» cuentan como la misma palabra
VACIAS = set("a al con de del e el en es la las lo los o para por que se sin sus su un una uno y ya no como cuando esta este esto".split())
FORMULA = re.compile(r"(?:\w+(?:[aei]r)|\w+[aei]ra|denominacion(?:es)?|nombres?|referencias?|actual(?:es)?|ilicitamente|equivalente|un[oa]|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|trece|catorce|quince|\w+(?:enta|cientos)|veinte|mil|\d+)$")      # no dicen de qué trata


def _terminos(sinopsis):
    w = [x for x in llano(sinopsis).split() if x not in VACIAS]
    return Counter(w + [f"{a} {b}" for a, b in zip(w, w[1:])]) if len(w) >= MINIMO else {}


@lru_cache(maxsize=None)
def _homenaje(titulo, sinopsis):
    return "homenajes" in temas.clasifica(titulo, sinopsis)


def buscar(actuales, viejas, leyes, minimo=IGUAL):
    """{clave actual: (clave anterior, parecido)}, con la más parecida."""
    nombra = cruces.leyes_en_titulo(leyes)
    viejas = [(r, t, set(nombra(r["titulo"]))) for r in viejas if (t := _terminos(r["sinopsis"]))]
    en = Counter(k for _, t, _ in viejas for k in t)
    n = len(viejas)

    def vector(t):
        v = {k: (1 + log(c)) * log((n + 1) / (en[k] + 1)) for k, c in t.items()}
        largo = sqrt(sum(x * x for x in v.values())) or 1
        return {k: x / largo for k, x in v.items()}

    def mismo_asunto(a, b):
        a, b = sorted(([k for k in t if " " not in k] for t in (a, b)), key=len)
        conocidas = [k for k in a if en[k] > 1 and not FORMULA.match(k)]      # una que casi no aparece suele ser una errata
        return not conocidas or min(conocidas, key=lambda k: (en[k], k))[:RAIZ] in {k[:RAIZ] for k in b}

    vectores, donde = [], defaultdict(list)
    for i, (_, t, _) in enumerate(viejas):
        vectores.append(vector(t))
        for k in t:
            if en[k] <= max(COMUN * n, 5):
                donde[k].append(i)
    salida = {}
    for r in actuales:
        t, l = _terminos(r["sinopsis"]), set(nombra(r["titulo"]))
        if not t or not l:
            continue
        v, suma = vector(t), defaultdict(float)
        for k, x in v.items():
            for i in donde.get(k, ()):
                suma[i] += x * vectores[i][k]
        candidatas = [(s, i) for i, s in suma.items() if l & viejas[i][2] and viejas[i][0]["fecha"] < r["fecha"]]
        medidas = [(sum(x * vectores[i].get(k, 0) for k, x in v.items()), viejas[i][0]["fecha"], viejas[i][0]["clave"], i)
                   for _, i in nlargest(CANDIDATAS, candidatas)]
        for total, _, clave, i in sorted(medidas, reverse=True):
            a, ta, _ = viejas[i]
            if total < minimo:
                break
            if mismo_asunto(t, ta) and not _homenaje(a["titulo"], a["sinopsis"]) and not _homenaje(r["titulo"], r["sinopsis"]):
                salida[r["clave"]] = (clave, round(total, 3))
                break
    return salida


def armar(datos, registros, nombre):
    """{clave: la anterior}, con su resumen oficial completo para que quien lee compare."""
    viejas = {r["clave"]: r for r in archivo.leer(datos)}
    autor = {r["clave"]: r["autor"] for r in registros}
    pares = buscar(registros, viejas.values(), almacen.leer(datos / "leyes.jsonl"))
    salida = {}
    for clave, (anterior, _) in pares.items():
        a = viejas[anterior]
        salida[clave] = {"f": a["fecha"], "a": nombre(a["autor"]), "p": a["origen"], "s": a["estatus"], "t": a["titulo"],
                         "r": a["sinopsis"], "ga": a["gaceta_url"], "u": a["pdf_url"], "k": a["clave"]}
        # La misma persona o grupo. «Ejecutivo Federal» o «Grupos Parlamentarios» no dicen que sea la misma
        if not a["autor"].startswith(SIN_NOMBRE) and llano(a["autor"]) == llano(autor[clave]):
            salida[clave]["m"] = 1
    return salida
