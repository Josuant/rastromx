"""Proposiciones con punto de acuerdo de la LXVI Legislatura turnadas a comisión."""
import hashlib
import re
from collections import Counter
from urllib.parse import urljoin

from lxml import html

from ..calidad import revisar_comun
from ..red import ErrorDescarga
from ..texto import fecha_iso, limpio, llano

NOMBRE = "proposiciones"
BASE = "https://sitl.diputados.gob.mx/LXVI_leg/"
CONSULTA = BASE + "proposicioneslxvi.php?filit=&pert=&edot=T&comt=0"
CUADRO = BASE + "cuadro_proposiciones_origen_status_con_ligaslxvi.php"
ESTATUS = {"Pendiente", "Aprobada", "Desechada", "Retirada", "Atendida"}
ORIGENES = {"MORENA", "PAN", "PRI", "PVEM", "PT", "MC", "Senadores", "Diversos Grupos", "Ciudadanos", "Dip. sin Partido", "IND"}


def parrafos(celda):
    """Texto de la celda con un renglón por párrafo. «.» es como el SITL marca lo pendiente."""
    for br in celda.iter("br"):
        br.tail = "\n" + (br.tail or "")
    t = "\n".join(x for x in (limpio(p) for p in celda.text_content().split("\n\n")) if x)
    t = re.sub(r"\n+", "\n", "\n".join(limpio(x) for x in t.split("\n") if limpio(x)))
    return t if t.strip(" .-") else ""


def enlace(x):
    x = limpio(limpio(x).replace("%20", " ")).replace(" ", "%20")
    return x if re.match(r"https?://(gaceta\.diputados|infosen\.senado|www\.senado)\.gob\.mx/.", x) else ""


def leer_pagina(texto):
    """Exige que se lean todas las filas, numeradas 1..N sin huecos."""
    filas = []
    for tr in html.fromstring(texto).iter("tr"):
        tds = [c for c in tr if c.tag == "td" and "stilotabla" in (c.get("class") or "")]
        if len(tds) == 5 and "Proponente:" in tds[0].text_content():
            filas.append(_fila(tds))
    esperadas = texto.count("Proponente:")
    if len(filas) != esperadas or [f["numero"] for f in filas] != list(range(1, esperadas + 1)):
        raise ErrorDescarga(f"se leyeron {len(filas)} filas y la página trae {esperadas}")
    return filas


def _fila(tds):
    c1, c2, c3, c4, c5 = tds
    m = re.match(r"(\d+)\s+(.*?)\s*Proponente:\s*(.*)$", limpio(c1.text_content()))
    quien, _, gaceta = m[3].partition("Publicación en Gaceta")
    a = re.match(r"(.*?)\s*\(([^()]*)\)", quien)
    turno = limpio(c2.text_content())
    fecha = re.search(r"\d+-\w+-\d{4}", turno)
    tramite, _, dictamen = limpio(c5.text_content()).partition("Publicación del dictamen")
    motivo = re.search(r"\((art[^)]*)\)", tramite)
    enlaces = {t: enlace(next((x.get("href") for x in c.iter("a") if enlace(x.get("href") or "")), "")) for t, c in (("g", c1), ("d", c5))}
    ficha = next((limpio(x.get("href")) for x in c5.iter("a") if "dictameneslxvi_pa" in (x.get("href") or "")), "")
    return {
        "numero": int(m[1]),
        "titulo": m[2],
        "autor": limpio(a[1] if a else quien),
        "origen": limpio(a[2]) if a else "",
        "fecha": fecha_iso(fecha[0]) if fecha else None,
        "comisiones": [limpio(x) for x in re.split(r"(?:^|\s)- (?=[A-ZÁÉÍÓÚ])", turno[fecha.end():] if fecha else turno) if limpio(x)],
        "estatus": (re.match(r"\w+", tramite) or [""])[0],
        "estatus_motivo": motivo[1] if motivo else "",
        "estatus_fecha": fecha_iso(tramite),
        "pide": parrafos(c3),
        "aprobado": parrafos(c4),
        "gaceta_fecha": fecha_iso(gaceta),
        "gaceta_url": enlaces["g"],
        "dictamen_url": enlaces["d"] or (urljoin(BASE, ficha.replace(" ", "%20")) if ficha else ""),
    }


def leer_total(texto):
    """Total de presentadas según el cuadro estadístico del SITL."""
    for tr in html.fromstring(texto).iter("tr"):
        c = [limpio(x.text_content()) for x in tr if x.tag == "td"]
        if len(c) > 10 and c[0] == "Total":
            return int(c[10].replace(",", ""))
    raise ErrorDescarga("el cuadro de proposiciones cambió de forma")


def poner_claves(filas):
    """El SITL no les da número: la clave sale de título, autor y fecha. Las idénticas se numeran."""
    vistas = Counter()
    for f in filas:
        k = hashlib.sha256("|".join([llano(f["titulo"]), llano(f["autor"]), f["fecha"] or ""]).encode()).hexdigest()[:10]
        vistas[k] += 1
        f["clave"] = k if vistas[k] == 1 else f"{k}-{vistas[k]}"
    return filas


def bajar(cliente, anteriores=(), **_):
    filas = leer_pagina(cliente.pedir(CONSULTA, ("RESOLUTIVOS",)).texto)
    total = leer_total(cliente.pedir(CUADRO, ("Total",)).texto)
    if len(filas) != total:
        raise ErrorDescarga(f"la lista trae {len(filas)} proposiciones y el cuadro oficial {total}")
    poner_claves(filas)
    for f in filas:
        del f["numero"]
    filas.sort(key=lambda r: (r["fecha"] or "", r["clave"]))
    return [{"clave": f.pop("clave"), **f} for f in filas]


def revisar(registros, anteriores, rev, hoy):
    revisar_comun(registros, anteriores, ("titulo", "autor", "origen", "fecha", "comisiones", "estatus"), rev, baja_max=0.01, vacios_max=0.002)
    raros = {r["estatus"] for r in registros} - ESTATUS
    rev.exige(not raros, f"estatus desconocidos: {sorted(raros)[:5]}")
    nuevos = {r["origen"] for r in registros} - ORIGENES
    rev.avisa(not nuevos, f"orígenes nuevos: {sorted(nuevos)[:5]}")
    dobles = [r["clave"] for r in registros if "-" in r["clave"]]
    rev.avisa(not dobles, f"proposiciones idénticas repetidas en el SITL: {dobles[:5]}")
