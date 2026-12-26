"""Guardado: un registro por línea, escritura completa o nada, y bitácora de cambios."""
import json
import os
from pathlib import Path


def leer(ruta):
    ruta = Path(ruta)
    if not ruta.exists():
        return []
    with open(ruta, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def _escribir(ruta, texto):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_name(ruta.name + ".tmp")
    tmp.write_bytes(texto if isinstance(texto, bytes) else texto.encode("utf-8"))
    os.replace(tmp, ruta)   # o queda entero lo nuevo, o queda entero lo viejo


def guardar(ruta, registros):
    _escribir(ruta, "".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in registros))


def guardar_json(ruta, dato):
    _escribir(ruta, json.dumps(dato, ensure_ascii=False, indent=1) + "\n")


def comparar(antes, ahora, fecha, ignorar=()):
    """Lista de cambios: altas, bajas y cada campo con su valor anterior y el nuevo."""
    a = {r["clave"]: r for r in antes}
    b = {r["clave"]: r for r in ahora}
    cambios = []
    for k, r in b.items():
        if k not in a:
            cambios.append({"detectado": fecha, "clave": k, "tipo": "alta"})
            continue
        for campo in r:
            if campo not in ignorar and a[k].get(campo) != r[campo]:
                cambios.append({"detectado": fecha, "clave": k, "tipo": "cambio", "campo": campo,
                                "antes": a[k].get(campo), "ahora": r[campo]})
    for k in a:
        if k not in b:
            cambios.append({"detectado": fecha, "clave": k, "tipo": "baja"})
    return cambios


def anexar(ruta, filas):
    if filas:
        guardar(ruta, leer(ruta) + filas)
