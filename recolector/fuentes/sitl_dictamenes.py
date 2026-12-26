"""Dictámenes de ley o decreto: qué iniciativas agrupan y qué pasó en el Senado y en el DOF.

Un solo listado trae todos los dictámenes. El vínculo con cada iniciativa es oficial: el SITL
pone en cada aprobada una liga a su dictamen, y aquí se abre una sola vez y se recuerda.
"""
import hashlib
import re

from lxml import html

from .. import almacen
from ..calidad import revisar_comun
from ..red import ErrorDescarga
from ..texto import fecha_iso, limpio, llano

NOMBRE = "dictamenes"
URL = "https://sitl.diputados.gob.mx/LXVI_leg/dictameneslxvi_ld.php?tipot=&pert=0"
FICHA = re.compile(r"\d+\s+(?P<titulo>.*?)\s*Tipo de dictamen: ?(?P<tipo>.*?)\s*Cámara de origen: ?(?P<origen>.*?)"
                   r"\s*Clasificación: ?(?P<tema>.*?)\s*Estado actual: ?(?P<estado>.*?)\s*(?:Gaceta Cámara|$)")


def numero(liga):
    """El identificador de la iniciativa en su liga al dictamen (init=N)."""
    m = re.search(r"[?&]init=(\d+)", liga or "")
    return m[1] if m else ""


def _despues(texto, rotulo):
    """La fecha que sigue inmediatamente a un rótulo."""
    m = re.search(re.escape(rotulo) + r":?\s*(\d{1,2}-[A-Za-z]+-\d{4})", texto)
    return fecha_iso(m[1]) if m else None


def leer_pagina(texto):
    registros = []
    for tr in html.fromstring(texto).iter("tr"):
        tds = [t for t in tr if t.tag == "td"]
        if len(tds) != 4 or "Estado actual" not in tds[0].text_content():
            continue
        c1, c2, sinopsis, proceso = (limpio(t.text_content()) for t in tds)
        m = FICHA.match(c1)
        if not m:
            raise ValueError(f"dictamen que no se entiende: {c1[:120]}")
        ligas = lambda td, sitio: next((h.strip() for h in td.xpath(".//a/@href") if sitio in h), "")
        # Antes del primer rótulo: comisiones y, al final, la fecha en que se votó
        propio = re.split(r"Aprobación en el Senado|Publicación en el DOF", c2)[0]
        fecha = fecha_iso(propio)
        titulo = re.sub(r"^0(?=ecreto)", "D", m["titulo"])        # «0ecreto»: errata del SITL
        registros.append({
            "clave": "D-" + hashlib.sha1(f"{llano(titulo)}|{fecha}".encode()).hexdigest()[:10],
            "titulo": titulo, "tipo": m["tipo"], "camara_origen": m["origen"], "tema": m["tema"],
            "estado": m["estado"],
            "comisiones": [limpio(b.text_content()).strip("- ") for b in tds[1].xpath(".//b")
                           if limpio(b.text_content()).startswith("-")],
            "fecha": fecha,
            "senado_fecha": _despues(c2, "Aprobación en el Senado"),
            "dof_fecha": _despues(c2, "Publicación en el DOF"),
            "dof_url": ligas(tds[1], "dof.gob.mx"), "gaceta_url": ligas(tds[0], "gaceta.diputados"),
            "sinopsis": sinopsis, "proceso": proceso, "iniciativas": [],
        })
    return registros


def bajar(cliente, anteriores=(), datos=None, **_):
    registros = leer_pagina(cliente.pedir(URL, ("PROCESO LEGISLATIVO", "Estado actual")).texto)
    por_clave = {r["clave"]: r for r in registros}
    # Vínculos ya conocidos. Si un dictamen cambió de título, los suyos se vuelven a preguntar
    listas = set()
    for a in anteriores:
        if a["clave"] in por_clave:
            por_clave[a["clave"]]["iniciativas"] = list(a["iniciativas"])
            listas.update(a["iniciativas"])
    aprobadas = almacen.leer(datos / "iniciativas.jsonl") if datos else []
    for n in sorted({numero(r["dictamen_url"]) for r in aprobadas} - listas - {""}, key=int):
        try:
            suyos = leer_pagina(cliente.pedir(f"{URL}&init={n}", ("PROCESO LEGISLATIVO",)).texto)
        except ErrorDescarga as e:
            print(f"   sin vínculo por ahora (init={n}): {e}")     # se reintenta en la próxima corrida
            continue
        if len(suyos) == 1 and suyos[0]["clave"] in por_clave:
            por_clave[suyos[0]["clave"]]["iniciativas"].append(n)
    for r in registros:
        r["iniciativas"].sort(key=int)
    return registros


def revisar(registros, anteriores, rev, hoy):
    revisar_comun(registros, anteriores, ("titulo", "estado", "fecha", "proceso"), rev)
    antes = sum(len(a["iniciativas"]) for a in anteriores)
    ahora = [n for r in registros for n in r["iniciativas"]]
    rev.exige(len(ahora) == len(set(ahora)), "una iniciativa quedó en dos dictámenes")
    rev.exige(len(ahora) >= antes * 0.95, f"se perdieron vínculos con iniciativas: {antes} → {len(ahora)}")
    raros = {r["estado"] for r in registros} - {"Aprobado", "Rechazado"}
    rev.avisa(not raros, f"estados nuevos: {sorted(raros)[:5]}")
    mal = [r["clave"] for r in registros if r["dof_fecha"] and r["fecha"] and r["dof_fecha"] < r["fecha"]]
    rev.avisa(not mal, f"publicados en el DOF antes de votarse: {mal[:5]}")
