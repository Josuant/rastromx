"""anterior.json: las iniciativas de la LXV Legislatura (2021-2024) para su buscador aparte, anterior.html.

No se suman a datos.js ni a ningún conteo. anterior_hoy.json dice cuáles tienen una parecida en la legislatura actual;
va aparte porque cambia con la corrida diaria y lo demás no.
"""
from collections import defaultdict

from . import archivo, temas

ORIGEN = {"Senadores": "Senado", "Congresos Locales": "Congreso Local", "Dip. sin Partido": "Independiente"}      # como en datos.js
GACETA, SITL = "https://gaceta.diputados.gob.mx/", archivo.BASE + "cuadros_comparativos/"


def corta(url, base):
    return (url or "").replace(base, "~")


def armar(datos, nombre, titulo):
    """Las más recientes primero. `c` y `m` son posiciones en `com` y `temas`; «~» abrevia el inicio de los enlaces."""
    filas = archivo.leer(datos)
    com, reglas = sorted({c for r in filas for c in r["comisiones"]}), temas.reglas()
    donde, orden = {c: i for i, c in enumerate(com)}, {t["clave"]: i for i, t in enumerate(reglas)}
    return {"consulta": archivo.CONSULTADO, "gaceta": GACETA, "sitl": SITL, "com": com, "temas": [[t["clave"], t["nombre"]] for t in reglas],
            "i": [{"k": r["clave"].split("/")[-1], "t": titulo(r["titulo"]), "a": nombre(r["autor"]), "o": ORIGEN.get(r["origen"], r["origen"]),
                   "f": r["fecha"], "s": r["estatus"], "c": [donde[c] for c in r["comisiones"]], "r": r["sinopsis"] or "",
                   "g": corta(r["gaceta_url"], GACETA), "u": corta(r["pdf_url"], SITL),
                   "m": [orden[t] for t in temas.clasifica(r["titulo"], r["sinopsis"] or "", reglas)]} for r in reversed(filas)]}


def en_la_actual(previas, registros, clave_sitio):
    """{expediente anterior: [[clave actual, fecha, estatus, 1 si es la misma persona o grupo]]}"""
    salida = defaultdict(list)
    for r in registros:
        if x := previas.get(r["clave"]):
            salida[x["k"].split("/")[-1]].append([clave_sitio(r), r["fecha"], r["estatus"], x.get("m", 0)])
    return {k: sorted(v, key=lambda x: (x[1], x[0])) for k, v in sorted(salida.items())}
