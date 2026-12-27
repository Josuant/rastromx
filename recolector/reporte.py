"""Reporte semanal de un tema, en PDF, con el guion para leerlo en voz alta. Dos pasos:

  python -m recolector.reporte borrador --tema salud --semana 2026-12-07
  python -m recolector.reporte pdf reportes/salud_2026-12-07.json

Para grabar el guion está `voz.py`.

El borrador reúne lo que pasó, con enlaces y extractos oficiales, y deja en blanco lo que decide una persona: qué
destacar y cómo contarlo. El PDF toma esos textos; nombres, votos, conteos y enlaces salen siempre de los datos.
`reportes/` no se sube al repositorio: son trabajos para clientes.
"""
import argparse
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import date, timedelta
from html import escape
from pathlib import Path

from . import comparar, temas
from .fuentes.gaceta_textos import SITIO, leer_dia, partes
from .propuesta import leer_js
from .prueba_sitio import NAVEGADORES
from .publicar import nombre_natural
from .texto import llano

AQUI = Path(__file__).resolve().parent
RASTRO = "https://rastromx.com/"
MESES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
TOPE_DESTACADAS, FALTA = 11, "[POR ESCRIBIR]"
# color, texto encima, color sobre negro, siglas, nombre: los mismos de index.html (LINEAS)
LINEAS = {
    "PT": ("#f5c400", "#111", "#f5c400", "PT", "PT"), "MORENA": ("#8c1d40", "#fff", "#d1547c", "M", "Morena"),
    "PVEM": ("#86bc25", "#111", "#86bc25", "PV", "PVEM"), "MC": ("#f07d00", "#111", "#f07d00", "MC", "MC"),
    "PRI": ("#0a7d4e", "#fff", "#28b67b", "PRI", "PRI"), "PAN": ("#1f5fd0", "#fff", "#5b93f5", "PAN", "PAN"),
    "IND": ("#6f6f6a", "#fff", "#c9c9c3", "IND", "Independiente"), "Senado": ("#5f5f5b", "#fff", "#c9c9c3", "SEN", "Senado"),
    "Ejecutivo": ("#3a3a38", "#fff", "#c9c9c3", "EJ", "Ejecutivo"), "Congreso Local": ("#6f6f6a", "#fff", "#c9c9c3", "CL", "C. locales"),
}
ARCO = ["PT", "MORENA", "PVEM", "IND", "MC", "PRI", "PAN"]          # orden en el hemiciclo; no es el de las curules
HABLADO = {"PRI": "el Pri", "PAN": "el PAN", "PT": "el Partido del Trabajo", "PVEM": "el Partido Verde", "MC": "Movimiento Ciudadano",
           "MORENA": "Morena", "IND": "una diputación independiente", "Senado": "el Senado", "Ejecutivo": "el Ejecutivo"}


def linea(g):
    return LINEAS.get(g) or ("#6f6f6a", "#fff", "#c9c9c3", (g or "?")[:3].upper(), g or "Sin partido")


def origen(f):
    return f["p"] or re.sub(r"Senador\w*", "Senado", f.get("or") or "Sin partido")


def clave(f):
    return f.get("k") or f["n"].split("/")[-1][:-4]


def dia(s, anio=False):
    d = date.fromisoformat(s)
    return f"{d.day} de {MESES[d.month - 1]}" + (f" de {d.year}" if anio else "")


def dia_corto(s):
    return f"{int(s[8:])} {MESES[int(s[5:7]) - 1][:3]} {s[:4]}"


def rango(ini, fin):
    a, b = date.fromisoformat(ini), date.fromisoformat(fin)
    izq = str(a.day) if a.month == b.month else dia(ini) if a.year == b.year else dia(ini, True)
    return f"{izq} al {dia(fin, True)}"


def lista(xs):
    xs = list(xs)
    if len(xs) < 2:
        return "".join(xs)
    return ", ".join(xs[:-1]) + (" e " if re.match(r"h?i(?!e)", llano(xs[-1])) else " y ") + xs[-1]


# ---------------------------------------------------------------- lo que pasó en la semana

class Datos:
    def __init__(self, sitio, tema, lunes):
        d = date.fromisoformat(lunes)
        if d.weekday():
            raise SystemExit(f"{lunes} no es lunes; el lunes de esa semana es {d - timedelta(d.weekday())}")
        self.nombre_tema = {t["clave"]: t["nombre"] for t in temas.reglas()}.get(tema)
        if not self.nombre_tema:
            raise SystemExit("ese tema no existe; hay: " + ", ".join(t["clave"] for t in temas.reglas()))
        self.sitio, self.tema, self.ini, self.fin = Path(sitio), tema, lunes, str(d + timedelta(6))
        self.info = leer_js(self.sitio / "datos.js", "DATOS_INFO")
        self.propios = leer_js(self.sitio / "datos.js", "NOMBRES")
        filas = leer_js(self.sitio / "datos.js", "DATOS")
        self.por_clave = {clave(f): f for f in filas}
        self.del_tema = [f for f in filas if tema in f["m"]]
        self.nuevas = sorted((f for f in self.del_tema if self.en_semana(f["f"])), key=lambda f: (f["f"], clave(f)))
        self.resueltas = [f for f in self.del_tema if f["s"] != "Pendiente" and self.en_semana(f["sf"])]
        v = leer_js(self.sitio / "votaciones.js", "VOTACIONES")
        self.votos = {x["id"]: x for x in v["v"]}
        self.votadas = [x for x in v["v"] if self.en_semana(x["f"]) and tema in temas.clasifica(x["a"], "")]
        self.minutas = [m for m in json.loads((self.sitio / "minutas.json").read_text(encoding="utf-8"))
                        if (self.en_semana(m["f"]) or self.en_semana(m["sf"])) and tema in temas.clasifica(m["t"], "")]
        # semanas anteriores: solo hasta la elegida
        self.semanas = []
        for i in range(11, -1, -1):
            a = d - timedelta(7 * i)
            b = str(a + timedelta(6))
            self.semanas.append((str(a), sum(str(a) <= f["f"] <= b for f in self.del_tema)))

    def en_semana(self, f):
        return bool(f) and self.ini <= f <= self.fin

    def gaceta(self, f):
        """Cuándo salió en la Gaceta; "" si no hay enlace. La fecha del SITL es la del registro, a veces meses después."""
        m = re.search(r"/(\d{4})(\d\d)(\d\d)-", f.get("ga") or "")
        return "-".join(m.groups()) if m else ""

    def antes(self):
        """Cuántas de las registradas en la semana ya habían salido en la Gaceta, y desde cuándo."""
        x = [g for g in map(self.gaceta, self.nuevas) if g and g < self.ini]
        return len(x), min(x, default="")

    def autor(self, f):
        return nombre_natural(f["a"], self.propios)

    def presidencias(self):
        g = json.loads((self.sitio / "diputados.json").read_text(encoding="utf-8"))
        return {llano(g["c"][i]["n"]): p for p in g["p"] for i, cargo in p.get("k", []) if cargo == "P"}


def extracto(d, f, largo=1200):
    """El inicio de lo que propone cambiar, tal como salió en la Gaceta; "" si no se pudo separar."""
    if not f.get("ga"):
        return ""
    try:
        t = leer_dia(d.sitio / "datos", partes(f["ga"])[2]).get(f["ga"].replace(SITIO, ""), "")
    except (OSError, TypeError, ValueError):
        return ""
    return " ".join(comparar.propuesto(t) or [])[:largo]


def borrador(d):
    """Lo que hay que saber para escribir, y los huecos por llenar."""
    v = next((x for x in d.votadas if "general" in x["e"]), d.votadas[0] if d.votadas else None)
    return {
        "tema": d.tema, "semana": d.ini, "cliente": "",
        "titular": FALTA, "entrada": FALTA,
        "votacion": v["id"] if v else None,
        "recorrido": [{"fecha": "", "donde": FALTA, "que": FALTA}] if v else [],
        "claves": [{"titulo": FALTA, "texto": FALTA}],
        "asuntos": [{"nombre": FALTA, "palabras": [FALTA]}],
        "sectores": [FALTA],
        "destacadas": [{"clave": FALTA, "titulo": FALTA, "propone": FALTA, "toca": [0]}],
        "vigilar": [{"cuando": FALTA, "que": FALTA, "texto": FALTA}],
        "fuentes": [],
        "_para_escribir": {
            "votaciones": [{"id": x["id"], "fecha": x["f"], "etapa": x["e"], "asunto": x["a"], "total": x["t"], "enlace": f"{RASTRO}v/{x['id']}.html"} for x in d.votadas],
            "minutas": [{"titulo": m["t"], "estado": m["s"], "pasos": m["p"]} for m in d.minutas],
            "resueltas": [{"clave": clave(f), "estado": f["s"], "fecha": f["sf"], "titulo": f["td"]} for f in d.resueltas],
            "nuevas": [{"clave": clave(f), "fecha": f["f"], "gaceta": d.gaceta(f), "autor": d.autor(f), "grupo": origen(f), "titulo": f["td"], "comision": f["c"],
                        "enlace": f"{RASTRO}i/{clave(f)}.html", "extracto": extracto(d, f)} for f in d.nuevas]}}


def cuenta_asuntos(d, e):
    """[(nombre, cuántas)]: iniciativas nuevas cuyo título oficial trae alguna de las palabras. Una puede contar en varios."""
    t = [llano(f["td"] + " " + f["t"]) for f in d.nuevas]
    r = [(a["nombre"], sum(bool(temas.busca(a["palabras"]).search(x)) for x in t)) for a in e.get("asuntos", [])]
    return sorted((x for x in r if x[1]), key=lambda x: -x[1])


# ---------------------------------------------------------------- revisar antes de imprimir

def revisa(e, d):
    """Lo que impide imprimir. Vacía si todo está en orden."""
    if not d.nuevas:
        return [f"no hubo iniciativas nuevas de {d.nombre_tema} en esa semana"]
    mal = []
    if FALTA in json.dumps({k: v for k, v in e.items() if not k.startswith("_")}, ensure_ascii=False):
        mal.append(f"quedan textos sin escribir ({FALTA})")
    if e.get("votacion") and e["votacion"] not in d.votos:
        mal.append(f"no existe la votación {e['votacion']}")
    if not 1 <= len(e["destacadas"]) <= TOPE_DESTACADAS:
        mal.append(f"debe haber entre 1 y {TOPE_DESTACADAS} destacadas; hay {len(e['destacadas'])}")
    semana = {clave(f) for f in d.nuevas}
    for x in e["destacadas"]:
        if x["clave"] not in semana:
            mal.append(f"{x['clave']} no es una iniciativa nueva de {d.nombre_tema} en esa semana")
        if any(not 0 <= n < len(e["sectores"]) for n in x["toca"]):
            mal.append(f"{x['clave']}: «toca» señala un sector que no está en la lista")
    if len({x["clave"] for x in e["destacadas"]}) != len(e["destacadas"]):
        mal.append("hay una destacada repetida")
    return mal


# ---------------------------------------------------------------- dibujos

def marca(tinta="#111", hueco="#fff", ancho=44):
    return (f'<svg width="{ancho}" height="{ancho / 2}" viewBox="0 0 44 22" aria-hidden="true"><path d="M9 11H35" stroke="#e5007d" stroke-width="7"/>'
            f'<circle cx="10" cy="11" r="7.5" fill="{hueco}" stroke="{tinta}" stroke-width="4.5"/><circle cx="34" cy="11" r="9.7" fill="{tinta}"/></svg>')


def firma(oscuro=False):
    """En cada gráfica, por si alguien la recorta."""
    return f'<div class="firma">{marca("#fff" if oscuro else "#111", "#111" if oscuro else "#fff", 26)}RastroMX</div>'


def asientos(n, r0=172, r1=346, filas=10):
    """n puntos en medio círculo, de izquierda a derecha."""
    radios = [r0 + (r1 - r0) * i / (filas - 1) for i in range(filas)]
    cupo = [n * r / sum(radios) for r in radios]
    cuantos = [int(c) for c in cupo]
    for i in sorted(range(filas), key=lambda i: cuantos[i] - cupo[i])[:n - sum(cuantos)]:
        cuantos[i] += 1
    puntos = [(math.pi * (1 - j / (k - 1)) if k > 1 else math.pi / 2, r) for r, k in zip(radios, cuantos) for j in range(k)]
    return [(r * math.cos(a), -r * math.sin(a)) for a, r in sorted(puntos, key=lambda p: (-p[0], p[1]))]


def hemiciclo(v):
    grupos = sorted(v["g"], key=lambda g: ARCO.index(g) if g in ARCO else 99)
    puntos, i, s = asientos(sum(v["g"][g][5] for g in grupos)), 0, []
    for g in grupos:
        n, c = v["g"][g], linea(g)[2]
        for k in range(n[5]):
            x, y = puntos[i]
            i += 1
            if k < n[0]:
                forma = f'r="6.4" fill="{c}"'
            elif k < n[0] + n[1]:
                forma = f'r="5.2" fill="none" stroke="{c}" stroke-width="2.4"'
            else:
                forma = 'r="2.3" fill="#8b8b86"'
            s.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" {forma}/>')
    t = v["t"]
    otros = t[2] + t[3] + t[4]
    centro = (f'<text y="-74" class="r g">{t[0]}</text><text y="-48" class="n">a favor</text>'
              f'<text x="-62" y="-14" class="r m">{t[1]}</text><text x="-62" y="4" class="n p">en contra</text>'
              f'<text x="62" y="-14" class="r m">{otros}</text><text x="62" y="4" class="n p">sin votar{" o abst." if t[2] else ""}</text>')
    dibujo = (f'<svg class="hemi" viewBox="-356 -356 712 366" role="img" aria-label="{t[0]} votos a favor, {t[1]} en contra y {otros} sin votar o en abstención">'
              + "".join(s) + centro + "</svg>")
    filas = "".join(f'<li><i style="background:{linea(g)[2]}"></i><b>{linea(g)[4]}</b><span>{v["g"][g][0]} a favor<br>{v["g"][g][1]} en contra</span></li>' for g in grupos if v["g"][g][5] > 1)
    return dibujo + f'<ul class="grupos">{filas}</ul>'


def recorrido(paradas):
    n, ancho = len(paradas), 720
    paso = ancho / n
    xs = [paso * (i + .5) for i in range(n)]
    s = f'<path d="M{xs[0]} 16H{xs[-1]}" stroke="#e5007d" stroke-width="10"/>'
    for i, x in enumerate(xs):
        s += f'<circle cx="{x}" cy="16" r="{12 if i == n - 1 else 9}" fill="{"#e5007d" if i == n - 1 else "#fff"}" stroke="#111" stroke-width="5"/>'
    textos = "".join(f'<li><time>{escape(p["fecha"])}</time><b>{escape(p["donde"])}</b><span>{escape(p["que"])}</span></li>' for p in paradas)
    return f'<svg viewBox="0 0 {ancho} 32" aria-hidden="true">{s}</svg><ol style="grid-template-columns:repeat({n},1fr)">{textos}</ol>'


def mapa(d, e):
    """Cada partido, una línea; cada iniciativa, una estación; las destacadas llevan su número."""
    num = {x["clave"]: i + 1 for i, x in enumerate(e["destacadas"])}
    titulos = {x["clave"]: x["titulo"] for x in e["destacadas"]}
    grupos = Counter(origen(f) for f in d.nuevas).most_common()
    solas = grupos[0][1] == 1  # semana corta: junto a cada estación cabe su título
    por = 22 if len(d.nuevas) <= 110 else 34
    x0, paso, alto = 128, (720 - 128 - 26) / (por - 1), 34
    y, s = 24, []
    for g, n in grupos:
        c, encima, _, _, nombre = linea(g)
        fs = [f for f in d.nuevas if origen(f) == g]
        renglones = [fs[i:i + por] for i in range(0, n, por)]
        # la vía da vuelta como en un mapa de metro: los renglones pares van de regreso
        via, pts = "", []
        for j, r in enumerate(renglones):
            yy = y + j * alto
            fila = [(x0 + (i if j % 2 == 0 else por - 1 - i) * paso, yy) for i in range(len(r))]
            via += (f"M{x0} {yy}" if not j else "") + f"H{fila[-1][0]:.1f}"
            if j + 1 < len(renglones):
                h, barre = alto / 2, 1 if j % 2 == 0 else 0
                via += f"a{h} {h} 0 0 {barre} 0 {alto}"
            pts += zip(r, fila)
        s.append(f'<path d="{via}" fill="none" stroke="{c}" stroke-width="7" stroke-linejoin="round"/>')
        for f, (x, yy) in pts:
            k = num.get(clave(f))
            s.append(f'<circle cx="{x:.1f}" cy="{yy}" r="11" fill="#111"/><text x="{x:.1f}" y="{yy + 4.4}" class="k">{k}</text>' if k else
                     f'<circle cx="{x:.1f}" cy="{yy}" r="4.6" fill="#fff" stroke="{c}" stroke-width="2.6"/>')
            if solas and k:
                s.append(f'<path d="M{x + 14:.1f} {yy}h16" stroke="{c}" stroke-width="7"/><text x="{x + 42:.1f}" y="{yy + 5}" class="e">{escape(titulos[clave(f)])}</text>')
        s.append(f'<text x="0" y="{y + 8}" class="t">{n}</text><text x="42" y="{y + 5}" class="e">{escape(nombre)}</text>')
        y += len(renglones) * alto + 8
    return f'<svg class="mapa" viewBox="0 0 720 {y - 14}" role="img" aria-label="{escape(lista(f"{linea(g)[4]} {n}" for g, n in grupos))}">{"".join(s)}</svg>'


def tendencia(d):
    top, base, ancho, n = max(c for _, c in d.semanas) or 1, 128, 330, len(d.semanas)
    paso, s, mes = ancho / n, [], None
    for i, (lunes, c) in enumerate(d.semanas):
        h, x, esta = 100 * c / top, i * paso, i == n - 1
        r = min(4, h / 2)
        if c:
            s.append(f'<path d="M{x + 3:.1f} {base}v{-h + r:.1f}q0 {-r} {r} {-r}h{paso - 6 - 2 * r:.1f}q{r} 0 {r} {r}v{h - r:.1f}z" fill="{"#e5007d" if esta else "#b0b0aa"}"/>')
        if esta or c == max(v for _, v in d.semanas[:-1]):
            s.append(f'<text x="{x + paso / 2:.1f}" y="{base - h - 6:.1f}" class="{"v" if esta else "w"}">{c}</text>')
        m = lunes[5:7]
        if m != mes:
            s.append(f'<text x="{x + 3:.1f}" y="{base + 17}" class="q">{MESES[int(m) - 1][:3]}</text>')
            mes = m
    return (f'<svg viewBox="0 0 {ancho} 150" role="img" aria-label="Iniciativas por semana: {", ".join(str(c) for _, c in d.semanas)}">'
            f'<path d="M0 {base}H{ancho}" stroke="#111" stroke-width="2"/>{"".join(s)}</svg>')


def comisiones(d):
    c = Counter(f["c"] or "Sin turno publicado" for f in d.nuevas).most_common()
    filas = c[:4] + ([("Otras", sum(n for _, n in c[4:]))] if len(c) > 5 else c[4:5])
    top = max(n for _, n in filas)
    return "".join(f'<li><span>{escape(k)}</span><b>{n}</b><i style="width:{100 * n / top:.1f}%"></i></li>' for k, n in filas)


def burbujas(cuentas):
    """Área proporcional a la cantidad; de mayor a menor sobre una misma vía."""
    k = min(46, 300 / sum(math.sqrt(n / cuentas[0][1]) for _, n in cuentas))
    rs = [max(13, k * math.sqrt(n / cuentas[0][1])) for _, n in cuentas]
    hueco = (720 - 2 * sum(rs)) / len(rs)
    x, s, t = hueco / 2, [], []
    for (nombre, n), r in zip(cuentas, rs):
        x += r
        s.append(f'<circle cx="{x:.1f}" cy="50" r="{r - 2.5:.1f}" fill="#fff" stroke="#111" stroke-width="5"/><text x="{x:.1f}" y="{50 + r * .31:.1f}" style="font-size:{max(13, r * .85):.0f}px">{n}</text>')
        t.append(f'<li style="left:{x / 7.2:.2f}%">{escape(nombre)}</li>')
        x += r + hueco
    return f'<svg viewBox="0 0 720 100" aria-hidden="true"><path d="M0 50H720" stroke="#e5007d" stroke-width="10"/>{"".join(s)}</svg><ul>{"".join(t)}</ul>'


# Dibujos de 60 × 40; `C` es el color de la pieza
ICONOS = {
    "hoja": '<path d="M17 3h19l9 9v25H17z" fill="C"/><path d="M23 18h16M23 25h16M23 32h9" stroke="#111" stroke-width="2.6"/>',
    "camion": ('<path d="M2 7h35v22H2zM40 13h9l8 9v7H40z" fill="C"/><path d="M44 17h4l5 6h-9z" fill="#111"/>'
               '<g fill="C" stroke="#111" stroke-width="2.5"><circle cx="11" cy="31" r="5.5"/><circle cx="24" cy="31" r="5.5"/><circle cx="48" cy="31" r="5.5"/></g>'),
}


def pictograma(n, k, icono="hoja"):
    """Una pieza por iniciativa nueva; las primeras `k`, en rosa, son las destacadas."""
    col = 9 if n <= 36 else 15
    w = 720 / col
    e = min(1.12, w / 60 * .84)
    alto = 40 * e + 15
    s = "".join(f'<g transform="translate({i % col * w:.1f} {i // col * alto:.1f}) scale({e:.3f})">{ICONOS[icono].replace("C", "#ff6bb5" if i < k else "#7d7d78")}</g>' for i in range(n))
    return f'<svg class="picto" viewBox="0 0 720 {-(-n // col) * alto:.0f}" role="img" aria-label="{n} iniciativas registradas; {k} destacadas">{s}</svg>'


def calendario(g):
    """Barras apiladas con un calendario de la ley: `partes` da el nombre de cada tramo y `filas`, [etiqueta, valor, valor…]."""
    tonos = (("#111", "#fff"), ("#e5007d", "#fff"), ("#b0b0aa", "#111"))[:len(g["partes"])]
    top = max(sum(v) for _, *v in g["filas"])
    ley = "".join(f'<span><i style="background:{f}"></i>{escape(n)}</span>' for (f, _), n in zip(tonos, g["partes"]))
    filas = ""
    for eti, *v in g["filas"]:
        tramos = "".join(f'<i style="width:{100 * x / top:.2f}%;background:{f};color:{q}">{x}</i>' for (f, q), x in zip(tonos, v) if x)
        filas += f'<li><span>{escape(str(eti))}</span><div>{tramos}</div></li>'
    return (f'<figure class="cal"><h3>{escape(g["titulo"])}</h3><p>{escape(g["texto"])}</p><div class="ley">{ley}</div><ul>{filas}</ul>{firma()}</figure>')


def balance(d):
    """Qué ha pasado con todo lo del tema en la legislatura."""
    c, total = Counter(f["s"] for f in d.del_tema), len(d.del_tema)
    tono = {"Aprobada": "#e5007d", "Pendiente": "#d5d5d0", "Retirada": "#8b8b86"}
    orden = sorted(c, key=lambda s: (s != "Aprobada", s == "Pendiente", -c[s]))
    barra = "".join(f'<i style="flex:{c[s]};background:{tono.get(s, "#111")}"></i>' for s in orden)
    texto = "".join(f'<li><i style="background:{tono.get(s, "#111")}"></i><b>{c[s]:,}</b> {s.lower()}{"s" if c[s] != 1 else ""}</li>' for s in orden)
    return total, c, f'<div class="tira">{barra}</div><ul class="ley">{texto}</ul>'


def camino(pendientes, total):
    """El trámite de una iniciativa de la Cámara de Diputados, con las destacadas en su parada."""
    pasos = [("Comisión", "La estudia y hace un dictamen"), ("Pleno", "Votan las 500 diputaciones"), ("Senado", "La revisa y vota"), ("Presidencia", "La promulga"), ("Diario Oficial", "Se publica: ya es ley")]
    return pasos, ("Aquí están las " + str(total) if pendientes == total and total > 1 else f"Aquí {'está' if pendientes == 1 else 'están'} {pendientes} de las {total}")


# ---------------------------------------------------------------- el documento

def html(e, d):
    esc = escape
    v = d.votos.get(e.get("votacion"))
    n = len(d.nuevas)
    corte = dia(d.info["corte"], True)

    def pie(p):
        return (f'<footer>{marca(ancho=34)}<b>RastroMX</b><span>Datos: Cámara de Diputados (SITL y Gaceta), consultados el {corte}</span>'
                f'<a href="{RASTRO}">rastromx.com</a><em>{p}</em></footer>')

    cab = (f'<div class="cab">{marca("#fff", "#111", 52)}<b>RastroMX</b><span>Reporte semanal · {esc(d.nombre_tema)}</span></div>'
           f'<h1>{esc(e["titular"])}</h1><p class="ent">{esc(e["entrada"])}</p>')
    meta = f'<p class="meta">Semana del {rango(d.ini, d.fin)}' + (f' · Preparado para {esc(e["cliente"])}' if e.get("cliente") else "") + "</p>"
    if v:
        figura = (f'<figure>{hemiciclo(v)}<figcaption>Cada punto es una diputación: <b>lleno</b>, a favor; <b>contorno</b>, en contra; <b>chico</b>, no votó o se abstuvo. '
                  f'No es el orden de las curules. <a href="{RASTRO}v/{v["id"]}.html">Votación del {dia(v["f"])}</a></figcaption>{firma(True)}</figure>')
    else:
        figura = (f'<div class="enorme"><b>{n}</b><span>{"iniciativa" if n == 1 else "iniciativas"} de {esc(d.nombre_tema.lower())} {"registrada" if n == 1 else "registradas"} en la semana</span></div>'
                  f'<figure>{pictograma(n, len(e["destacadas"]), e.get("icono", "hoja"))}<figcaption>Cada figura es una iniciativa. En <b>rosa</b>, las que se explican en la página 3.</figcaption>{firma(True)}</figure>')
    rec = f'<section class="rec"><h2>El recorrido</h2>{recorrido(e["recorrido"])}</section>' if e["recorrido"] else ""
    claves = "".join(f'<li><h3>{esc(c["titulo"])}</h3><p>{esc(c["texto"])}</p></li>' for c in e["claves"])
    uno = (f'<section class="pag una"><div class="noche">{cab}{meta}{figura}</div>{rec}'
           f'<ul class="claves" style="grid-template-columns:repeat({min(3, len(e["claves"]))},1fr)">{claves}</ul>{pie(1)}</section>')

    estados = Counter(f["s"] for f in d.nuevas)
    como = "Todas siguen pendientes." if set(estados) == {"Pendiente"} else "Hoy: " + lista(f"{k} {s.lower()}{'s' if k > 1 else ''}" for s, k in estados.most_common()) + "."
    # Un dictamen puede juntar decenas de iniciativas: «aprobada» no quiere decir que se aceptó lo que pedía
    if estados["Aprobada"]:
        como += " «Aprobada» es que la Cámara votó un dictamen que la tomó en cuenta."
    m, desde = d.antes()
    previas = "" if not m else f" {m} ya habían salido en la Gaceta, desde el {dia(desde)}." if m > 1 else f" Una ya había salido en la Gaceta, el {dia(desde)}." if n > 1 else f" Ya había salido en la Gaceta, el {dia(desde)}."
    ant = [c for _, c in d.semanas[:-1]]
    med = sorted(ant)[len(ant) // 2]
    frente = f"La semana con más registros del tema en tres meses." if n > max(ant) else f"En las 11 semanas anteriores, lo típico fueron {med}."
    res = Counter(f["s"] for f in d.resueltas)
    r = sum(res.values())
    como += (f" Además, {'se resolvió una' if r == 1 else f'se resolvieron {r}'} del tema: " + lista(f"{m} {s.lower()}{'s' if m > 1 else ''}" for s, m in res.most_common()) + "." if r else
             " Ninguna del tema se resolvió esta semana.")
    cuentas = cuenta_asuntos(d, e)
    asuntos = (f'<figure class="asu"><h3>De qué hablan</h3><p>Cuántas mencionan cada asunto en su título. Una iniciativa puede contar en varios.</p>{burbujas(cuentas)}{firma()}</figure>' if len(cuentas) > 1 else "")
    dos = (f'<section class="pag"><h2 class="gran"><b>{n}</b> {"iniciativa registrada" if n == 1 else "iniciativas registradas"}</h2>'
           f'<p class="baj">Cada línea es un partido y cada estación, una iniciativa. Las numeradas se explican en la página siguiente. {como}{previas}</p>'
           f'<figure class="anden">{mapa(d, e)}{firma()}</figure>'
           f'<div class="par"><figure><h3>Semana por semana</h3><p>{frente}</p>{tendencia(d)}{firma()}</figure>'
           f'<figure><h3>A qué comisión van</h3><p>Ahí se decide si avanzan.</p><ul class="barras">{comisiones(d)}</ul>{firma()}</figure></div>{asuntos}{calendario(e["calendario"]) if e.get("calendario") else ""}'
           f'{pie(2)}</section>')

    filas = ""
    for i, x in enumerate(e["destacadas"], 1):
        f = d.por_clave[x["clave"]]
        L = linea(origen(f))
        salio = f'<time>Gaceta: {dia_corto(d.gaceta(f))}</time>' if d.gaceta(f) else ""
        toca = "".join(f'<td>{"<i></i>" if j in x["toca"] else ""}</td>' for j in range(len(e["sectores"])))
        filas += (f'<tr><th scope="row"><em>{i}</em></th><td class="que"><h3><a href="{RASTRO}i/{x["clave"]}.html">{esc(x["titulo"])}</a></h3><p>{esc(x["propone"])}</p></td>'
                  f'<td class="quien"><small><i style="background:{L[0]};color:{L[1]}">{L[3]}</i><span>{esc(d.autor(f))}{salio}</span></small></td>{toca}</tr>')
    cabeza = "".join(f"<th scope=\"col\">{esc(s)}</th>" for s in e["sectores"])
    k = len(e["destacadas"])
    tres = (f'<section class="pag"><h2 class="gran"><b>{k}</b> para seguir de cerca</h2><p class="baj">El punto rosa marca a quién le toca cada una. Cada título abre su ficha, con el enlace al documento oficial.</p>'
            f'<table class="diez{" once" if k > 10 else ""}" style="height:{min(825, 100 * k)}px"><thead><tr><td></td><td></td><th scope="col" class="quien">Quién la presentó</th>{cabeza}</tr></thead><tbody>{filas}</tbody></table>{pie(3)}</section>')

    vig = "".join(f'<li><time>{esc(x["cuando"])}</time><div><h3>{esc(x["que"])}</h3><p>{esc(x["texto"])}</p></div></li>' for x in e["vigilar"])
    pres, cuantas = d.presidencias(), Counter(d.por_clave[x["clave"]]["c"] for x in e["destacadas"])
    decide = ""
    for c, m in cuantas.most_common(4):
        p = pres.get(llano(c))
        L = linea(p["g"]) if p else None
        quien = f'<small><i style="background:{L[0]};color:{L[1]}">{L[3]}</i>Preside {esc(nombre_natural(p["n"], d.propios))}</small>' if p else ""
        decide += f'<li><b>{m}</b><div><h3>{esc(c)}</h3>{quien}</div></li>'
    fu = "".join(f'<li><a href="{esc(x["enlace"])}">{esc(x["texto"])}</a></li>' if x.get("enlace") else f'<li>{esc(x["texto"])}</li>' for x in e["fuentes"])
    pend = sum(d.por_clave[x["clave"]]["s"] == "Pendiente" for x in e["destacadas"])
    pasos, aqui = camino(pend, k)
    via = "".join(f'<li{" class=aqui" if not i and pend else ""}>{f"<em>{aqui}</em>" if not i and pend else ""}<b>{a}</b><span>{b}</span></li>' for i, (a, b) in enumerate(pasos))
    total, est, tira = balance(d)
    consti = ('<p class="nota">Las que cambian la Constitución necesitan, además, a la mayoría de los congresos estatales.</p>'
              if any("constitucion politica de los estados unidos" in llano(d.por_clave[x["clave"]]["td"]) for x in e["destacadas"]) else "")
    cuatro = (f'<section class="pag"><h2 class="gran">Próximas estaciones</h2><p class="baj">Lo que conviene tener en la agenda.</p><ol class="vig">{vig}</ol>'
              f'<h2 class="sub">Lo que les falta para ser ley</h2><figure class="cam"><ol>{via}</ol>{firma()}</figure>{consti}'
              f'<ul class="dec">{decide}</ul>'
              f'<figure class="bal"><h3>{total:,} iniciativas de {esc(d.nombre_tema.lower())} en la legislatura: {est["Aprobada"]:,} aprobadas</h3>{tira}{firma()}</figure>'
              f'<div class="fu"><h2>De dónde sale esto</h2><ul>{fu}<li>Iniciativas, votos y comisiones: Cámara de Diputados (SITL y Gaceta Parlamentaria), consultados el {corte} por <a href="{RASTRO}">RastroMX</a>.</li>'
              f'<li>La semana es la del registro en el SITL, que puede ser posterior a la Gaceta. La clasificación por tema es de RastroMX, no oficial. <a href="{RASTRO}metodologia.html">Cómo se hace</a>. Solo cubre la Cámara de Diputados.</li>'
              f'<li>Que una iniciativa cuente como aprobada no asegura que la ley recoja lo que pedía.</li>'
              f'<li>Los resúmenes orientan; no sustituyen la lectura del documento ni una asesoría legal.</li></ul></div>{pie(4)}</section>')
    css = (AQUI / "reporte.css").read_text(encoding="utf-8").replace("FUENTES", (d.sitio / "fuentes").resolve().as_uri())
    return (f'<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><title>{esc(d.nombre_tema)}: semana del {rango(d.ini, d.fin)} | RastroMX</title>'
            f'<style>{css}</style></head><body>{uno}{dos}{tres}{cuatro}{MIDE}</body></html>')


# Anota qué páginas tienen texto encima del pie o encimado con lo que sigue; lo lee a_pdf
MIDE = """<script>document.fonts.ready.then(function(){var mal=[];document.querySelectorAll('.pag').forEach(function(p,i){
var pie=p.querySelector('footer').getBoundingClientRect().top,antes=0,hay=false;[].forEach.call(p.children,function(h){if(h.tagName==='FOOTER')return;
var r=h.getBoundingClientRect();if(r.bottom>pie-4||r.top<antes-1||r.right>817)hay=true;antes=r.bottom;});if(hay)mal.push(i+1);});
document.body.setAttribute('data-mal',mal.join(',')||'no');});</script>"""


def guion(e, d):
    """Para leer en voz alta en unos dos minutos."""
    v, n, m = d.votos.get(e.get("votacion")), len(d.nuevas), d.antes()[0]
    r = [f"Rastro eme equis. Reporte semanal de {d.nombre_tema.lower()}, {'del ' + rango(d.ini, d.fin)}.", "Lo más importante. " + e["titular"].rstrip(".") + ". " + e["entrada"]]
    if v:
        def grupos(i):
            # con quién estuvo la mayoría de quienes votaron en cada grupo
            return [HABLADO.get(g, g) for g in sorted(v["g"], key=lambda g: -v["g"][g][5]) if v["g"][g][5] > 1 and v["g"][g][i] > v["g"][g][1 - i]]
        r.append(f"El {dia(v['f'])} hubo {v['t'][0]} votos a favor y {v['t'][1] or 'ninguno'} en contra."
                 + "".join(f" {t} {lista(g)}." for t, g in (("A favor votó la mayoría de", grupos(0)), ("En contra, la de", grupos(1))) if g).replace(" de el ", " del "))
    r += [c["titulo"].rstrip(".") + ". " + c["texto"] for c in e["claves"]]
    r.append(f"En la semana, la Cámara registró {'una iniciativa' if n == 1 else f'{n} iniciativas'} de {d.nombre_tema.lower()}. "
             + (f"{'Una ya había' if m == 1 else f'{m} ya habían'} salido antes en la Gaceta. " if m and n > 1 else "") + ("Estas conviene seguirlas." if len(e["destacadas"]) > 1 else "Conviene seguirla."))
    for i, x in enumerate(e["destacadas"][:3]):
        f = d.por_clave[x["clave"]]
        r.append(f"{('Primera', 'Segunda', 'Tercera')[i]}. {x['titulo'].rstrip('.')}. {x['propone'].rstrip('.')}. La presentó {d.autor(f)}, de {HABLADO.get(origen(f), origen(f))}.".replace(" de el ", " del "))
    r += [f"Qué vigilar. {e['vigilar'][0]['que'].rstrip('.')}. {e['vigilar'][0]['texto']}"] if e["vigilar"] else []
    r.append("Los enlaces a cada documento están en el reporte escrito. Las voces son generadas por computadora.")
    return "\n".join(r) + "\n"


def a_pdf(texto, salida, paginas=4):
    navegador = next((n for n in map(shutil.which, NAVEGADORES) if n), None)
    if not navegador:
        raise SystemExit("no encontré Chrome, que es quien imprime el PDF")
    with tempfile.TemporaryDirectory() as t:
        h = Path(t) / "reporte.html"
        h.write_text(texto, encoding="utf-8")
        base = [navegador, "--headless", "--no-sandbox", "--disable-gpu", "--allow-file-access-from-files", f"--user-data-dir={t}/perfil", "--virtual-time-budget=5000"]
        dom = subprocess.run([*base, "--window-size=816,1056", "--dump-dom", h.as_uri()], check=True, capture_output=True, text=True, timeout=90).stdout
        mal = re.search(r'data-mal="([^"]*)"', dom)
        if not mal or mal[1] != "no":
            raise SystemExit(f"no cabe todo en la página {mal[1]}: acorta sus textos" if mal else "no se pudo medir el documento")
        subprocess.run([*base, "--no-pdf-header-footer", "--generate-pdf-document-outline", f"--print-to-pdf={salida}", h.as_uri()], check=True, capture_output=True, timeout=90)
    from pypdf import PdfReader
    hubo = len(PdfReader(salida).pages)
    if hubo != paginas:
        raise SystemExit(f"el PDF salió de {hubo} páginas y deben ser {paginas}")


def main(argv=None):
    p = argparse.ArgumentParser(prog="recolector.reporte")
    p.add_argument("--sitio", default=".", type=Path)
    s = p.add_subparsers(dest="orden", required=True)
    b = s.add_parser("borrador")
    b.add_argument("--tema", required=True)
    b.add_argument("--semana", required=True, help="el lunes, AAAA-MM-DD")
    b.add_argument("--salida", type=Path)
    q = s.add_parser("pdf")
    q.add_argument("edicion", type=Path)
    a = p.parse_args(argv)
    if a.orden == "borrador":
        d = Datos(a.sitio, a.tema, a.semana)
        salida = a.salida or Path("reportes") / f"{a.tema}_{a.semana}.json"
        if salida.exists():
            raise SystemExit(f"{salida} ya existe y puede tener textos tuyos; muévelo o usa --salida")
        salida.parent.mkdir(parents=True, exist_ok=True)
        salida.write_text(json.dumps(borrador(d), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{salida}: {len(d.nuevas)} nuevas, {len(d.resueltas)} resueltas, {len(d.votadas)} votaciones del tema. Llena los «{FALTA}» y corre «pdf».")
        return 0
    e = json.loads(a.edicion.read_text(encoding="utf-8"))
    d = Datos(a.sitio, e["tema"], e["semana"])
    mal = revisa(e, d)
    if mal:
        print("No se imprimió:\n- " + "\n- ".join(mal), file=sys.stderr)
        return 1
    a.edicion.with_suffix(".guion.txt").write_text(guion(e, d), encoding="utf-8")
    a_pdf(html(e, d), a.edicion.with_suffix(".pdf").resolve())
    print(f"Listos {a.edicion.with_suffix('.pdf')} y {a.edicion.with_suffix('.guion.txt')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
