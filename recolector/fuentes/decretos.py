"""Decretos de la legislatura ya publicados en el DOF, con su proceso legislativo completo en PDF.

Los lleva la biblioteca de la Cámara. Sirve para dos cosas: completar la fecha del DOF cuando el SITL no la
trae y enlazar el expediente de cada decreto (iniciativa, dictámenes de ambas cámaras, votaciones y decreto).
"""
import re
from urllib.parse import urljoin

from lxml import html

from ..calidad import revisar_comun
from ..texto import limpio

NOMBRE = "decretos"
ACCESORIA = True      # si un día falla, lo demás se publica igual
URL = "https://www.diputados.gob.mx/sedia/biblio/prog_leg/prog_leg_LXVI.htm"
FILA = re.compile(r"(\d{3}) (.+?) ?Fecha de Publicación: ?DOF (\d\d)-(\d\d)-(\d{4})\b")


def leer_pagina(texto):
    decretos = []
    for tr in html.fromstring(texto).iter("tr"):
        m = None if tr.xpath(".//tr") else FILA.match(limpio(tr.text_content()))
        if not m:
            continue
        pdf = next((h for h in tr.xpath(".//a/@href") if h.lower().endswith(".pdf")), "")
        decretos.append({"clave": m[1], "titulo": m[2], "fecha": f"{m[5]}-{m[4]}-{m[3]}", "proceso_url": urljoin(URL, pdf) if pdf else ""})
    return decretos


def bajar(cliente, anteriores=(), **_):
    return sorted(leer_pagina(cliente.pedir(URL, ("Fecha de Publicaci",), codificacion="cp1252").texto), key=lambda r: r["clave"])


def revisar(registros, anteriores, rev, hoy):
    revisar_comun(registros, anteriores, ("titulo", "fecha"), rev, baja_max=0.05)
    rev.exige(all("2024-09-01" <= r["fecha"] <= hoy[:10] for r in registros), "hay decretos con fecha fuera de la legislatura")
