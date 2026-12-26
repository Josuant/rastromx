"""python -m recolector.publicar — arma datos.js para el sitio a partir de datos/iniciativas.jsonl.

Mismos campos que ya usa el sitio, pero sin recortes. Las reglas de título y tema
vienen de gen_index6.py (Hermes) para que lo ya publicado no cambie de sentido.
La sinopsis se queda en datos/: publicarla triplicaría el peso de la página y
cambiaría lo que encuentra la búsqueda.
"""
import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

from . import almacen
from .texto import limpio

PARTIDOS = {"MORENA", "PAN", "PRI", "PVEM", "PT", "MC"}
ORIGEN = {"Senadores": "Senador", "Ejecutivo": "Ejecutivo", "Congresos Locales": "Congreso Local",
          "Diversos Grupos": "Diversos Grupos", "IND": "Independiente"}
TEMAS = {
    "ley del impuesto especial sobre produccion y servicios": "IEPS",
    "impuesto especial sobre produccion y servicios": "IEPS",
    "impuesto al valor agregado": "IVA",
    "impuesto sobre la renta": "ISR",
    "ley de ingresos de la federacion": "Ley de Ingresos",
    "codigo fiscal de la federacion": "CFF",
    "ley general de salud": "Salud",
    "ley general de educacion": "Educación",
    "ley federal del trabajo": "Trabajo",
    "constitucion politica de los estados unidos mexicanos": "Constitución",
    "ley de los impuestos generales de importacion": "Comercio",
    "ley general de acceso de las mujeres a una vida libre de violencia": "Mujeres",
    "ley de aguas nacionales": "Aguas",
    "ley general de equilibrio ecologico": "Medio Ambiente",
}
SIGLAS = {
    "impuesto especial sobre produccion y servicios": "ieps", "impuesto al valor agregado": "iva",
    "impuesto sobre la renta": "isr",
    "ley de ingresos de la federacion para el ejercicio fiscal 2027": "paquete 2027",
    "codigo fiscal de la federacion": "cff",
}
ACCION = re.compile(
    r"^(?:proyecto de (?:decreto|iniciativa)\s+por el que|proyecto de (?:decreto|iniciativa)\s+que"
    r"|proyecto de (?:decreto|iniciativa))?[^,]*?,?\s*"
    r"(reforma[sn]*\s*,\s*adiciona[sn]*\s+y\s+deroga[sn]*|reforma[sn]*\s+y\s+adiciona[sn]*\s+y\s+deroga[sn]*"
    r"|reforma[sn]*\s+y\s+deroga[sn]*|reforma[sn]*\s+y\s+adiciona[sn]*|adiciona[sn]*\s+y\s+deroga[sn]*"
    r"|reforma[sn]*|adiciona[sn]*|deroga[sn]*|expide|crea|abroga|modifica)", re.I)


def nf(s, palabras=90):
    return " ".join(unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower().split()[:palabras])


def corta(s, n):
    s = (s or "").strip()
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + "…"


def titulo_descriptivo(t):
    m = ACCION.search(t)
    if m:
        accion, resto = re.sub(r"[,\s]+$", "", m[1].lower().strip()), t[m.end():].strip()
    else:
        accion = "propone"
        resto = re.sub(r"^proyecto de (decreto|iniciativa)[^,]*?,?\s*(?:por el que |que |que se )?", "", t, flags=re.I)
    resto = re.sub(r"^diversas |^diversos |^los términos ", "", resto, flags=re.I)
    resto = re.sub(r"^de ", "", resto, flags=re.I).strip()
    return (accion.capitalize() + " " + re.sub(r"^se\s+", "", resto)).strip()


def tema(t):
    tn = nf(t)
    for k, v in TEMAS.items():
        if k in tn:
            return v
    m = re.search(r"(?:de la |a la )?(Ley [^,;]{3,50}|Constitución[^,;]{0,25}|Código[^,;]{0,25}|Reglamento[^,;]{0,20})",
                  t, re.I)
    return corta(m[1], 40) if m else corta(t, 50)


def fila(i, r, correcciones):
    r = {**r, **correcciones.get(r["clave"], {})}
    partido = r["origen"] if r["origen"] in PARTIDOS else ""
    # El SITL a veces deja «e» en lugar de la comisión: se publica vacía
    com = next((c for c in r["comisiones"] if len(c) >= 5), "")
    base = nf(" ".join([r["titulo"], r["autor"], com, r["origen"]]), 400)
    siglas = " ".join(s for k, s in SIGLAS.items() if k in base)
    # Fecha del estatus: vacía si el SITL no la da o si es anterior a la presentación
    sf = r["estatus_fecha"] or ""
    sf = sf if r["estatus"] != "Pendiente" and sf >= (r["fecha"] or "") else ""
    # Para los enlaces: la clave, si no es el expediente, y las que tuvo antes
    extra = {**({"k": r["clave"]} if r["clave"] != r["expediente"] else {}),
             **({"kp": r["claves_previas"]} if r["claves_previas"] else {})}
    return {
        "id": i,
        "n": r["expediente"] + ".pdf" if r["expediente"] else "",
        "nseq": r["expediente"].split("/")[-1].split("-")[0] if r["expediente"] else "",
        "td": r.get("td") or titulo_descriptivo(r["titulo"]), "t": r["titulo"], "tc": tema(r["titulo"]),
        "a": r["autor"] or r["origen"], "p": partido, "or": "" if partido else ORIGEN.get(r["origen"], r["origen"]),
        "c": com, "s": r["estatus"], "sf": sf, "f": r["fecha"] or "",
        "u": r["pdf_url"], "ga": r["gaceta_url"],
        "w": limpio(siglas + " " + base), **extra,
    }


def armar(datos):
    registros = almacen.leer(datos / "iniciativas.jsonl")
    ruta = datos / "correcciones.json"
    correcciones = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
    huerfanas = set(correcciones) - {r["clave"] for r in registros}
    if huerfanas:
        raise SystemExit(f"correcciones a iniciativas que no existen: {sorted(huerfanas)}")
    estado = next((e for e in almacen.leer(datos / "estado.jsonl") if e["fuente"] == "iniciativas"), {})
    if not estado.get("ultima_buena"):
        raise SystemExit("no hay una corrida buena de iniciativas; no se publica")
    filas = [fila(i, r, correcciones) for i, r in enumerate(registros)]
    corte = {"corte": estado["ultima_buena"][:10], "total": len(filas),
             "ultima_presentada": max(f["f"] for f in filas)}
    return filas, corte


def escribir(ruta, filas, corte):
    j = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":"))
    almacen._escribir(ruta, f"window.DATOS_INFO={j(corte)};\nwindow.DATOS={j(filas)};\n")


def main(argv=None):
    p = argparse.ArgumentParser(prog="recolector.publicar")
    p.add_argument("--datos", default="datos", type=Path)
    p.add_argument("--salida", required=True, type=Path, help="p. ej. datos.js")
    a = p.parse_args(argv)
    filas, corte = armar(a.datos)
    escribir(a.salida, filas, corte)
    print(f"{a.salida}: {corte}")


if __name__ == "__main__":
    sys.exit(main())
