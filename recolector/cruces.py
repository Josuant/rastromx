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


# --- Leyes que nombra el título de una iniciativa ---
# Lo que puede seguir al nombre completo de una ley. Con otra palabra es otra ley: «… de Salud Mental».
SIGUE = re.compile(r"(?:en|y|de|del|para|con|a|al|se|la|el|los|las|un|una|que|asi|por|sobre|respecto|ley|codigo|nueva|todos"
                   r"|publicad[oa]|presentada|relativ[oa]s?|referente|denominado|ademas|consistente|adiciona|reforma|deroga"
                   r"|\w+ndo(?:se)?|\d+\w?)$")
NUEVA = re.compile(r"(?:expiden?|crean?)(?: la| el)?(?: nuev[ao])? $")
TRAS_NUEVA = re.compile(r"(?:$|en |publicad|y (?:se |abroga|reforma|adiciona|deroga|expide|de la |la |el )|la ley|reglamentaria)")


def leyes_en_titulo(leyes):
    """Función que da las claves de las leyes nombradas, completas, en un título."""
    clave = {}
    for r in sorted(leyes, key=lambda r: r["publicada"]):      # mismo nombre: vale la más reciente
        for n in (r["nombre"], r.get("antes")):
            if n:
                clave[llano(n)] = r["clave"]
    if not clave:
        return lambda titulo: []
    # Primero el nombre más largo: «Ley de Planeación y Transición…» no es «Ley de Planeación»
    busca = re.compile(r"\b(?:" + "|".join(map(re.escape, sorted(clave, key=len, reverse=True))) + r")\b")

    def nombra(titulo):
        t, salida = llano(titulo), []
        for m in busca.finditer(t):
            antes, sigue = t[:m.start()], t[m.end():].strip()
            if sigue and not SIGUE.match(sigue.split()[0]):
                continue
            if NUEVA.search(antes) and not TRAS_NUEVA.match(sigue):
                continue
            # «Ley Reglamentaria del artículo 5o. de la Constitución» no busca cambiar la Constitución
            if clave[m[0]] == "cpeum" and re.search(r"reglamentaria de(?:l| los)? [^|]{0,60}$", antes):
                continue
            if clave[m[0]] not in salida:
                salida.append(clave[m[0]])
        return salida
    return nombra
