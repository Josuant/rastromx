"""Avisos en RSS: qué se movió en cada tema, en cada ley y con cada diputación.

Son archivos fijos: quien los sigue los lee desde su app, sin correo ni registro.
Cada aviso tiene un id que no cambia, para que la app no lo repita en la siguiente actualización.
"""
import json
import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from email.utils import format_datetime
from html import escape
from urllib.parse import quote

from . import almacen, temas
from .texto import llano

DIAS, MINIMO = 45, 20      # cada archivo lleva 45 días hasta su último aviso o, si es poco, los 20 avisos más recientes
JORNADAS = 6               # días de votación que lleva cada diputación
VOTO = {"F": "A favor", "C": "En contra", "A": "Abstención", "S": "Solo asistencia", "N": "Ausente"}
CUENTA = {"F": ("a favor",) * 2, "C": ("en contra",) * 2, "A": ("abstención", "abstenciones"), "S": ("solo asistencia",) * 2, "N": ("ausencia", "ausencias")}
GRUPO = {"IND": "Independiente"}


def detectados(datos):
    """{(clave, estatus o «alta»): día en que lo vimos}. El SITL registra algunos movimientos semanas después."""
    ruta, salida = datos / "cambios" / "iniciativas.jsonl", {}
    if ruta.exists():
        for l in ruta.read_text(encoding="utf-8").splitlines():
            r = json.loads(l)
            if r["tipo"] == "alta":
                salida.setdefault((r["clave"], "alta"), r["detectado"])
            elif r["tipo"] == "cambio" and r["campo"] == "estatus":
                salida[(r["clave"], r["ahora"])] = r["detectado"]
    return salida


def dia(f):
    return "/".join(reversed(f.split("-")))


def _aviso(id_, oficial, visto, titulo, texto, url):
    return {"id": id_, "f": max(oficial, visto or ""), "o": oficial, "t": titulo, "d": texto, "u": url}


def de_iniciativa(f, r, vistos, nombre, sitio):
    """La presentación y, si ya se resolvió, el resultado."""
    clave = f.get("k") or f["n"].split("/")[-1][:-4]
    fija = (r["claves_previas"] or [r["clave"]])[0]            # al recibir expediente cambia la clave, no el aviso
    url = f"{sitio}i/{quote(clave.replace('/', '_'))}.html"
    grupo = f["p"] or f["or"]
    quien = nombre(f["a"]) + (f" ({grupo})" if grupo and llano(grupo) not in llano(f["a"]) else "")
    detalle = f"Presentada el {dia(f['f'])} por {quien}." + (f" Comisión: {f['c']}." if f["c"] else "")
    salida = [_aviso(fija + "#presentada", f["f"], vistos.get((r["clave"], "alta")), "Nueva: " + f["td"], detalle, url)]
    if f["s"] != "Pendiente" and f["sf"]:
        salida.append(_aviso(f"{fija}#{llano(f['s'])}", f["sf"], vistos.get((r["clave"], f["s"])), f"{f['s']}: {f['td']}",
                             f"{f['s']} el {dia(f['sf'])}, según el SITL. " + detalle, url))
    return salida


def de_votos(p, orden, votos, url):
    """Un aviso por día de votación, con cada asunto y cómo votó."""
    dias = defaultdict(list)
    for v, l in zip(orden, p["v"]):
        if l != ".":
            dias[votos[v]["f"]].append((votos[v], l))
    salida = []
    for f in sorted(dias, reverse=True)[:JORNADAS]:
        l = dias[f][::-1]
        cuenta = [(CUENTA[k], sum(x == k for _, x in l)) for k in VOTO]
        salida.append(_aviso(f"votos-{p['id']}-{f}-{len(l)}", f, "", f"Votaciones del {dia(f)}: " + ", ".join(f"{n} {k[n > 1]}" for k, n in cuenta if n),
                             "".join(f"<p><b>{VOTO[x]}</b>: {escape(v['a'])}{' (' + escape(v['e'].lower()) + ')' if v['e'] else ''}</p>" for v, x in l), url))
    return salida


def de_movimiento(m, nombre, url):
    fecha, tipo, id_, _, grupo, antes, otro, _ = m
    otro = nombre(otro) if otro else ""
    t = {"cambio": f"Pasó de {GRUPO.get(antes, antes)} a {GRUPO.get(grupo, grupo)}",
         "licencia": "Pidió licencia" + (f". Suplente: {otro}" if otro else ""),
         "protesta": "Rindió protesta" + (f" como suplente de {otro}" if otro else ""),
         "regreso": "Regresó al cargo"}.get(tipo, "Salió de funciones")
    return _aviso(f"{tipo}-{id_}-{fecha}", fecha, "", t, f"{dia(fecha)}, según la Cámara de Diputados.", url)


def recientes(avisos):
    """Se cuenta desde el último aviso, no desde hoy: así el archivo solo cambia cuando hay algo nuevo."""
    l = sorted(avisos, key=lambda a: (a["f"], a["o"], a["id"]), reverse=True)
    limite = (date.fromisoformat(l[0]["f"]) - timedelta(days=DIAS)).isoformat() if l else ""
    return [a for i, a in enumerate(l) if i < MINIMO or a["f"] >= limite]


def rss(titulo, texto, pagina, propia, avisos):
    """Sin fecha de armado: si no hay avisos nuevos, el archivo queda idéntico."""
    x = lambda s: escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", s), quote=False)
    cuando = lambda f: format_datetime(datetime.fromisoformat(f + "T18:00:00").replace(tzinfo=timezone.utc))
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>\n'
            f'<title>{x(titulo)} | RastroMX</title>\n<link>{x(pagina)}</link>\n<description>{x(texto)}</description>\n<language>es-mx</language>\n'
            f'<atom:link href="{escape(propia)}" rel="self" type="application/rss+xml"/>\n'
            + "".join(f'<item><title>{x(a["t"])}</title><link>{x(a["u"])}</link><guid isPermaLink="false">{x(a["id"])}</guid>'
                      f'<pubDate>{cuando(a["f"])}</pubDate><description>{x(a["d"])}</description></item>\n' for a in avisos)
            + "</channel></rss>\n")


def armar(datos, filas, votaciones, gente, leyes, nombre, sitio):
    """{ruta: rss} de cada tema, ley y diputación."""
    vistos, por = detectados(datos), {}
    registros = almacen.leer(datos / "iniciativas.jsonl")
    personas = {p["n"] for p in gente["p"]}
    natural = lambda n: nombre(n) if n in personas else n
    de_tema, de_autor = defaultdict(list), defaultdict(list)
    for f, r in zip(filas, registros):
        a = de_iniciativa(f, r, vistos, natural, sitio)
        por[f.get("k") or f["n"].split("/")[-1][:-4]] = a
        for m in f["m"]:
            de_tema[m] += a
        de_autor[f["a"]] += a
    salida = {}

    def pon(tipo, k, titulo, texto, pagina, avisos):
        ruta = f"avisos/{tipo}/{k}.xml"
        salida[ruta] = rss(titulo, texto, sitio + pagina, sitio + ruta, recientes(avisos))

    for t in temas.reglas():
        pon("tema", t["clave"], t["nombre"], "Iniciativas nuevas y resueltas de este tema en la Cámara de Diputados. Clasificación de RastroMX, no oficial.",
            "?tema=" + quote(t["clave"]), de_tema[t["clave"]])
    for l in leyes:
        pon("ley", l["k"], l["n"], "Iniciativas nuevas y resueltas que nombran esta ley en la Cámara de Diputados.",
            f"l/{l['k']}.html", [a for k in l["i"] for a in por[k]])
    votos = {v["id"]: v for v in votaciones["v"]}
    movs = defaultdict(list)
    for m in gente["mv"]:
        if m[0] and m[2]:
            movs[m[2]].append(m)
    for p in gente["p"]:
        pagina = f"d/{p['id']}.html"
        pon("diputado", p["id"], nombre(p["n"]), "Cómo vota, qué iniciativas presenta y qué pasa con ellas, y sus licencias. Cámara de Diputados.", pagina,
            de_autor[p["n"]] + de_votos(p, gente["v"], votos, sitio + pagina) + [de_movimiento(m, natural, sitio + pagina) for m in movs[p["id"]]])
    return salida
