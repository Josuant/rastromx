"""Votaciones del Senado según el expediente de cada decreto publicado (biblioteca de la Cámara).

Cada expediente se lee una vez: son definitivos. El acta solo se busca cuando la portada no coincide con el SITL.
"""
from .. import almacen, destino, senado
from ..calidad import revisar_comun
from ..pdf_remoto import hojas
from ..red import ErrorDescarga

NOMBRE = "senado"
ACCESORIA = True
SIN_BITACORA = ("acta",)
ACTAS_POR_DIA = 12      # cada una son decenas de hojas; las que falten, mañana
HOJAS_ACTA = 200


def leer_portada(cliente, url):
    texto = []
    for i, t in enumerate(hojas(cliente, url)):
        if i == 4 or i and "PROCESO" not in t and "votos" not in t:
            break
        texto.append(t)
    return [list(x) for x in senado.de_portada(" ".join(texto))]


def leer_acta(cliente, url, buscadas):
    """Los resultados leídos en el Senado, de atrás para adelante, hasta hallar la votación en lo general buscada."""
    vistos, siguiente = [], ""
    try:
        for i, t in enumerate(hojas(cliente, url, del_final=True, tope=24 << 20)):
            if i == HOJAS_ACTA:
                break
            # Con el principio de la hoja que sigue: el resultado puede quedar partido entre dos
            for n, general in senado.de_acta(t + " " + siguiente[:600]):
                if [n, general] not in vistos:
                    vistos.append([n, general])
                if general and any(senado.misma(n, b) for b in buscadas):
                    return vistos
            siguiente = t
    except ErrorDescarga as e:
        if "MB" not in str(e) and "entero" not in str(e):
            raise
    return vistos


def bajar(cliente, anteriores=(), datos=None, **_):
    ya = {r["clave"]: r for r in anteriores}
    decretos = [d for d in almacen.leer(datos / "decretos.jsonl") if d["proceso_url"]]
    salida = []
    for d in decretos:
        r = ya.get(d["clave"])
        if not r or r["proceso_url"] != d["proceso_url"]:
            try:
                r = {"clave": d["clave"], "proceso_url": d["proceso_url"], "portada": leer_portada(cliente, d["proceso_url"]), "acta": None}
            except Exception as e:      # un PDF roto no detiene a los demás; se intenta otra vez mañana
                print(f"   {d['clave']}: {type(e).__name__}: {e}")
                if d["clave"] not in ya:
                    continue
                r = ya[d["clave"]]
        salida.append(dict(r))
    dictamenes = almacen.leer(datos / "dictamenes.jsonl")
    sitl = {x["dp"]: senado.del_sitl(d["proceso"]) for d, x in zip(dictamenes, destino.armar(dictamenes, decretos)) if x["dp"]}
    faltan = 0
    for r in salida:
        dos = sitl.get(r["proceso_url"], []), [tuple(x) for x in r["portada"]]
        if r["acta"] is None and faltan < ACTAS_POR_DIA and senado.pide_acta(*dos):
            faltan += 1
            try:
                r["acta"] = leer_acta(cliente, r["proceso_url"], [senado.ultima(x)[1][0] for x in dos])
            except Exception as e:
                print(f"   acta de {r['clave']}: {type(e).__name__}: {e}")
    return salida


def releer(cliente, guardados, portadas=3):
    """Vuelve a leer las últimas portadas y el acta más corta: deben decir lo mismo que lo guardado."""
    mal = []
    muestra = [r for r in guardados if r["portada"]][-portadas:]
    actas = [r for r in guardados if r["acta"] and r["acta"][-1][1]]
    for r in muestra:
        if leer_portada(cliente, r["proceso_url"]) != r["portada"]:
            mal.append(f"la portada del expediente {r['clave']} ya no se lee igual")
    for r in sorted(actas, key=lambda r: len(r["acta"]))[:1]:
        if leer_acta(cliente, r["proceso_url"], [r["acta"][-1][0]]) != r["acta"]:
            mal.append(f"el acta del expediente {r['clave']} ya no se lee igual")
    if not muestra or not actas:
        mal.append("no hay expedientes guardados para probar la lectura")
    return mal


def revisar(registros, anteriores, rev, hoy):
    revisar_comun(registros, anteriores, ("proceso_url",), rev, baja_max=0.05)
    rev.exige(sum(bool(r["portada"]) for r in registros) >= len(registros) * 0.8, "muchas portadas sin votación del Senado: pudo cambiar el formato")
