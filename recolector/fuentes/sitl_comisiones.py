"""Comisiones ordinarias: quién preside, quiénes son secretarios y quiénes integran."""
import re

from lxml import html

from ..calidad import revisar_comun
from ..texto import limpio, llano

NOMBRE = "comisiones"
BASE = "https://sitl.diputados.gob.mx/LXVI_leg/"
CARGOS = {"presidencia": "presidencia", "secretaria": "secretaria", "integrantes": "integrante"}


def leer_listado(texto):
    return {re.search(r"comt=(\d+)", a.get("href"))[1]: limpio(a.text_content())
            for a in html.fromstring(texto).iter("a")
            if re.search(r"integrantes_de_comisionlxvi\.php\?comt=\d+", a.get("href") or "") and limpio(a.text_content())}


def leer_integrantes(texto):
    """[(cargo, id, nombre, grupo)]; una vacante va con id vacío."""
    filas, cargo = [], ""
    for tr in html.fromstring(texto).iter("tr"):
        if tr.xpath(".//tr"):
            continue
        tds = [limpio(t.text_content()) for t in tr if t.tag == "td"]
        if len(tds) == 1 and llano(tds[0]) in CARGOS:
            cargo = CARGOS[llano(tds[0])]
        elif len(tds) == 5 and cargo:
            m = re.search(r"dipt=(\d+)", " ".join(tr.xpath(".//a/@href")))
            if m or tds[0].lower().startswith("vacante"):
                filas.append((cargo, m[1] if m else "", tds[0], tds[1]))
    return filas


def bajar(cliente, anteriores=(), **_):
    lista = leer_listado(cliente.pedir(BASE + "listado_de_comisioneslxvi.php?tct=1", ("Listado de Comisiones",)).texto)
    salida = []
    for n, nombre in lista.items():
        url = f"{BASE}integrantes_de_comisionlxvi.php?comt={n}"
        filas = leer_integrantes(cliente.pedir(url, ("PRESIDENCIA",)).texto)
        por = {c: [{"id": i, "nombre": x, "grupo": g} for cargo, i, x, g in filas if cargo == c] for c in CARGOS.values()}
        salida.append({"clave": n, "nombre": nombre, "presidencia": por["presidencia"],
                       "secretarias": por["secretaria"], "integrantes": por["integrante"], "url": url})
    return sorted(salida, key=lambda r: int(r["clave"]))


def revisar(registros, anteriores, rev, hoy):
    revisar_comun(registros, anteriores, ("nombre", "integrantes"), rev, baja_max=0.05)
    rev.exige(40 <= len(registros) <= 70, f"hay {len(registros)} comisiones; se esperan unas 50")
    sin = [r["nombre"] for r in registros if not any(p["id"] for p in r["presidencia"])]
    rev.avisa(not sin, f"sin presidencia: {', '.join(sin)}")
