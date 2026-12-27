"""python -m recolector [fuente ...]   (sin nombres, corre las diarias)"""
import argparse
import sys
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import almacen
from .calidad import Revision
from .fuentes import ACCESORIAS, DIARIAS, FUENTES
from .red import Cliente, ClienteDeArchivo


def correr(modulo, cliente, datos, ahora, ensayo=False):
    """Una fuente de principio a fin. Si algo falla, lo guardado antes queda intacto."""
    ruta = datos / f"{modulo.NOMBRE}.jsonl"
    antes = almacen.leer(ruta)
    informe = {"fuente": modulo.NOMBRE, "corrida": ahora, "registros_antes": len(antes)}
    try:
        registros = modulo.bajar(cliente, anteriores=antes, datos=datos)
        rev = Revision()
        modulo.revisar(registros, antes, rev, ahora[:10])
        if ensayo and hasattr(modulo, "releer"):    # lo que se lee una sola vez, aquí se vuelve a leer para probarlo
            for m in modulo.releer(cliente, antes):
                rev.exige(False, m)
    except Exception as e:  # una fuente rota no debe tirar a las demás
        traceback.print_exc()
        return {**informe, "resultado": "error", "motivo": f"{type(e).__name__}: {e}"}
    informe.update(registros=len(registros), altos=rev.altos, avisos=rev.avisos)
    if rev.altos:
        return {**informe, "resultado": "detenida"}

    # Un expediente recién asignado es la misma iniciativa, no una baja y un alta
    nuevas = modulo.renombradas(registros) if hasattr(modulo, "renombradas") else {}
    previos = [{**a, "clave": nuevas.get(a["clave"], a["clave"])} for a in antes]
    cambios = almacen.comparar(previos, registros, ahora[:10], getattr(modulo, "SIN_BITACORA", ())) if antes else []
    almacen.guardar(ruta, registros)
    almacen.anexar(datos / "cambios" / f"{modulo.NOMBRE}.jsonl", cambios)
    tipos = {t: sum(c["tipo"] == t for c in cambios) for t in ("alta", "cambio", "baja")}
    return {**informe, "resultado": "ok", "cambios": tipos}


def main(argv=None):
    p = argparse.ArgumentParser(prog="recolector")
    p.add_argument("fuentes", nargs="*", metavar="fuente", help=", ".join(FUENTES))
    p.add_argument("--datos", default="datos", type=Path)
    p.add_argument("--cruda", default="cruda", type=Path, help="dónde guardar las páginas originales")
    p.add_argument("--desde-archivo", type=Path, help="releer una corrida guardada, sin internet")
    p.add_argument("--pausa", default=1.0, type=float, help="segundos entre peticiones a un mismo sitio")
    p.add_argument("--ensayo", action="store_true", help="para un pull request: las accesorias también cuentan como falla y se relee una muestra")
    a = p.parse_args(argv)
    desconocidas = set(a.fuentes) - set(FUENTES)
    if desconocidas:
        p.error(f"no existe: {', '.join(desconocidas)}. Hay: {', '.join(FUENTES)}")

    # Fecha del centro de México (UTC-6 todo el año)
    ahora = datetime.now(timezone(timedelta(hours=-6))).strftime("%Y-%m-%dT%H:%M:%S-06:00")
    cliente = (ClienteDeArchivo(a.desde_archivo) if a.desde_archivo
               else Cliente(a.cruda / ahora[:19].replace(":", ""), pausa=a.pausa))
    estado = {i["fuente"]: i for i in almacen.leer(a.datos / "estado.jsonl")}
    fallas = 0
    for nombre in a.fuentes or DIARIAS:
        i = correr(FUENTES[nombre], cliente, a.datos, ahora, a.ensayo)
        # Se recuerda la última vez que salió bien aunque hoy falle
        i["ultima_buena"] = ahora if i["resultado"] == "ok" else estado.get(nombre, {}).get("ultima_buena")
        estado[nombre] = i
        fallas += i["resultado"] != "ok" and (a.ensayo or nombre not in ACCESORIAS)
        print(f"{nombre}: {i['resultado']} · {i.get('registros', '—')} registros · {i.get('cambios', '')} {i.get('motivo', '')}")
        for m in i.get("altos", []):
            print("   ALTO ", m)
        for m in i.get("avisos", []):
            print("   aviso", m)
    almacen.guardar(a.datos / "estado.jsonl", [estado[n] for n in FUENTES if n in estado])
    return 1 if fallas else 0


if __name__ == "__main__":
    sys.exit(main())
