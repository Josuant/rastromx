"""Leyes federales vigentes y su última reforma, según la Cámara de Diputados."""
import re
from urllib.parse import urljoin

from lxml import html

from ..calidad import revisar_comun
from ..texto import limpio

NOMBRE = "leyes"
URL = "https://www.diputados.gob.mx/LeyesBiblio/index.htm"
FECHA = r"(\d{2})/(\d{2})/(\d{4})"


def iso(m):
    return f"{m[3]}-{m[2]}-{m[1]}" if m else ""


def leer_pagina(texto):
    leyes = []
    for tr in html.fromstring(texto).iter("tr"):
        tds = [t for t in tr if t.tag == "td"]
        if len(tds) != 4 or tr.xpath(".//tr"):
            continue
        ligas = tr.xpath(".//a/@href")
        nombre, ultima = limpio(tds[1].text_content()), limpio(tds[2].text_content())
        ref = next((x for x in ligas if re.fullmatch(r"(ref|abro)/\w+\.htm", x)), "")
        m = re.match(r"(.+?) DOF " + FECHA + r"(.*)", nombre)
        if not ref or not m:
            continue
        pdf = next((x for x in ligas if x.endswith(".pdf")), "")
        antes = re.search(r"\(Antes \W?(.+?)\W?\)$", m[1])
        # el sitio escribe en mayúsculas la primera palabra: LEY, CÓDIGO, CONSTITUCIÓN
        n = " ".join(w.capitalize() if i == 0 else w for i, w in enumerate((m[1][:antes.start()] if antes else m[1]).split()))
        reforma = re.search("DOF " + FECHA, ultima)
        leyes.append({"clave": re.search(r"/(\w+)\.htm", ref)[1], "nombre": n, "antes": antes[1] if antes else "",
                      "publicada": iso(re.search(FECHA, nombre)), "ultima_reforma": iso(reforma and re.search(FECHA, reforma[0])),
                      "ultima_texto": ultima, "vigente": not re.search(r"Ley Abrogada", m[5], re.I), "nota": limpio(m[5]),
                      "reformas_url": urljoin(URL, ref), "pdf_url": urljoin(URL, pdf) if pdf else ""})
    return leyes


def bajar(cliente, anteriores=(), **_):
    return sorted(leer_pagina(cliente.pedir(URL, ("Última Reforma",), codificacion="cp1252").texto), key=lambda r: r["clave"])


def revisar(registros, anteriores, rev, hoy):
    revisar_comun(registros, anteriores, ("nombre", "reformas_url", "publicada"), rev, baja_max=0.05)
    rev.exige(280 <= len(registros) <= 400, f"hay {len(registros)} leyes; se esperan unas 320")
    rev.exige(any(r["clave"] == "cpeum" for r in registros), "falta la Constitución")
    rev.exige(all(r["ultima_reforma"] <= hoy[:10] for r in registros), "hay reformas con fecha futura")
