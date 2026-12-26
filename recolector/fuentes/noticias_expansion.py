"""Titulares de Expansión Política, de los canales RSS que ofrece para mostrarlos en otros sitios.

https://expansion.mx/canales-rss
Del texto de cada nota solo se guardan los números que sirven para ligarla con una votación. El texto no se guarda.
"""
import re
from datetime import timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape

from lxml import etree

from ..calidad import revisar_comun
from ..texto import limpio, llano

NOMBRE = "noticias"
ACCESORIA = True        # si falla, los datos oficiales se actualizan igual
SIN_BITACORA = ("favor", "numeros")
MEDIO = "Expansión Política"
SITIO = "https://politica.expansion.mx/"
CANALES = (SITIO + "rss/congreso", SITIO + "rss")      # el primero va completo a la portada; del general solo interesan las que citan votos
CENTRO = timezone(timedelta(hours=-6))


def cifras(texto):
    """(los que parecen votos a favor, todos los números de hasta tres cifras)"""
    t = " " + re.sub(r"[^a-zñ0-9]+", " ", llano(texto)) + " "
    favor = {int(n) for n in re.findall(r"(?<= )(\d{1,3}) (?:votos|a favor|diputad)", t)}
    return sorted(favor), sorted({int(n) for n in re.findall(r"(?<= )(\d{1,3})(?= )", t)})


def nota(titulo, enlace, fecha, texto):
    favor, numeros = cifras(titulo + " " + texto)
    return {"clave": enlace, "titulo": titulo, "medio": MEDIO, "fecha": fecha, "congreso": enlace.startswith(SITIO + "congreso/"),
            "favor": favor, "numeros": numeros if favor else []}


def leer_canal(texto):
    raiz = etree.fromstring(texto.encode("utf-8"), etree.XMLParser(resolve_entities=False, no_network=True))
    salida = []
    for i in raiz.iter("item"):
        dice = lambda c: i.findtext(c) or ""
        cuerpo = unescape(dice("{http://purl.org/rss/1.0/modules/content/}encoded"))
        titulo, enlace = limpio(unescape(dice("title"))), dice("link").strip()
        if titulo and enlace.startswith(SITIO):
            fecha = parsedate_to_datetime(dice("pubDate")).astimezone(CENTRO).date().isoformat()
            salida.append(nota(titulo, enlace, fecha, dice("description") + " " + re.sub(r"<[^>]+>", " ", cuerpo)))
    return salida


def bajar(cliente, anteriores=(), **_):
    """El canal solo trae las más recientes: se suman a las que ya había."""
    todas = {r["clave"]: r for r in anteriores}
    for url in CANALES:
        for n in leer_canal(cliente.pedir(url, ("<item>",), cierre="</rss>").texto):
            if n["congreso"] or n["favor"]:
                todas[n["clave"]] = n
    return sorted(todas.values(), key=lambda r: (r["fecha"], r["clave"]))


def revisar(registros, anteriores, rev, hoy):
    revisar_comun(registros, anteriores, ("titulo", "fecha"), rev)
    rev.exige(all(r["fecha"] <= hoy for r in registros), "hay notas con fecha futura")
    rev.exige(all(len(r["titulo"]) <= 300 for r in registros), "un título es demasiado largo para serlo")
