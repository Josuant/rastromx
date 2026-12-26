"""noticias.json: los titulares de la portada y las notas que citan el resultado de una votación."""
from datetime import date

from . import almacen

PORTADA = 3
DIAS = 3        # hasta cuántos días después de la votación puede salir la nota


def cita(nota, votacion):
    """La nota dice los votos a favor y también los votos en contra, y salió ese día o los tres siguientes."""
    favor, contra = votacion["t"][:2]
    dias = (date.fromisoformat(nota["fecha"]) - date.fromisoformat(votacion["f"])).days
    return 0 <= dias <= DIAS and favor in nota["favor"] and (contra == 0 or contra in nota["numeros"])


def armar(datos, votaciones):
    notas = sorted(almacen.leer(datos / "noticias.jsonl"), key=lambda n: (n["fecha"], n["clave"]), reverse=True)
    corta = lambda n: [n["titulo"], n["clave"], n["medio"], n["fecha"]]
    ligadas = {v["id"]: [corta(n) for n in notas if cita(n, v)] for v in votaciones["v"]}
    return {"p": [corta(n) for n in notas if n["congreso"]][:PORTADA], "v": {k: l for k, l in ligadas.items() if l}}
