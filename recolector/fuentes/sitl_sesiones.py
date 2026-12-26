"""Sesiones del Pleno de las que la Cámara ya publicó la asistencia: fecha y periodo."""
import json
import re

from lxml import html

from ..calidad import revisar_comun
from ..texto import fecha_iso, limpio

NOMBRE = "sesiones"
BASE = "https://sitl.diputados.gob.mx/LXVI_leg/"


def leer_periodos(texto):
    """{número: nombre} de los periodos con asistencias publicadas."""
    return {m[1]: limpio(a.text_content()).lstrip("- ") for a in html.fromstring(texto).iter("a")
            if (m := re.search(r"asistencias_diputados_calendario\w+\.php\?pert=(\d+)", a.get("href") or ""))}


def leer_calendario(texto, periodo):
    salida = []
    for td in html.fromstring(texto).xpath("//td[@data-links]"):
        fecha = fecha_iso(re.sub(r"\bde\b", " ", td.get("data-fecha")))
        for x in json.loads(td.get("data-links")):
            n = re.search(r"sesiont=(\d+)", x["href"])[1]
            salida.append({"clave": n, "fecha": fecha, "periodo": periodo, "url": BASE + x["href"]})
    return salida


def bajar(cliente, anteriores=(), **_):
    periodos = leer_periodos(cliente.pedir(BASE + "asistencias_diputados_todosnplxvi.php", ("periodo de sesiones",)).texto)
    salida = []
    for n, nombre in periodos.items():
        p = cliente.pedir(f"{BASE}asistencias_diputados_calendarionplxvi.php?pert={n}", ("dia-sesion",))
        salida += leer_calendario(p.texto, nombre)
    return sorted(salida, key=lambda r: int(r["clave"]))


def revisar(registros, anteriores, rev, hoy):
    revisar_comun(registros, anteriores, ("fecha", "periodo"), rev, baja_max=0.02)
    rev.exige(all("2024-08-29" <= (r["fecha"] or "") <= hoy[:10] for r in registros), "hay sesiones con fecha imposible")
