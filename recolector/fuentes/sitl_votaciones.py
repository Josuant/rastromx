"""Votaciones del Pleno con el resultado por grupo parlamentario."""
import re

from lxml import html

from ..calidad import revisar_comun
from ..texto import fecha_iso, limpio

NOMBRE = "votaciones"
BASE = "https://sitl.diputados.gob.mx/LXVI_leg/"
COLUMNAS = ("favor", "contra", "abstencion", "solo_asistencia", "ausente", "total")


def leer_periodos(texto):
    """Los periodos se leen de la página: así entran solos los que se abran después."""
    vistos = {}
    for a in html.fromstring(texto).iter("a"):
        m = re.search(r"votacionesxperiodonplxvi\.php\?pert=(\d+)", a.get("href") or "")
        if m:
            vistos[int(m[1])] = limpio(a.text_content())
    return vistos


def leer_lista(texto):
    filas, fecha = [], None
    for tr in html.fromstring(texto).iter("tr"):
        tds = [t for t in tr if t.tag == "td"]
        if len(tds) == 1 and fecha_iso(tds[0].text_content()) and len(limpio(tds[0].text_content())) < 30:
            fecha = fecha_iso(tds[0].text_content())
        elif len(tds) == 2:
            liga = tds[0].xpath(".//a/@href")
            m = re.search(r"votaciont=(\d+)", liga[0]) if liga else None
            if m:
                filas.append({"clave": m[1], "fecha": fecha, "asunto": limpio(tds[1].text_content())})
    return filas


def leer_resultado(texto):
    grupos, total = {}, None
    for tr in html.fromstring(texto).iter("tr"):
        tds = [limpio(t.text_content()) for t in tr if t.tag == "td"]
        if len(tds) == 7 and all(x.isdigit() for x in tds[1:]):
            fila = dict(zip(COLUMNAS, map(int, tds[1:])))
            if tds[0].upper() == "TOTAL":
                total = fila
            else:
                grupos[tds[0]] = fila
    return grupos, total


def bajar(cliente, anteriores=(), **_):
    # Una votación ya registrada no cambia: solo se pide el detalle de las nuevas
    listas = {a["clave"]: a for a in anteriores if a.get("cuadra")}
    salida = []
    periodos = leer_periodos(cliente.pedir(BASE + "votaciones_por_periodonplxvi.php", ("pert=",)).texto)
    for p, nombre in sorted(periodos.items()):
        lista = leer_lista(cliente.pedir(f"{BASE}votacionesxperiodonplxvi.php?pert={p}", ("Votaciones por periodo",)).texto)
        for v in lista:
            previo = listas.get(v["clave"])
            if previo:
                grupos, total = previo["grupos"], previo["total"]
            else:
                url = f"{BASE}estadistico_votacionnplxvi.php?votaciont={v['clave']}"
                grupos, total = leer_resultado(cliente.pedir(url, ("GRUPO PARLAMENTARIO",)).texto)
            suma = {c: sum(g[c] for g in grupos.values()) for c in COLUMNAS}
            salida.append({**v, "periodo": nombre, "total": total, "grupos": grupos,
                           "cuadra": bool(total) and suma == total,
                           "url": f"{BASE}estadistico_votacionnplxvi.php?votaciont={v['clave']}"})
    return sorted(salida, key=lambda r: (r["fecha"] or "", int(r["clave"])))


def revisar(registros, anteriores, rev, hoy):
    revisar_comun(registros, anteriores, ("fecha", "asunto", "total", "grupos"), rev)
    malas = [r["clave"] for r in registros if not r["cuadra"]]
    rev.exige(len(malas) <= len(registros) * 0.02, f"en {len(malas)} votaciones la suma por grupo no da el total")
    rev.avisa(not malas, f"la suma por grupo no da el total: {malas[:8]}")
