"""Qué pasó con cada dictamen después de votarse en la Cámara de Diputados.

Todo sale del último paso que el SITL escribe en el «proceso legislativo» de cada dictamen. Nada se supone: si el
último paso dice que la minuta se turnó a comisiones del Senado, eso es lo que se publica, con su fecha.
"""
import re
from datetime import date

from .texto import limpio, llano

MESES = {m: i + 1 for i, m in enumerate("enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split())}
FECHA = r"(\d{1,2})\S? de (\w+) de (\d{4})"
# El último de estos pasos que aparezca en el texto es el destino. «Miniuta», «Fedración»: erratas del SITL
PASOS = (("dof", rf"Publicaci[óo]n en el Diario Oficial de la \w+,?(?: el)? {FECHA}"),
         ("orden", r"Publíquese en el Diario Oficial"),
         ("ejecutivo", r"Pasa al Ejecutivo"),
         ("estados", r"Declaratoria de aprobación"),
         ("vuelve", r"Se devuelve a la Cámara de Diputados"),
         ("camino", r"(?:Pasa|Se devuelve) a la Cámara de Senadores"),
         ("senado", rf"(?:\w*uta )?recibida en la Cámara de Senadores,? el {FECHA}"))
TURNO = re.compile(r"(?i)se turnó a las? (comisi[oó]n(?:es)?.+?)\.?\s*$")
VACIAS = set("decreto por el la los las que se y de del en a al un una con para su sus cada como relativo".split())
ESPERA_DOF = 200      # días máximos entre la última aprobación y el decreto para tomarlos por el mismo


def iso(dia, mes, anio):
    try:
        return date(int(anio), MESES[llano(mes)], int(dia)).isoformat()
    except (KeyError, ValueError):
        return ""


def ultimo_paso(d):
    """{k: destino, f: fecha si el paso la trae, c: comisiones del Senado}. k vacío: el texto no lo dice."""
    if d["estado"] != "Aprobado":
        return {"k": "", "f": "", "c": ""}
    texto = limpio(d["proceso"])
    vistos = [(m.start(), k, m) for k, p in PASOS for m in re.finditer(p, texto, re.I)]
    if not vistos:
        return {"k": "", "f": "", "c": ""}
    _, k, m = max(vistos, key=lambda x: x[0])
    f = iso(*m.groups()) if m.groups() else ""
    turno = TURNO.search(texto[m.end():]) if k == "senado" else None
    c = re.sub(r"(?i)\bde (de|para)\b", r"\1", limpio(turno[1]).rstrip(" ,;")) if turno else ""
    return {"k": k, "f": f if f >= (d["fecha"] or "") else "", "c": c[:1].upper() + c[1:]}


def palabras(titulo):
    return frozenset(p for p in re.findall(r"[a-z0-9]+", llano(titulo)) if p not in VACIAS)


def dias(a, b):
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def del_mismo(d, decretos, desde, hasta=ESPERA_DOF):
    """El único decreto con las mismas palabras en el título y publicado dentro del plazo. Con dos, ninguno."""
    p = palabras(d["titulo"])
    l = [x for x in decretos if 0 <= dias(desde, x["fecha"]) <= hasta and palabras(x["titulo"]) == p]
    return l[0] if len(l) == 1 else None


def de_ese_dia(d, decretos):
    """Con la fecha ya sabida basta el título más parecido de ese día, si se parece mucho y ningún otro se le acerca."""
    p = palabras(d["titulo"])
    l = sorted(((len(p & q) / len(p | q), x["clave"], x) for x in decretos for q in [palabras(x["titulo"])]), reverse=True, key=lambda t: t[:2])
    return l[0][2] if l and l[0][0] >= 0.7 and (len(l) == 1 or l[0][0] - l[1][0] >= 0.15) else None


def armar(dictamenes, decretos=()):
    """Un destino por dictamen, en el mismo orden: {k, f, c, df, du, dp, z}.

    df y du son la fecha y la liga del DOF; dp, el PDF con el proceso completo; z, el dictamen posterior con que
    se volvió a votar el mismo proyecto cuando el Senado lo devolvió (su posición en la lista) o None."""
    salida = []
    for d in dictamenes:
        x = ultimo_paso(d)
        # Una fecha del DOF anterior a la votación es un error de captura: no se publica
        bien = (d["dof_fecha"] or "") >= d["fecha"]
        df, du = (d["dof_fecha"] or "", d["dof_url"] or "") if bien else ("", "")
        df = df or (x["f"] if x["k"] == "dof" else "")
        suyo = None
        if df:
            suyo = de_ese_dia(d, [y for y in decretos if y["fecha"] == df])
        elif x["k"] == "ejecutivo":
            suyo = del_mismo(d, decretos, max(d["fecha"], d["senado_fecha"] or ""))
            df = suyo["fecha"] if suyo else ""
        if df:
            x = {"k": "dof", "f": df, "c": ""}
        elif x["k"] == "dof":
            x = {"k": "", "f": "", "c": ""}
        salida.append({**x, "df": df, "du": du, "dp": suyo["proceso_url"] if suyo else "", "z": None})
    for i, d in enumerate(dictamenes):
        if salida[i]["k"] == "vuelve":
            despues = [j for j, o in enumerate(dictamenes) if o["fecha"] > d["fecha"] and palabras(o["titulo"]) == palabras(d["titulo"])]
            if len(despues) == 1:
                salida[i]["z"] = despues[0]
    return salida
