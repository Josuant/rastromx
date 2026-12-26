"""Une cada votación del Pleno con su dictamen. Ante la duda, no une.

El SITL no da un identificador común. Se exige la misma fecha y, además, que coincidan los
votos y buena parte del título, o que el título sea casi igual y ningún otro se le acerque.
"""
import re
from collections import defaultdict

from .texto import llano

ETAPA = re.compile(r"\s*\(([^()]*(?:GENERAL|PARTICULAR)[^()]*)\)?\s*$", re.I)
VOTOS = re.compile(r"(\d+)\s+votos?\s+(?:a|en)\s+favor(?:,?\s*(?:y\s+)?(\d+)\s+(?:votos?\s+)?en\s+contra)?"
                   r"(?:,?\s*(?:y\s+)?(\d+)\s+abstenci)?", re.I)
VACIAS = set("de del el la los las y en por que se a al un una con lo su sus o proyecto decreto minuta iniciativa "
             "diversas disposiciones materia reforma reforman adiciona adicionan deroga derogan expide expiden "
             "general particular".split())


def partes(asunto):
    """(título, etapa): «DECRETO … (EN LO GENERAL)» → («DECRETO …», «EN LO GENERAL»)."""
    m = ETAPA.search(asunto)
    return (asunto[:m.start()].strip(), m[1].strip()) if m else (asunto.strip(), "")


def parecido(a, b):
    a, b = (set(llano(x).split()) - VACIAS for x in (a, b))
    return len(a & b) / max(1, len(a | b))


def votaciones_con_dictamen(votaciones, dictamenes):
    """{clave de votación: clave de dictamen}, solo con las uniones seguras."""
    por_fecha = defaultdict(list)
    for d in dictamenes:
        cuentas = {tuple(int(x or 0) for x in m.groups()) for m in VOTOS.finditer(d["proceso"])}
        por_fecha[d["fecha"]].append((d, cuentas))
    union, mismas = {}, defaultdict(set)
    for v in votaciones:
        titulo = partes(v["asunto"])[0]
        cuenta = tuple(v["total"][c] for c in ("favor", "contra", "abstencion"))
        op = sorted(((parecido(titulo, d["titulo"]), cuenta in cuentas, d["clave"])
                     for d, cuentas in por_fecha[v["fecha"]]), reverse=True)
        con_votos = [o for o in op if o[1]]
        if len(con_votos) == 1 and con_votos[0][0] >= 0.4:
            union[v["clave"]] = con_votos[0][2]
        elif op and op[0][0] >= 0.7 and (len(op) == 1 or op[1][0] <= op[0][0] - 0.2):
            union[v["clave"]] = op[0][2]
        if v["clave"] in union:
            mismas[v["fecha"], llano(titulo)].add(union[v["clave"]])
    # Las demás votaciones del mismo asunto, el mismo día, son del mismo dictamen
    for v in votaciones:
        h = mismas[v["fecha"], llano(partes(v["asunto"])[0])]
        if v["clave"] not in union and len(h) == 1:
            union[v["clave"]] = next(iter(h))
    return union
