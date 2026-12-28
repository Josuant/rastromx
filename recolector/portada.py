"""La portada ya escrita dentro de index.html, para quien la lee sin ejecutar el sitio.

datos.js pesa más de lo que Google lee de un archivo (2 MB). Sin esto, la portada se ve vacía en los buscadores
y mientras carga. index.html la quita en cuanto tiene los datos. Las cifras se cuentan igual que allá
(llegadas() y puertas()); recolector/prueba_sitio.py comprueba que coincidan.
"""
import json
import re

from .paginas import e
from .texto import llano

MARCAS = re.compile(r"(<!-- portada escrita -->).*?(<!-- fin de la portada escrita -->)", re.S)
VOTACIONES, LEYES = 6, 12


def cifras(filas, votaciones, gente):
    """Lo mismo que llegadas() y puertas() en index.html."""
    clave = lambda f: f.get("k") or f["n"].split("/")[-1][:-4]
    por = {}
    for f in filas:
        for k in f.get("kp", []):
            por.setdefault(k, f)
    por.update({clave(f): f for f in filas})
    dof = {id(por[k]) for d in votaciones["d"] if d["s"] == "Aprobado" and "z" not in d and d.get("x") == "dof"
           for k in d["i"] if k in por and por[k]["s"] == "Aprobada"}
    return {"iniciativas": len(filas), "aprobadas": sum(f["s"] == "Aprobada" for f in filas), "publicadas": len(dof),
            "votaciones": len(votaciones["v"]), "diputaciones": sum(bool(p.get("e")) for p in gente)}


def escrita(filas, corte, votaciones, gente, leyes, estados):
    """estados: [(ruta, nombre)]."""
    n, mil = cifras(filas, votaciones, gente), lambda x: f"{x:,}"
    fecha = lambda f: "/".join(reversed(f.split("-")))
    cada = lambda x: max(1, int(x / n["iniciativas"] * 100 + .5)) if n["iniciativas"] else 0
    puertas = [("?vista=diputados", "Diputados", "Quién te representa y qué ha hecho", f"{mil(n['diputaciones'])} en funciones"),
               ("?vista=todas", "Iniciativas", "Qué quieren cambiar y en qué va", f"{mil(n['iniciativas'])} presentadas"),
               ("?vista=votaciones", "Votaciones", "Qué se decidió y quién votó qué", f"{mil(n['votaciones'])} del Pleno"),
               ("?vista=senales", "Señales", "Qué vale la pena mirar con calma", "Textos repetidos, trámites rápidos y más")]
    asuntos = {}                          # de un mismo dictamen, la votación en lo general, igual que movimientos() en index.html
    for v in sorted(votaciones["v"], key=lambda v: (v["f"], int(v["id"]) if v["id"].isdigit() else 0), reverse=True):
        k = (v["f"], v["d"] if v.get("d", -1) >= 0 else llano(v["a"]))
        if k not in asuntos or "lo general" in (v.get("e") or "").lower():
            asuntos[k] = v
    ultimas = list(asuntos.values())
    seccion = lambda titulo, nota, cuerpo: f'<section class="por-s"><div class="ancho"><h2>{titulo}</h2><p>{nota}</p>{cuerpo}</div></section>'
    enlaces = lambda l, clase="": f'<ul class="pre-l{clase}">' + "".join(f'<li><a href="{e(r)}">{e(t)}</a>{f"<span>{e(d)}</span>" if d else ""}</li>' for r, t, d in l) + "</ul>"
    mencionadas = sorted(leyes, key=lambda l: (-len(l["i"]), llano(l["n"])))[:LEYES]
    return ('<div id="previa"><section class="vis"><div class="ancho"><div class="por-h"><div><h1>Sigue las decisiones que mueven a México</h1>'
            '<p class="por-sub">Qué se propone, cómo se vota y en qué van las leyes en la Cámara de Diputados.</p>'
            '<form class="por-q" action="./" role="search"><input type="search" name="q" id="previaQ" aria-label="Buscar en RastroMX" placeholder="Tema, ley o representante" autocomplete="off">'
            '<button type="submit" aria-label="Buscar"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.8" stroke-linecap="round" aria-hidden="true"><circle cx="10.5" cy="10.5" r="7"/><path d="M16 16l5 5"/></svg></button></form></div>'
            f'<div class="pre-c"><p><b>{mil(n["iniciativas"])}</b> iniciativas presentadas en esta Legislatura</p>'
            f'<p><b>{mil(n["aprobadas"])}</b> aprobadas por la Cámara, {cada(n["aprobadas"])} de cada 100</p>'
            f'<p><b>{mil(n["publicadas"])}</b> ya publicadas en el Diario Oficial, {cada(n["publicadas"])} de cada 100</p>'
            f'<small>Datos del SITL y del Diario Oficial al {fecha(corte["corte"])}.</small></div></div></div></section>'
            '<section class="por-s por-x"><div class="ancho"><h2>Explora la Cámara</h2><ol class="xpl">'
            + "".join(f'<li><a href="{e(r)}"><i><svg class="ico" aria-hidden="true"><use href="#i-{r[7:]}"/></svg></i><b>{t}</b><span>{d}</span><em>{c}</em></a></li>' for r, t, d, c in puertas) + "</ol></div></section>"
            + seccion("Últimas votaciones del Pleno", "Cómo se decidió cada asunto y cómo votó cada persona.",
                      enlaces([(f"v/{v['id']}.html", v.get("b") or v["a"], f"{fecha(v['f'])} · {v['t'][0]} a favor, {v['t'][1]} en contra") for v in ultimas[:VOTACIONES]]) + '<p><a href="semanas.html">Qué pasó cada semana</a></p>')
            + seccion("¿Quién te representa?", "Las diputaciones de tu estado: cómo votan, cuánto faltan y qué proponen.", enlaces([(r, t, "") for r, t in estados], " cortos"))
            + seccion("Las leyes que más quieren cambiar", "Cuántas iniciativas de esta Legislatura las nombran en su título.",
                      enlaces([(f"l/{l['k']}.html", l["n"], f"{mil(len(l['i']))} iniciativas") for l in mencionadas if l["i"]]) + '<p><a href="indice.html">Todas las leyes y votaciones</a></p>')
            + seccion("Qué es RastroMX", "Un buscador gratuito e independiente para saber qué hace la Cámara de Diputados de México. No es un sitio oficial: usa los registros públicos de la Cámara, el Senado y el Diario Oficial, y enlaza a cada documento.",
                      '<p><a href="metodologia.html">Cómo se cuenta cada cosa</a> · <a href="datos.html">Descargar los datos</a></p>')
            + "</div>")


def poner(html, salida, filas, corte):
    """index.html con la portada al día. salida: los archivos del sitio que arma recolector/publicar.py."""
    votaciones = json.loads(salida["votaciones.js"][len("window.VOTACIONES="):].rstrip(";\n"))
    estados = [(r, re.search(r"<title>(.*?) en la C", salida[r])[1]) for r in salida if re.fullmatch(r"e/[\w-]+\.html", r)]
    texto = escrita(filas, corte, votaciones, json.loads(salida["diputados.json"])["p"], json.loads(salida["leyes.json"]), sorted(estados, key=lambda x: llano(x[1])))
    html = re.sub(r'(<span class="corte">)[^<]*(</span>)', lambda m: m[1] + "/".join(reversed(corte["corte"].split("-"))) + m[2], html)
    return MARCAS.sub(lambda m: m[1] + texto + m[2], html)
