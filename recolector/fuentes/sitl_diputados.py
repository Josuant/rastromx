"""Directorio de diputadas y diputados en funciones, por grupo parlamentario."""
import re

from lxml import html

from ..calidad import revisar_comun
from ..red import ErrorDescarga
from ..texto import limpio

NOMBRE = "diputados"
SIN_BITACORA = ("correo", "suplente")
BASE = "https://sitl.diputados.gob.mx/LXVI_leg/"
LOGOS = {"morena": "MORENA", "pan": "PAN", "pri": "PRI", "pvem": "PVEM", "verde": "PVEM", "logvrd": "PVEM", "pt": "PT", "mc": "MC",
         "movimiento": "MC", "ind": "IND", "sin": "IND", "sp": "IND"}


def grupo_de_logo(src):
    n = re.sub(r"^logo_?|\.\w+$", "", src.rsplit("/", 1)[-1].lower())
    return LOGOS.get(re.split(r"[^a-z]", n)[0], n)


def leer_pagina(texto):
    filas, grupo = [], ""
    for tr in html.fromstring(texto).iter("tr"):
        tds = [t for t in tr if t.tag == "td"]
        liga = next((a for a in tr.xpath("./td/a") if "dipt=" in (a.get("href") or "")), None)
        if liga is None:
            logo = tr.xpath("./td/img/@src")
            if logo:
                grupo = grupo_de_logo(logo[0])
            continue
        n = re.search(r"dipt=(\d+)", liga.get("href"))[1]
        lugar = limpio(tds[2].text_content())
        filas.append({
            "clave": n,
            "nombre": re.sub(r"^\d+\s+", "", limpio(liga.text_content())),
            "grupo": grupo,
            "entidad": limpio(tds[1].text_content()),
            "eleccion": "mayoría relativa" if lugar.startswith("Dtto") else "representación proporcional",
            "distrito_o_circunscripcion": int(re.search(r"\d+", lugar)[0]) if re.search(r"\d", lugar) else None,
            "ficha_url": f"{BASE}curricula.php?dipt={n}",
        })
    return filas


def leer_contacto(texto):
    """Correo oficial y suplente. De la ficha no se guarda nada más."""
    t = limpio(html.fromstring(texto).text_content())
    correo = re.search(r"[\w.+-]+@(?:congreso|diputados?)\.gob\.mx", t, re.I)
    suplente = re.search(r"Suplente: ?(.*?) ?(?:COMISIONES A LAS|AOS\.init|Secretaría General|$)", t)
    return {"correo": correo[0].lower() if correo else "", "suplente": suplente[1] if suplente else ""}


def bajar(cliente, anteriores=(), **_):
    p = cliente.pedir(BASE + "listado_diputados_gpnp.php?tipot=TOTAL", ("Listado de Diputados",))
    registros = sorted(leer_pagina(p.texto), key=lambda r: int(r["clave"]))
    antes = {a["clave"]: a for a in anteriores if "correo" in a}
    for r in registros:                 # la ficha de cada persona se abre una sola vez
        a = antes.get(r["clave"])
        try:
            r.update({c: a[c] for c in ("correo", "suplente")} if a
                     else leer_contacto(cliente.pedir(r["ficha_url"], ("Principio de elecci",)).texto))
        except ErrorDescarga:
            pass                        # se intenta en la próxima corrida
    return registros


def revisar(registros, anteriores, rev, hoy):
    # Las licencias y suplencias mueven a algunas personas; más de 60 de golpe no es normal
    revisar_comun(registros, anteriores, ("nombre", "grupo", "entidad"), rev, baja_max=0.12)
    rev.exige(450 <= len(registros) <= 500, f"hay {len(registros)} diputaciones; se esperan entre 450 y 500")
    raros = {r["grupo"] for r in registros} - set(LOGOS.values())
    rev.exige(not raros, f"grupos no reconocidos: {sorted(raros)}")
