"""De qué trata cada iniciativa, según las reglas de temas/temas.txt. Clasificación propia, no oficial.

Solo busca palabras en el título y el resumen oficiales: el porqué de cada tema siempre se puede señalar.
Cuando no hay suficientes, la iniciativa queda sin tema; no se adivina."""
import re
from functools import lru_cache
from pathlib import Path

from .texto import llano

REGLAS = Path(__file__).resolve().parent.parent / "temas" / "temas.txt"
MINIMO, TOPE = 2, 3          # puntos para tener el tema; cuántos temas como máximo


def patron(termino):
    """«escolar*» → palabra que empieza así; «a .. b» → con hasta seis palabras en medio; si no, exacta o plural."""
    partes = []
    for parte in re.split(r"\s*\.\.\s*", termino.strip()):
        abierta = parte.endswith("*")
        w = llano(parte.rstrip("*"))
        if not w:
            raise ValueError(f"término vacío en temas.txt: «{termino}»")
        partes.append(w + ("[a-z0-9]*" if abierta else "(?:s|es)?"))
    return r" (?:[a-z0-9]+ ){0,6}?".join(partes)


def busca(terminos):
    return re.compile(r"(?<![a-z0-9])(?:" + "|".join(patron(t) for t in terminos) + r")(?![a-z0-9])") if terminos else None


def leer(ruta=REGLAS):
    """[{clave, nombre, leyes, palabras, peso}] en el orden del archivo, que también resuelve los empates."""
    temas = []
    for n, linea in enumerate(ruta.read_text(encoding="utf-8").splitlines(), 1):
        linea = linea.strip()
        if not linea or linea.startswith("#"):
            continue
        m = re.fullmatch(r"\[([a-z-]+)\]\s+(.+)", linea)
        if m:
            temas.append({"clave": m[1], "nombre": m[2], "leyes": [], "palabras": [], "peso": 1.0})
            continue
        campo, _, valor = linea.partition(":")
        if not temas or campo not in ("leyes", "palabras", "peso") or not valor.strip():
            raise ValueError(f"temas.txt, renglón {n}: no se entiende «{linea}»")
        temas[-1][campo] = float(valor) if campo == "peso" else [t for t in valor.split(";") if t.strip()]
    if len({t["clave"] for t in temas}) != len(temas):
        raise ValueError("temas.txt: hay una clave repetida")
    return [{**t, "leyes": busca(t["leyes"]), "palabras": busca(t["palabras"])} for t in temas]


@lru_cache(None)
def reglas():
    return leer()


def clasifica(titulo, resumen, temas=None):
    """Claves de sus temas, del más claro al menos claro. Vacía si no alcanza para decirlo."""
    t, s = llano(titulo), llano(resumen)
    puntos = []
    for i, x in enumerate(temas or reglas()):
        def halla(p, texto):
            return len(set(p.findall(texto))) if p else 0
        n = x["peso"] * (3 * min(halla(x["leyes"], t), 1) + 2 * min(halla(x["palabras"], t), 2) + min(halla(x["palabras"], s), 3))
        if n >= MINIMO:
            puntos.append((-n, i, x["clave"]))
    puntos.sort()
    return [k for n, _, k in puntos[:TOPE] if n <= puntos[0][0] / 2]
