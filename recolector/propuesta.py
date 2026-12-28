"""python -m recolector.propuesta — prepara el pull request diario con los datos nuevos del sitio.

Compara lo recolectado con lo que hay en main. Si el sitio cambiaría, escribe sus
archivos, renueva la versión en index.html (para que nadie vea una copia vieja) y redacta la
descripción. No habla con GitHub: de eso se encarga el flujo de trabajo.
"""
import argparse
import json
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from . import almacen, portada, publicar
from .fuentes import ACCESORIAS
from .fuentes.sitl_iniciativas import renombradas

VERSION = re.compile(r"((?:datos|votaciones)\.js\?v=)[\w.-]+")
ESTATUS = ("Pendiente", "Aprobada", "Desechada", "Retirada")
TOPE = 40
# Hasta aquí es un día normal; con más, el pull request espera a que alguien lo revise.
# El día con más movimiento hasta 2026 tuvo 571 iniciativas nuevas y 155 resueltas
NORMAL = {"nuevas": 700, "resueltas": 300, "bajas": 5, "corregidas": 5, "editadas": 200, "votos": 3}
FIJOS = ("titulo", "autor", "origen", "fecha", "sinopsis")      # lo que casi nunca cambia después de publicado
DIAS_SIN_CAMBIOS = 7      # si nada cambió en este tiempo, se propone solo la fecha de consulta
NOMBRES = {"titulo": "título", "comisiones": "comisión", "pdf_url": "enlace al PDF", "gaceta_url": "enlace a la Gaceta",
           "estatus_fecha": "fecha del estatus", "claves_previas": None, "expediente": None, "estatus": None}


def leer_js(ruta, nombre):
    texto = Path(ruta).read_text(encoding="utf-8")
    inicio = f"window.{nombre}="
    return json.JSONDecoder().raw_decode(texto[texto.index(inicio) + len(inicio):].lstrip())[0]


def cambiaria(sitio, salida):
    """¿Algo se vería distinto? La sola fecha de consulta (primera línea de datos.js, «c» en salud.json e inserta/corte.json) no cuenta."""
    def cuerpo(ruta, texto):
        if ruta == "salud.json":
            return re.sub(r'"[cr]":"[^"]*",', "", texto)
        if ruta == "inserta/corte.json":
            return ""
        return texto.split("\n", 1)[1] if ruta == "datos.js" else texto
    return any(not (sitio / r).exists() or (t != (sitio / r).read_bytes() if isinstance(t, bytes) else
                                            cuerpo(r, (sitio / r).read_text(encoding="utf-8")) != cuerpo(r, t))
               for r, t in salida.items())


def seguro(s, n=140):
    """Texto oficial dentro de la descripción: sin menciones, enlaces ni formato accidental."""
    s = re.sub(r"[<>|`*_\[\]\\#@]", " ", s or "")
    return publicar.corta(re.sub(r"\s+", " ", s), n)


def nombre(r):
    exp = (r["expediente"] or "").split("/")[-1] or "sin expediente"
    return f"{exp}: {seguro(r['titulo'])}"


def lista(renglones):
    extra = [f"- … y {len(renglones) - TOPE:,} más"] if len(renglones) > TOPE else []
    return [f"- {x}" for x in renglones[:TOPE]] + extra


def redactar(viejas, filas, antes, ahora, corte, estado, votos=None, votos_antes=None):
    """Descripción del pull request: primero lo que un periodista querría verificar."""
    nuevas = renombradas(ahora)
    previos = [{**a, "clave": nuevas.get(a["clave"], a["clave"])} for a in antes]
    cambios = almacen.comparar(previos, ahora, corte["corte"])
    a, b = {r["clave"]: r for r in previos}, {r["clave"]: r for r in ahora}
    de = lambda tipo: [c["clave"] for c in cambios if c["tipo"] == tipo]
    campos = [c for c in cambios if c["tipo"] == "cambio"]
    ca, cb = Counter(f["s"] for f in viejas), Counter(f["s"] for f in filas)

    t = [f"Datos del SITL consultados el {corte['corte']}. **Al fusionar se actualiza el sitio.**", "",
         "| | En el sitio | Con este cambio |", "|---|---|---|",
         f"| Total | {len(viejas):,} | {len(filas):,} |"]
    t += [f"| {s} | {ca[s]:,} | {cb[s]:,} |" for s in ESTATUS]

    if votos:
        cuenta = lambda x: (len(x["v"]), sum(bool(d["df"]) for d in x["d"]))
        (v1, p1), (v2, p2) = cuenta(votos_antes or {"v": [], "d": []}), cuenta(votos)
        t += [f"| Votaciones del Pleno | {v1:,} | {v2:,} |", f"| Dictámenes publicados en el DOF | {p1:,} | {p2:,} |"]

    fallas = [e for e in estado if e["resultado"] != "ok"]
    if fallas:
        t += ["", "## Fuentes que fallaron", "", "Se conserva su última versión buena."]
        t += lista([f"{e['fuente']}: {seguro(e.get('motivo') or '; '.join(e.get('altos', [])), 300)}" for e in fallas])
    if de("baja"):
        t += ["", f"## Ya no aparecen en el SITL ({len(de('baja')):,})", ""] + lista([nombre(a[k]) for k in de("baja")])
    est = [c for c in campos if c["campo"] == "estatus"]
    if est:
        t += ["", f"## Cambiaron de estatus ({len(est):,})", ""]
        t += lista([f"{c['antes']} → **{c['ahora']}** · {nombre(b[c['clave']])}" for c in est])
    if de("alta"):
        t += ["", f"## Nuevas ({len(de('alta')):,})", ""] + lista([nombre(b[k]) for k in de("alta")])
    exp = sum(c["campo"] == "expediente" for c in campos)
    otros = Counter(NOMBRES.get(c["campo"], c["campo"]) for c in campos)
    otros.pop(None, None)
    if exp or otros:
        t += ["", "## Otros cambios", ""]
        t += [f"- Recibieron expediente: {exp:,}"] if exp else []
        t += [f"- {k[0].upper() + k[1:]}: {v:,}" for k, v in otros.most_common()]
    avisos = [x for e in estado for x in e.get("avisos", [])]
    if avisos:
        t += ["", "## Avisos de la revisión", ""] + lista([seguro(x, 200) for x in avisos])
    t += ["", "---", "Se rehace en cada corrida diaria: no edites esta rama. "
          "Las correcciones a mano van en `datos/correcciones.json`, en `main`."]
    return "\n".join(t) + "\n", len(de("alta")), len(est)


def motivos(antes, ahora, corte, estado, votos=None, votos_antes=None):
    """Por qué no debe fusionarse solo. Vacío: es un día normal."""
    nuevas = renombradas(ahora)
    cambios = almacen.comparar([{**a, "clave": nuevas.get(a["clave"], a["clave"])} for a in antes], ahora, corte)
    tipo = Counter(c["tipo"] for c in cambios)
    est = [c for c in cambios if c.get("campo") == "estatus"]
    n = {"nuevas": tipo["alta"], "bajas": tipo["baja"], "resueltas": sum(c["antes"] == "Pendiente" for c in est),
         "corregidas": sum(c["antes"] != "Pendiente" for c in est)}
    m = [f"La fuente «{e['fuente']}» falló." for e in estado if e["resultado"] != "ok" and e["fuente"] not in ACCESORIAS]
    dice = {"nuevas": "iniciativas nuevas", "bajas": "iniciativas ya no aparecen en el SITL", "resueltas": "iniciativas resueltas de golpe",
            "corregidas": "iniciativas ya resueltas cambiaron de resultado"}
    m += [f"{n[k]:,} {dice[k]}; lo normal es {NORMAL[k]:,} o menos." for k in dice if n[k] > NORMAL[k]]
    for campo in FIJOS:
        x = sum(c.get("campo") == campo for c in cambios)
        if x > NORMAL["editadas"]:
            m.append(f"Cambió «{NOMBRES.get(campo) or campo}» en {x:,} iniciativas ya publicadas.")
    if votos and votos_antes:
        v = {x["id"]: x["t"] for x in votos["v"]}
        perdidas, otras = sum(x["id"] not in v for x in votos_antes["v"]), sum(v.get(x["id"], x["t"]) != x["t"] for x in votos_antes["v"])
        m += [f"Se perdieron {perdidas:,} votaciones."] if perdidas else []
        m += [f"Cambió el resultado de {otras:,} votaciones ya publicadas."] if otras > NORMAL["votos"] else []
    return m


def preparar(datos, sitio, antes):
    """Devuelve (título, descripción, motivos para no fusionarlo solo), o el motivo (texto) por el que no hay nada que proponer."""
    indice = sitio / "index.html"
    html = indice.read_text(encoding="utf-8")
    if "DATOS_INFO" not in html:
        return "el sitio en main todavía no está adaptado a la base completa"
    if len(VERSION.findall(html)) != 2:
        raise SystemExit("index.html no carga datos.js y votaciones.js como se esperaba")
    salida, filas, corte = publicar.archivos(datos, publicar.con_foto(sitio))
    solo_fecha = not cambiaria(sitio, salida)
    if solo_fecha:
        publicada = leer_js(sitio / "datos.js", "DATOS_INFO")["corte"]
        if (date.fromisoformat(corte["corte"]) - date.fromisoformat(publicada)).days < DIAS_SIN_CAMBIOS:
            return "el sitio ya tiene estos datos"
    previas = sitio / "votaciones.js"
    votos_antes = leer_js(previas, "VOTACIONES") if previas.exists() else None
    votos = json.loads(salida["votaciones.js"][len("window.VOTACIONES="):].rstrip(";\n"))
    ahora, estado = almacen.leer(datos / "iniciativas.jsonl"), almacen.leer(datos / "estado.jsonl")
    cuerpo, altas, estatus = redactar(leer_js(sitio / "datos.js", "DATOS"), filas, antes, ahora, corte, estado, votos, votos_antes)
    alto = motivos(antes, ahora, corte["corte"], estado, votos, votos_antes)
    if alto:
        cuerpo = "\n".join(["## Espera tu revisión", "", "No se fusiona solo porque algo no es normal:", "", *(f"- {seguro(x, 300)}" for x in alto), "", cuerpo])
    for ruta, texto in salida.items():
        almacen._escribir(sitio / ruta, texto)
    almacen._escribir(indice, portada.poner(VERSION.sub(lambda m: m[1] + corte["corte"].replace("-", ""), html), salida, filas, corte))
    from . import semanas          # aquí y no arriba: semanas.py usa boletin.py, que usa este archivo
    semanas.dibujar(sitio)
    if solo_fecha:
        return (f"Datos al {corte['corte']}. Sin cambios, solo la fecha de consulta",
                f"Nada ha cambiado en el sitio desde la consulta del {publicada}. Este cambio solo pone al día la fecha.\n\n{cuerpo}", alto)
    return f"Datos al {corte['corte']}. Nuevas: {altas:,}. Cambios de estatus: {estatus:,}", cuerpo, alto


def main(argv=None):
    p = argparse.ArgumentParser(prog="recolector.propuesta")
    p.add_argument("--datos", default="datos", type=Path)
    p.add_argument("--sitio", default=".", type=Path, help="carpeta con index.html y datos.js")
    p.add_argument("--antes", required=True, type=Path, help="iniciativas.jsonl como está en main")
    p.add_argument("--salida", required=True, type=Path, help="carpeta donde dejar titulo.txt, cuerpo.md y, si es un día normal, normal.txt")
    a = p.parse_args(argv)
    r = preparar(a.datos, a.sitio, almacen.leer(a.antes))
    if isinstance(r, str):
        print(f"Sin propuesta: {r}.")
        return
    almacen._escribir(a.salida / "titulo.txt", r[0])
    almacen._escribir(a.salida / "cuerpo.md", r[1])
    if not r[2]:
        almacen._escribir(a.salida / "normal.txt", "si\n")
    print(r[0])
    for x in r[2]:
        print("Espera revisión:", x)


if __name__ == "__main__":
    sys.exit(main())
