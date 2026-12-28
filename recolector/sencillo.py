"""Los resúmenes hechos con IA («En palabras sencillas») que acompañan al resumen oficial.

Se guardan en datos/resumenes_ia.jsonl, ya revisados. Aquí solo se decide cuáles se pueden publicar hoy: si cambió el
resumen oficial o el documento con que se escribió uno, deja de mostrarse hasta que se haga y se revise de nuevo.
"""
import hashlib

from . import almacen
from .prueba_ia import lee_datos, ruta_texto


def huella(r, texto):
    """Con qué se escribió. Sin el texto completo, solo el título y el resumen oficial."""
    return hashlib.sha256("\n".join((r["titulo"], r["sinopsis"], texto)).encode()).hexdigest()[:16]


def armar(datos, clave_sitio):
    """{clave del sitio: {q: qué propone, t: según el texto, d: lo que dedujo, n: qué no aclara}}"""
    guardados = {x["clave"]: x for x in almacen.leer(datos / "resumenes_ia.jsonl")}
    if not guardados:
        return {}
    regs, textos = lee_datos(datos, guardados)
    salida = {}
    for r in regs:
        x = guardados[r["clave"]]
        if x["huella"] == huella(r, textos.get(ruta_texto(r), "")):
            y = {"q": x["resumen"], "t": [e["efecto"] for e in x["efectos"]], "d": x["consecuencias"], "n": x["no_aclara"]}
            salida[clave_sitio(r)] = {k: v for k, v in y.items() if v}
    return salida
