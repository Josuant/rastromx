"""Grandes cambios con votos divididos: qué votaciones entran, con una regla fija que no elige nadie.

Entra la votación en lo general de un cambio a la Constitución, una ley nueva o el paquete de ingresos y
presupuesto, si al menos 1 de cada 5 votos (a favor o en contra) fue contrario al resultado.
El tipo es el que da el SITL al dictamen; el título solo decide si la votación no tiene dictamen ligado.
El nombre corto sale del título oficial, sin palabras nuevas.
"""
import re

from .texto import llano

TIPOS = CONSTITUCION, LEY, DINERO = 0, 1, 2
MINIMO = 5  # uno de cada cinco
PAQUETE = re.compile(r"(presupuesto de egresos|ley de ingresos) de la federacion para el ejercicio")
A_LA_CONSTITUCION = re.compile(r"^(minuta )?(con )?(proyecto de )?(decreto )?(por el )?que (se )?(reforma|adiciona|deroga)\w*,?(?:(?!\bley(es)?\b|\bcodigos?\b).)*?constitucion politica")
LEY_NUEVA = re.compile(r"\bexpiden? (la|el|las) (ley|codigo)")


def tipo(titulo, oficial=""):
    t = llano(titulo)
    if PAQUETE.search(t):
        return DINERO
    if oficial:
        return {"Modificaciones Constitucionales": CONSTITUCION, "Nueva Ley": LEY}.get(oficial)
    return CONSTITUCION if A_LA_CONSTITUCION.search(t) else LEY if LEY_NUEVA.search(t) else None


def dividida(favor, contra):
    return min(favor, contra) * MINIMO >= favor + contra > 0


def corto(titulo, de):
    a = titulo.strip(" .")
    if de == DINERO:
        anio = re.findall(r"20\d\d", a)
        return ("Presupuesto de Egresos" if "presupuesto de egresos" in llano(a) else "Ley de Ingresos") + (f" {anio[-1]}" if anio else "")
    if de == LEY:
        m = re.search(r"expiden? (?:la |el )((?:Ley|Código) .+?)(?=;|,? y se |$)", a, re.I)
        return m[1] + (" y otras" if re.match(r"; (la|el) (Ley|Código)", a[m.end():], re.I) else "") if m else a
    m = re.search(r"en materia (de )?(.+)$", a, re.I)
    if m:
        return m[2][:1].upper() + m[2][1:] if m[1] else "Materia " + m[2]
    n = re.findall(r"(?:art[ií]culos?|;) (\d+)", a.split("onstitución")[0], re.I) if re.search("onstitución", a) else re.findall(r"art[ií]culo (\d+)", a, re.I)
    n = list(dict.fromkeys(n))
    if not n:
        return a
    return f"Artículo {n[0]} de la Constitución" if len(n) == 1 else f"Artículos {', '.join(n[:-1])} y {n[-1]} de la Constitución"


def marca(titulo, etapa, favor, contra, oficial=""):
    """[tipo, nombre corto], o None si la votación no entra."""
    if "general" not in llano(etapa) or not dividida(favor, contra):
        return None
    de = tipo(titulo, oficial)
    return None if de is None else [de, corto(titulo, de)]
