"""Quiénes firman cada iniciativa según el índice de la Gaceta.

El SITL registra a una sola persona, o al grupo, aunque firmen varias. Aquí solo cuentan las personas que el índice
nombra con sus dos apellidos y al menos un nombre: «y diputados del grupo» no dice quiénes, así que siempre puede haber más.
"""
import re

from .texto import llano

# Sin espacios, porque el PDF parte palabras («a car go de la dipu tada»). Lo anterior a esto es el título
FIRMA = re.compile(r"(?:acargode|suscrit[ao]s?por|presentad[ao]s?por|enviad[ao]s?por|remitid[ao]s?por|recibid[ao]s?de)"
                   r"(?:l|la|las|los|el)?(?=diputad|legislador|integrante|coordinador|grupo)")
GRUPO = re.compile(r"Grupos? Parlamentarios?")
SUELTAS = {"de", "del", "la", "las", "los", "y"}


def _formas(nombre):
    """Cómo puede venir en la Gaceta «Apellido Apellido Nombre Nombre»: (completo, con uno de sus nombres).
    No se sabe dónde acaban los apellidos, así que se prueba cada corte."""
    p = llano(nombre).split()
    completas, cortas = set(), set()
    for i in range(2, len(p)):
        apellidos, nombres = p[:i], p[i:]
        if len([w for w in apellidos if w not in SUELTAS]) < 2 or apellidos[-1] in SUELTAS or nombres[0] in SUELTAS:
            continue
        completas.add("".join(nombres + apellidos))
        cortas |= {" ".join([n, *apellidos]) for n in nombres if len(n) > 2 and n not in SUELTAS}
    return completas, cortas


def buscador(nombres):
    """Función que da los nombres (tal como se recibieron) que aparecen firmando en un renglón de la Gaceta."""
    completas, cortas = {}, {}
    for n in nombres:
        for destino, formas in zip((completas, cortas), _formas(n)):
            for f in formas:
                destino.setdefault(f, set()).add(n)
    # Si dos personas pueden llamarse así, no se adivina
    completas, cortas = ({f: min(q) for f, q in d.items() if len(q) == 1} for d in (completas, cortas))
    largos = sorted({len(f.split()) for f in cortas})

    def firman(renglon):
        t = llano(renglon)
        junto = t.replace(" ", "")
        m = FIRMA.search(junto)
        if not m:
            return set()
        junto = junto[m.end():]
        sale = {n for f, n in completas.items() if f in junto}
        w = t.split()
        while w and len("".join(w)) > len(junto):       # las mismas letras, ahora por palabras
            w.pop(0)
        sale |= {cortas[f] for i in range(len(w)) for k in largos if (f := " ".join(w[i:i + k])) in cortas}
        return sale
    return firman


def conjuntas(personas, filas, gaceta):
    """{nombre: posiciones en `filas`} de las iniciativas que firma y que el SITL tiene a nombre de alguien más.

    Si el renglón de la Gaceta no nombra también a quien el SITL registra, no se cuenta: puede ser otra iniciativa."""
    personas = {llano(n): n for n in personas}
    autores = {llano(f["a"]): f["a"] for f in filas if f["p"] and not GRUPO.match(f["a"])}
    firman = buscador({**autores, **personas}.values())
    renglones = {(g["clave"].lower(), ancla.lower()): titulo for g in gaceta for ancla, titulo in g["iniciativas"]}
    salida = {}
    for i, f in enumerate(filas):
        colectiva = f["or"] == "Diversos Grupos" or GRUPO.match(f["a"])
        if not (colectiva or f["p"]):
            continue
        pagina, _, ancla = re.sub(r"^https?://[^/]+", "", f["ga"] or "").lower().partition("#")
        titulo = renglones.get((pagina, "#" + ancla if ancla else ""))
        quienes = {llano(n) for n in firman(titulo)} if titulo else set()
        if colectiva or llano(f["a"]) in quienes:
            for n in sorted(quienes - {llano(f["a"])}):
                if n in personas:
                    salida.setdefault(personas[n], []).append(i)
    return salida
