"""Asistencia de cada persona a cada sesión del Pleno, con el motivo que registra la Cámara.

Una sesión se guarda solo si en todos los grupos la lista de nombres da los mismos totales que
publica la propia página. Nunca se supone una asistencia ni una falta.
"""
import re
from collections import Counter

from lxml import html

from .. import almacen
from ..calidad import revisar_comun
from ..red import ErrorDescarga
from ..texto import limpio, llano
from .sitl_votos import BASE, PARTIDOS, completas

NOMBRE = "asistencias"
SIN_BITACORA = ("votos",)
POR_CORRIDA = 60
MINIMO = 400          # personas con registro; menos que eso es una página incompleta
LETRA = {"asistencia": "A", "cedula": "C", "oficial comision": "O", "permiso mesa directiva": "P",
         "justificada": "J", "inasistencia": "I", "no presente en votaciones": "V"}
TOTALES = {"asistencias por sistema": "A", "cedulas": "C", "comisiones oficiales": "O", "permisos de mesa directiva": "P",
           "inasistencias justificadas": "J", "inasistencias": "I", "no presente en votaciones": "V"}


def leer_lista(texto):
    """([(id, nombre, letra)], {letra: total que publica la página})"""
    filas, totales = [], {}
    for tr in html.fromstring(texto).iter("tr"):
        if tr.xpath(".//tr"):
            continue
        tds = [limpio(t.text_content()) for t in tr if t.tag == "td"]
        m = re.search(r"iddipt=(\d+)", " ".join(tr.xpath(".//a/@href")))
        if m and len(tds) == 3:
            filas.append((m[1], tds[1], LETRA.get(llano(tds[2]), f"?{tds[2]}")))
        for t in tds:
            if (x := re.fullmatch(r"([^:]+): ?(\d+)", t)) and llano(x[1]) in TOTALES:
                totales[TOTALES[llano(x[1])]] = int(x[2])
    return filas, totales


def bajar(cliente, anteriores=(), datos=None, **_):
    # Misma forma que los votos por persona: {grupo: {sesión: letra}}
    personas = {a["clave"]: {**a, "votos": {g: dict(v) for g, v in a["votos"].items()}} for a in anteriores}
    listas = completas(anteriores)
    faltan = sorted((s for s in almacen.leer(datos / "sesiones.jsonl") if s["clave"] not in listas),
                    key=lambda s: (s["fecha"], int(s["clave"])))[::-1]
    for s in faltan[:POR_CORRIDA]:
        filas, mal = [], ""
        try:
            for g, n in PARTIDOS.items():
                url = f"{BASE}listados_asistenciasnplxvi.php?partidot={n}&sesiont={s['clave']}"
                lista, totales = leer_lista(cliente.pedir(url, ("LISTADO DE ASISTENCIAS", "Inasistencias")).texto)
                if len(totales) != len(TOTALES) or Counter(x[2] for x in lista) != Counter({k: v for k, v in totales.items() if v}):
                    mal = f"{g}: la lista da {dict(Counter(x[2] for x in lista))} y la página {totales}"
                    break
                filas += [(g, *x) for x in lista]
            ids = [f[1] for f in filas]
            if not mal and len(ids) != len(set(ids)):
                mal = "una persona aparece dos veces"
            if not mal and len(ids) < MINIMO:
                mal = f"solo hay {len(ids)} personas"
        except ErrorDescarga as e:
            mal = str(e)
        if mal:
            print(f"   sesión {s['clave']} ({s['fecha']}) sin asistencias: {mal}", flush=True)
            continue
        for g, n, nombre, letra in filas:
            p = personas.setdefault(n, {"clave": n, "nombre": nombre, "votos": {}})
            p["votos"].setdefault(g, {})[s["clave"]] = letra
    return sorted(personas.values(), key=lambda r: int(r["clave"]))


def revisar(registros, anteriores, rev, hoy):
    revisar_comun(registros, anteriores, ("nombre", "votos"), rev)
    perdidas = completas(anteriores) - completas(registros)
    rev.exige(not perdidas, f"se perdieron sesiones que ya se tenían: {sorted(perdidas)[:5]}")
