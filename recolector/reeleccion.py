"""Cartas de intención de reelección. El sitio de la Cámara rechaza consultas automáticas: se lee una página
guardada a mano desde el navegador (Ctrl+S, «Página web, un solo archivo»).

    python -m recolector.reeleccion pagina.mht
"""
import argparse
import email
import re
import sys
from collections import Counter, defaultdict
from html import unescape
from pathlib import Path

from . import almacen
from .texto import llano

MESES = {m: i for i, m in enumerate("enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(), 1)}
COLUMNAS = ("numero", "nombre", "grupo", "entidad", "distrito_o_circunscripcion", "eleccion", "fecha", "situacion")


def fecha(s):
    m = re.search(r"(\d{1,2}) de ([a-z]+) del? (\d{4})", s.lower())
    if not m or m[2] not in MESES:
        raise ValueError(f"no se entiende la fecha: {s!r}")
    return f"{m[3]}-{MESES[m[2]]:02d}-{int(m[1]):02d}"


def pagina(crudo):
    """El HTML dentro de un .mht, o el archivo tal cual si ya es HTML."""
    if b"multipart/related" not in crudo[:4000]:
        return crudo.decode("utf-8")
    partes = [p.get_payload(decode=True) for p in email.message_from_bytes(crudo).walk() if p.get_content_type() == "text/html"]
    return max(partes, key=len).decode("utf-8")


def leer(html):
    """Una carta por registro. Si algo no cuadra se detiene: una lista a medias acusaría a quien sí avisó."""
    limpia = lambda s: " ".join(unescape(re.sub(r"<!--.*?-->|<[^>]+>", " ", s, flags=re.S)).split())
    act = re.search(r"Actualizado el (\d{1,2} de \w+ del? \d{4})", limpia(html))
    if not act:
        raise ValueError("la página no dice cuándo se actualizó")
    filas = [[limpia(c) for c in re.findall(r"<t[dh]\b.*?</t[dh]>", tr, re.S)] for tr in re.findall(r"<tr\b.*?</tr>", html, re.S)]
    filas = [f for f in filas if f and f[0].isdigit()]
    if not filas or [int(f[0]) for f in filas] != list(range(1, len(filas) + 1)):
        raise ValueError("la numeración no va de corrido: falta parte de la lista")
    salida = []
    for f in filas:
        r = dict(zip(COLUMNAS, f))
        if len(f) < len(COLUMNAS) or not r["nombre"] or not r["grupo"]:
            raise ValueError(f"renglón incompleto: {f}")
        salida.append({"nombre": r["nombre"], "grupo": r["grupo"], "entidad": r["entidad"], "eleccion": r["eleccion"].lower(),
                       "distrito_o_circunscripcion": int(re.sub(r"\D", "", r["distrito_o_circunscripcion"])),
                       "fecha": fecha(r["fecha"]), "situacion": r["situacion"], "lista": fecha(act[1])})
    if repetidos := [n for n, c in Counter(llano(r["nombre"]) for r in salida).items() if c > 1]:
        raise ValueError(f"nombres repetidos: {repetidos}")
    return salida


def por_persona(cartas, personas):
    """{id: carta} si las palabras del nombre son las mismas y no hay dos personas así. Lo demás queda sin unir."""
    ids = defaultdict(list)
    for p in personas:
        ids[" ".join(sorted(llano(p["n"]).split()))].append(p["id"])
    unidas = ((ids.get(" ".join(sorted(llano(c["nombre"]).split())), []), c) for c in cartas)
    return {i[0]: c for i, c in unidas if len(i) == 1}


def main(argv=None):
    p = argparse.ArgumentParser(prog="recolector.reeleccion")
    p.add_argument("archivo", type=Path)
    p.add_argument("--datos", default="datos", type=Path)
    a = p.parse_args(argv)
    ahora = leer(pagina(a.archivo.read_bytes()))
    ruta = a.datos / "reeleccion.jsonl"
    antes = almacen.leer(ruta)
    if antes and ahora[0]["lista"] < antes[0]["lista"]:
        raise SystemExit(f"esta página es anterior a la guardada ({antes[0]['lista']})")
    nombres = lambda l: {llano(c["nombre"]): c["nombre"] for c in l}
    v, n = nombres(antes), nombres(ahora)
    almacen.guardar(ruta, ahora)
    print(f"{len(ahora)} cartas al {ahora[0]['lista']}. Nuevas: {len(n.keys() - v.keys())}. Ya no están: {', '.join(v[k] for k in v.keys() - n.keys()) or 'ninguna'}")


if __name__ == "__main__":
    sys.exit(main())
