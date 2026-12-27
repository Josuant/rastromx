"""python -m recolector.archivo — baja las iniciativas de la legislatura anterior (LXV, 2021-2024). Se corre una sola vez.

Esa legislatura ya terminó: no entra en la corrida diaria, en el buscador principal ni en ningún conteo. Sirve para decir
en la ficha si ya se había propuesto algo parecido (antecedentes.py) y para su propio buscador (anterior.py).
"""
import argparse
import gzip
import json
import sys
from pathlib import Path

from . import almacen
from .fuentes.sitl_iniciativas import CABECERA, ESTATUS, ORIGENES, PaginaRara, leer_pagina, poner_claves
from .red import Cliente

BASE = "https://sitl.diputados.gob.mx/LXV_leg/"
CONSULTA = BASE + "iniciativas_con_cclxv.php?filit={o}&pert=0&edot=T&comt=0"
CONSULTADO = "2026-12-27"      # cuándo se bajó; se cambia si se vuelve a correr
DESDE, HASTA = "2021-09-01", "2024-08-31"
CAMPOS = ("clave", "titulo", "autor", "origen", "fecha", "comisiones", "estatus", "sinopsis", "gaceta_url", "pdf_url")


def ruta(datos):
    return datos / "archivo" / "iniciativas_lxv.jsonl.gz"


def leer(datos):
    if not ruta(datos).exists():
        return []
    with gzip.open(ruta(datos), "rt", encoding="utf-8") as f:
        return [json.loads(l) for l in f]


def armar(paginas, total):
    """Junta las páginas de cada origen. Si no suman lo que dice la consulta general, no se guarda nada."""
    filas = [f for p in paginas for f in leer_pagina(p, BASE)]
    if len(filas) != total:
        raise PaginaRara(f"por origen suman {len(filas)} y la consulta general trae {total}")
    raros = {f["estatus"] for f in filas} - ESTATUS
    fuera = [f["titulo"] for f in filas if not DESDE <= (f["fecha"] or "") <= HASTA]
    if raros or fuera:
        raise PaginaRara(f"estatus desconocidos: {sorted(raros)}; fuera de la legislatura: {fuera[:3]}")
    poner_claves(filas)
    filas.sort(key=lambda f: (f["fecha"], f["clave"]))
    return [{c: f[c] for c in CAMPOS} for f in filas]


def main(argv=None):
    p = argparse.ArgumentParser(prog="recolector.archivo", description=__doc__)
    p.add_argument("--datos", default="datos", type=Path)
    a = p.parse_args(argv)
    cliente = Cliente()
    total = cliente.pedir(CONSULTA.format(o=""), CABECERA).texto.count("Iniciante:")
    filas = armar([cliente.pedir(CONSULTA.format(o=o), CABECERA).texto for o in ORIGENES], total)
    cuerpo = "".join(json.dumps(f, ensure_ascii=False, separators=(",", ":")) + "\n" for f in filas)
    almacen._escribir(ruta(a.datos), gzip.compress(cuerpo.encode(), 9, mtime=0))
    print(f"{len(filas)} iniciativas en {ruta(a.datos)}")


if __name__ == "__main__":
    sys.exit(main())
