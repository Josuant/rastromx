"""Las tablas de datos.html: que el diccionario describa lo que hay y que nada se pierda al pasar a CSV."""
import csv
import io
import json
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).parent.parent
TABLAS = {t["k"]: t for g in json.loads((RAIZ / "diccionario.json").read_text(encoding="utf-8"))["grupos"] for t in g["tablas"]}
ARMA = """const fs=require('fs'),{tablas}=require('./tablas.js'),t=JSON.parse(process.argv[1]);
process.stdout.write(tablas.csv(t,t.archivos.map(a=>tablas.leer(fs.readFileSync('datos/'+a+'.jsonl','utf8'))),JSON.parse(fs.readFileSync('datos/correcciones.json'))).csv)"""


def datos(archivo):
    return [json.loads(l) for l in (RAIZ / "datos" / f"{archivo}.jsonl").read_text(encoding="utf-8").splitlines()]


def tabla(k):
    r = subprocess.run(["node", "-e", ARMA, json.dumps(TABLAS[k])], cwd=RAIZ, capture_output=True, check=True)
    return list(csv.DictReader(io.StringIO(r.stdout.decode("utf-8-sig"), newline="")))


@pytest.mark.parametrize("k", ["iniciativas", "proposiciones", "minutas", "dictamenes", "decretos", "diputaciones", "movimientos", "reeleccion", "leyes"])
def test_una_fila_por_registro_con_todas_sus_columnas(k):
    origen, filas = datos(TABLAS[k]["archivos"][0]), tabla(k)
    assert len(filas) == len(origen)
    assert set(origen[0]) <= set(filas[0])      # un campo nuevo en los datos obliga a explicarlo
    igual = "nombre" if k == "reeleccion" else "clave"
    assert [f[igual] for f in filas] == [r[igual] for r in origen]


def test_los_votos_suman_lo_mismo_que_cada_votacion():
    suma = {}
    for v in tabla("votos"):
        suma[v["votacion"], v["voto"]] = suma.get((v["votacion"], v["voto"]), 0) + 1
    for v in tabla("votaciones"):
        for col, voto in (("favor", "A favor"), ("contra", "En contra"), ("abstencion", "Abstención"), ("ausente", "Ausente")):
            assert int(v[col]) == suma.get((v["clave"], voto), 0)


def test_dictamenes_traen_claves_de_iniciativas_y_se_marcan_las_correcciones():
    ini = {r["clave"]: r for r in tabla("iniciativas")}
    ligadas = [c for d in tabla("dictamenes") for c in d["iniciativas"].split("; ") if c]
    assert ligadas and set(ligadas) <= set(ini)
    assert ini["1PO3/0369-1PO3-26"]["fecha"] == "2026-09-08" and ini["1PO3/0369-1PO3-26"]["corregido"] == "fecha"


@pytest.mark.parametrize("k", ["votaciones_por_grupo", "asistencias", "comisiones", "secciones"])
def test_las_tablas_largas_salen_completas(k):
    filas = tabla(k)
    assert filas and set(filas[0]) == {c[0] for c in TABLAS[k]["col"]}
    if k == "secciones":
        assert len(filas) == len({(f["entidad"], f["seccion"]) for f in filas})
