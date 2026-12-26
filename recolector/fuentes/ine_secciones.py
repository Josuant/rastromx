"""Catálogo del INE: a qué distrito federal pertenece cada sección electoral y cada municipio.

Cambia pocas veces al año, así que no corre a diario: `python -m recolector secciones`.
"""
import json
from collections import defaultdict
from urllib.parse import quote

from ..calidad import revisar_comun

NOMBRE = "secciones"
OCASIONAL = True
API = "https://cartografia.ine.mx/api/v1"
MESES = "ene feb mar abr may jun jul ago sep oct nov dic".split()
CABEZA = "ENTIDAD|NOMBRE ENTIDAD|DISTRITO|MUNICIPIO|NOMBRE MUNICIPIO|SECCION|TIPO"


def elegir(archivos):
    """El catálogo nacional en texto con el corte más reciente."""
    op = [a for a in archivos if a["entidad"] is None and a["formato"] == "txt"]
    return max(op, key=lambda a: (a["corte"], MESES.index(a["corte_mes"][:3].lower())))


def leer_catalogo(texto, corte=""):
    filas = texto.replace("\r", "").strip().split("\n")
    if filas[0].strip() != CABEZA:
        raise ValueError(f"el catálogo cambió de columnas: {filas[0][:120]}")
    entidades = defaultdict(lambda: {"secciones": {}, "municipios": defaultdict(set)})
    for f in filas[1:]:
        e, nombre, d, _, municipio, s, _ = f.split("|")
        x = entidades[int(e)]
        x["nombre"] = nombre
        if x["secciones"].setdefault(int(s), int(d)) != int(d):
            raise ValueError(f"la sección {s} de {nombre} aparece en dos distritos")
        x["municipios"][municipio].add(int(d))
    salida = []
    for e, x in sorted(entidades.items()):
        tramos = []          # [desde, hasta, distrito, desde, hasta, distrito…]
        for s, d in sorted(x["secciones"].items()):
            if tramos and tramos[-2] == s - 1 and tramos[-1] == d:
                tramos[-2] = s
            else:
                tramos += [s, s, d]
        salida.append({"clave": str(e), "nombre": x["nombre"], "corte": corte, "total": len(x["secciones"]),
                       "distritos": len(set(x["secciones"].values())), "secciones": tramos,
                       "municipios": {m: sorted(ds) for m, ds in sorted(x["municipios"].items())}})
    return salida


def bajar(cliente, anteriores=(), **_):
    lista = cliente.pedir(f"{API}/productos/archivos?producto=Csecc&limit=5000", ("Secciones",), cierre="]")
    a = elegir(json.loads(lista.texto))
    liga = json.loads(cliente.pedir(f"{API}/descargas/url?ruta={quote(a['path'] + a['archivo'])}", ("url",), cierre="}").texto)
    texto = cliente.pedir(liga["url"], (CABEZA,), codificacion="latin-1", cierre="").texto
    return leer_catalogo(texto, f"{a['corte_mes']} {a['corte']}")


def revisar(registros, anteriores, rev, hoy):
    revisar_comun(registros, anteriores, ("nombre", "secciones", "municipios"), rev)
    rev.exige(len(registros) == 32, f"hay {len(registros)} entidades")
    rev.exige(sum(r["distritos"] for r in registros) == 300, "los distritos no suman 300")
    rev.exige(sum(r["total"] for r in registros) > 65000, "faltan secciones")
