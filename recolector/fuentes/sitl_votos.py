"""Voto de cada persona en el Pleno. Un registro por persona, con sus votos por grupo.

Una votación se guarda solo si, grupo por grupo, el número de votos en cada sentido es igual al
que publica el estadístico oficial (`votaciones.jsonl`). Nunca se supone un voto.
"""
import re
from collections import Counter

from lxml import html

from .. import almacen
from ..calidad import revisar_comun
from ..red import ErrorDescarga
from ..texto import limpio, llano

NOMBRE = "votos"
BASE = "https://sitl.diputados.gob.mx/LXVI_leg/"
SIN_BITACORA = ("votos",)      # cada votación cambia a 500 personas: ya queda en votaciones.jsonl
POR_CORRIDA = 60               # votaciones nuevas por corrida; las demás esperan a la siguiente
PARTIDOS = {"PRI": 1, "PAN": 3, "PT": 4, "PVEM": 5, "MC": 6, "IND": 9, "MORENA": 14}
LETRA = {"favor": "F", "contra": "C", "abstencion": "A", "solo_asistencia": "S", "ausente": "N"}
SENTIDOS = {"a favor": "F", "en contra": "C", "abstencion": "A", "ausente": "N"}


def leer_ligas(texto):
    """{grupo: número de partido} según la propia página de la votación."""
    return {limpio(a.text_content()): m[1] for a in html.fromstring(texto).iter("a")
            if (m := re.search(r"listados_votacionesnplxvi\.php\?partidot=(\d+)", a.get("href") or ""))}


def leer_lista(texto):
    """[(id, nombre, letra)] de un grupo en una votación."""
    filas = []
    for tr in html.fromstring(texto).iter("tr"):
        tds = [t for t in tr if t.tag == "td"]
        liga = tr.xpath("./td//a[contains(@href,'iddipt=')]")
        if len(tds) != 3 or len(liga) != 1:
            continue
        s = llano(limpio(tds[2].text_content()))
        letra = SENTIDOS.get(s) or ("S" if "asistencia" in s else f"?{s}")
        filas.append((re.search(r"iddipt=(\d+)", liga[0].get("href"))[1], limpio(liga[0].text_content()), letra))
    return filas


def completas(personas):
    return {v for p in personas for votos in p["votos"].values() for v in votos}


def bajar(cliente, anteriores=(), datos=None, **_):
    personas = {a["clave"]: {**a, "votos": {g: dict(v) for g, v in a["votos"].items()}} for a in anteriores}
    votaciones = [v for v in almacen.leer(datos / "votaciones.jsonl") if v["cuadra"]]
    listas = completas(anteriores)
    # Primero lo más reciente
    faltan = sorted((v for v in votaciones if v["clave"] not in listas), key=lambda v: (v["fecha"], int(v["clave"])))[::-1]
    for v in faltan[:POR_CORRIDA]:
        filas, mal = [], ""
        try:
            grupos = [g for g, n in v["grupos"].items() if n["total"]]
            numeros = dict(PARTIDOS)
            if set(grupos) - set(numeros):
                numeros = leer_ligas(cliente.pedir(v["url"], ("GRUPO PARLAMENTARIO",)).texto)
            for g in grupos:
                url = f"{BASE}listados_votacionesnplxvi.php?partidot={numeros[g]}&votaciont={v['clave']}"
                lista = leer_lista(cliente.pedir(url, ("Sentido del voto",)).texto)
                cuenta, oficial = Counter(x[2] for x in lista), {l: v["grupos"][g][c] for c, l in LETRA.items()}
                if cuenta != Counter({l: n for l, n in oficial.items() if n}):
                    mal = f"{g}: la lista da {dict(cuenta)} y el estadístico {oficial}"
                    break
                filas += [(g, *x) for x in lista]
            ids = [f[1] for f in filas]
            if not mal and len(ids) != len(set(ids)):
                mal = "una persona aparece dos veces"
        except (ErrorDescarga, KeyError) as e:
            mal = str(e)
        if mal:
            print(f"   votación {v['clave']} sin votos por persona: {mal}")
            continue
        for g, n, nombre, letra in filas:
            p = personas.setdefault(n, {"clave": n, "nombre": nombre, "votos": {}})
            p["votos"].setdefault(g, {})[v["clave"]] = letra
    return sorted(personas.values(), key=lambda r: int(r["clave"]))


def revisar(registros, anteriores, rev, hoy):
    revisar_comun(registros, anteriores, ("nombre", "votos"), rev)
    perdidas = completas(anteriores) - completas(registros)
    rev.exige(not perdidas, f"se perdieron votaciones que ya se tenían: {sorted(perdidas)[:5]}")
