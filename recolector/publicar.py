"""python -m recolector.publicar — arma los archivos del sitio a partir de datos/.

Mismos campos que ya usa el sitio, pero sin recortes. Las reglas de título y tema
vienen de gen_index6.py (Hermes) para que lo ya publicado no cambie de sentido.
La sinopsis va aparte, en resumenes/: dentro de datos.js multiplicaría el peso de la
página, y no participa en la búsqueda.
"""
import argparse
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path
from urllib.parse import quote

from . import almacen, antecedentes, anterior, avisos, comparar, cruces, destino, divididas, enlaces, firmas, inserta, noticias, portada, reeleccion, repetidas, salud, senado, sencillo, significado, temas
from .fuentes.sitl_dictamenes import numero
from .fuentes.sitl_votaciones import COLUMNAS
from .paginas import MAX_LISTA, PARTIDO, SITIO, datos as ficha, e, indice, liga, lista, mapa as armar_mapa, pagina_enlace, votos
from .texto import aprende_mayusculas, limpio, llano, sin_mayusculas

GRUPOS = 64        # archivos de resúmenes; index.html usa el mismo número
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
    r"(?<!tr)(reforma[sn]*\s*,\s*adiciona[sn]*\s+y\s+deroga[sn]*|reforma[sn]*\s+y\s+adiciona[sn]*\s+y\s+deroga[sn]*"
    r"|reforma[sn]*\s+y\s+deroga[sn]*|reforma[sn]*\s+y\s+adiciona[sn]*|adiciona[sn]*\s+y\s+deroga[sn]*"
    r"|reforma[sn]*|adiciona[sn]*|deroga[sn]*|expiden?|crean?|abrogan?|modifican?)(?!ci[oó]n|les?\b|l\b|r\b)", re.I)


ARRANQUE = re.compile(r"^(?:(?:proyecto de (?:decre\w*|iniciativa)|por el que|por la que|que|se|del?)\b[\s,.]*)+(?=\S)", re.I)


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
        # Sin un verbo de la lista, el título dice solo qué hace («declara», «inscribe»): se quita el arranque
        resto = ARRANQUE.sub("", t.strip())
        # Al título del SITL a veces le falta la primera letra
        resto = re.sub(r"^eforma", "Reforma", re.sub(r"^diciona", "Adiciona", resto))
        return resto[:1].upper() + resto[1:]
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
        "m": r["temas"] if "temas" in r else temas.clasifica(r["titulo"], r["sinopsis"]),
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
    # Donde el SITL no enlaza la Gaceta, el enlace que hallamos ahí, marcado como nuestro
    # Donde el enlace del SITL abre otro documento (gm), el correcto o ninguno
    malas, limpias = enlaces.ajenas(datos), enlaces.sin_ajenas(datos, registros)
    halladas = cruces.gaceta_de_iniciativas(limpias, almacen.leer(datos / "gaceta.jsonl"))
    halladas.update({r["clave"]: r["gaceta_url"] for r in limpias if r["clave"] in malas and r["gaceta_url"]})
    for f, r in zip(filas, registros):
        if r["clave"] in malas:
            f.update(ga=halladas.get(r["clave"], ""), gm=1)
        elif r["clave"] in halladas:
            f.update(ga=halladas[r["clave"]], gx=1)
    sitio = {r["clave"]: clave_sitio(r) for r in registros}
    previa = repetidas.anteriores(datos)
    for f, r in zip(filas, registros):
        if r["clave"] in previa:
            f["rp"] = sitio[previa[r["clave"]]]
    corte = {"corte": estado["ultima_buena"][:10], "total": len(filas),
             "ultima_presentada": max(f["f"] for f in filas)}
    return filas, corte


def clave_sitio(r):
    """La misma que calcula claveDe() en index.html: el expediente corto o, si no hay, la clave."""
    if r["clave"] != r["expediente"]:
        return r["clave"]
    return re.sub(r"%20| ", "", r["expediente"]).split("/")[-1]


def grupo(clave):
    """En cuál de los archivos de resúmenes va una iniciativa. Igual que grupoDe() en index.html."""
    h = 0
    for c in clave:
        h = (h * 31 + ord(c)) % 65521
    return h % GRUPOS


def armar_resumenes(registros):
    """La sinopsis oficial en archivos chicos: la página baja solo el de la ficha abierta."""
    grupos = [{} for _ in range(GRUPOS)]
    for r in registros:
        if len(r["sinopsis"]) >= 10:          # el SITL a veces deja «i» o «.»
            k = clave_sitio(r)
            grupos[grupo(k)][k] = r["sinopsis"]
    return grupos


def armar_minutas(datos):
    """Lo que el Senado aprobó y mandó, o devolvió: aparte de las iniciativas, nunca sumado a ellas."""
    return [{"k": r["clave"], **({"kp": r["claves_previas"]} if r["claves_previas"] else {}), "t": r["titulo"], "v": int(r["tipo"] == "devuelta"),
             "o": r["camara_origen"], "f": r["fecha"], "c": "; ".join(r["comisiones"]), "s": r["estatus"], "sf": r["estatus_fecha"] or "",
             "r": r["sinopsis"], "p": r["proceso"], "g": r["gaceta_url"], "u": r["pdf_url"], "d": r["dictamen_url"]}
            for r in reversed(almacen.leer(datos / "minutas.jsonl"))]


def armar_exhortos(datos):
    """(lista para buscar, [textos completos en archivos chicos]): lo que se pide y lo que se aprobó."""
    lista, grupos = [], [{} for _ in range(GRUPOS)]
    for r in reversed(almacen.leer(datos / "proposiciones.jsonl")):
        k = r["clave"]
        lista.append({"k": k, "t": r["titulo"], "a": r["autor"], "g": r["origen"], "f": r["fecha"], "c": "; ".join(r["comisiones"]),
                      "s": r["estatus"], "sf": r["estatus_fecha"] or "", "m": r["estatus_motivo"],
                      "u": r["gaceta_url"], "d": r["dictamen_url"]})
        grupos[grupo(k)][k] = [r["pide"], r["aprobado"]]
    return lista, grupos


def pon_cortos(v, leyes):
    """b: título corto, solo si no es el oficial entero o recortado. Si dos asuntos del mismo día quedaran con el mismo, van los dos con el oficial."""
    from .semanas import breve         # aquí y no arriba: semanas.py usa boletin.py, que usa este archivo
    cortos, iguales = {x["id"]: breve(x["a"], leyes) for x in v}, {}
    for x in v:
        iguales.setdefault((x["f"], cortos[x["id"]]), set()).add(x["a"])
    for x in v:
        b = cortos[x["id"]]
        if not b.endswith("…") and len(b) < len(x["a"].rstrip(".")) and len(iguales[x["f"], b]) == 1:
            x["b"] = b


def armar_votaciones(datos, registros):
    votos, dictamenes = almacen.leer(datos / "votaciones.jsonl"), almacen.leer(datos / "dictamenes.jsonl")
    union = cruces.votaciones_con_dictamen(votos, dictamenes)
    lugar = {d["clave"]: i for i, d in enumerate(dictamenes)}
    claves = {numero(r["dictamen_url"]): clave_sitio(r) for r in registros if r["dictamen_url"]}
    leyes = [x["nombre"] for x in almacen.leer(datos / "leyes.jsonl")]
    escritos = [r["titulo"] for r in registros] + [d["titulo"] for d in dictamenes]
    for otro in ("minutas", "proposiciones"):
        escritos += [r["titulo"] for r in almacen.leer(datos / f"{otro}.jsonl")]
    palabras = aprende_mayusculas(escritos, leyes)
    v = []
    for x in sorted(votos, key=lambda x: (x["fecha"], int(x["clave"])), reverse=True):
        titulo, etapa = cruces.partes(x["asunto"])
        d = lugar.get(union.get(x["clave"]), -1)
        v.append({"id": x["clave"], "f": x["fecha"], "a": sin_mayusculas(dictamenes[d]["titulo"] if d >= 0 else titulo, leyes, palabras),
                  "e": etapa[:1].upper() + etapa[1:].lower(), "d": d, "t": [x["total"][c] for c in COLUMNAS],
                  "g": {g: [n[c] for c in COLUMNAS] for g, n in x["grupos"].items() if n["total"]}})
        k = divididas.marca(v[-1]["a"], etapa, x["total"]["favor"], x["total"]["contra"], dictamenes[d]["tipo"] if d >= 0 else "")
        if k:
            v[-1]["k"] = k
    pon_cortos(v, sorted(leyes, key=len, reverse=True))
    # x: en qué paso está después de votarse (destino.py); xf, desde cuándo; xc, comisiones del Senado; z, dictamen con que se votó otra vez
    # vs: con cuántos votos lo aprobó el Senado y qué fuente lo dice (senado.py)
    decretos, leidos = almacen.leer(datos / "decretos.jsonl"), {r["proceso_url"]: r for r in almacen.leer(datos / "senado.jsonl")}
    dd = [{"t": sin_mayusculas(d["titulo"], leyes, palabras), "s": d["estado"], "f": d["fecha"], "sf": d["senado_fecha"] or "",
           "df": x["df"], "du": x["du"], "g": d["gaceta_url"], "i": [claves[n] for n in d["iniciativas"] if n in claves],
           "x": x["k"], **{k: v for k, v in (("xf", x["f"]), ("xc", x["c"]), ("dp", x["dp"]), ("z", x["z"]),
              ("vs", senado.resultado(d["proceso"], leidos.get(x["dp"]), d["senado_fecha"] or ""))) if v not in ("", None)}}
          for d, x in zip(dictamenes, destino.armar(dictamenes, decretos))]
    return {"v": v, "d": dd}


def distintos(personas):
    """{(votación, grupo): sentido de la mayoría}. Sin mayoría clara o con menos de 3 votos, no hay."""
    cuenta = {}
    for p in personas:
        for g, votos in p["votos"].items():
            for v, l in votos.items():
                if l in "FCA" and g != "IND":
                    cuenta.setdefault((v, g), Counter())[l] += 1
    return {k: c.most_common(1)[0][0] for k, c in cuenta.items()
            if sum(c.values()) >= 3 and c.most_common(1)[0][1] * 2 > sum(c.values())}


def armar_diputados(datos, votaciones):
    """Personas, comisiones y votos. `v` va en el mismo archivo para que nunca se crucen dos versiones."""
    personas = {p["clave"]: p for p in almacen.leer(datos / "votos.jsonl")}
    enfunciones = {d["clave"]: d for d in almacen.leer(datos / "diputados.jsonl")}
    comisiones = almacen.leer(datos / "comisiones.jsonl")
    con_votos = {v for p in personas.values() for g in p["votos"].values() for v in g}
    orden = [v["id"] for v in votaciones if v["id"] in con_votos]
    mayoria = distintos(personas.values())
    asistio = {p["clave"]: {s: l for g in p["votos"].values() for s, l in g.items()} for p in almacen.leer(datos / "asistencias.jsonl")}
    con_lista = {s for a in asistio.values() for s in a}
    sesiones = sorted((s for s in almacen.leer(datos / "sesiones.jsonl") if s["clave"] in con_lista),
                      key=lambda s: (s["fecha"], int(s["clave"])))[::-1]
    cargos = {}
    for i, c in enumerate(comisiones):
        for cargo, lista in (("P", c["presidencia"]), ("S", c["secretarias"]), ("I", c["integrantes"])):
            for x in lista:
                if x["id"]:
                    cargos.setdefault(x["id"], []).append([i, cargo])
    exhortos = {}
    for r in almacen.leer(datos / "proposiciones.jsonl"):
        n = exhortos.setdefault(llano(r["autor"]), [0, 0])
        n[0] += 1
        n[1] += r["estatus"] == "Aprobada"
    salida = []
    for k in sorted(set(personas) | set(enfunciones), key=int):
        d, p = enfunciones.get(k), personas.get(k, {"votos": {}})
        donde = {v: (g, l) for g, votos in p["votos"].items() for v, l in votos.items()}
        ultimo = next((donde[v][0] for v in orden if v in donde), "")
        x = {"id": k, "n": (d or p)["nombre"], "g": d["grupo"] if d else ultimo,
             "v": "".join(donde[v][1] if v in donde else "." for v in orden),
             "x": [i for i, v in enumerate(orden) if v in donde and donde[v][1] in "FCA"
                   and mayoria.get((v, donde[v][0]), donde[v][1]) != donde[v][1]]}
        if llano(x["n"]) in exhortos:
            x["h"] = exhortos[llano(x["n"])]
        if k in asistio:
            x["q"] = "".join(asistio[k].get(s["clave"], ".") for s in sesiones)
        grupos = list(p["votos"])
        if len(grupos) > 1 or grupos and grupos[0] != x["g"]:      # cambió de grupo en el periodo
            x["gs"], x["gv"] = grupos, "".join(str(grupos.index(donde[v][0])) if v in donde else "." for v in orden)
        if d:
            x.update(e=d["entidad"], d=d["distrito_o_circunscripcion"], r=int(d["eleccion"].startswith("mayor")),
                     m=d.get("correo", ""), s=d.get("suplente", ""), k=cargos.get(k, []))
        salida.append(x)
    cartas = almacen.leer(datos / "reeleccion.jsonl")
    con_carta = reeleccion.por_persona(cartas, salida)
    for x in salida:
        if x["id"] in con_carta:
            x["re"] = con_carta[x["id"]]["fecha"]
    return {**({"re": {"f": cartas[0]["lista"], "n": len(cartas)}} if cartas else {}), "v": orden, "f": [s["fecha"] for s in sesiones], "c": [{"id": c["clave"], "n": c["nombre"]} for c in comisiones], "p": salida,
            "mv": armar_movimientos(datos, salida)}


def armar_movimientos(datos, personas):
    """Los más recientes primero, con el id de la persona si su nombre es el mismo. Cada hecho una vez."""
    ids = {}
    for p in personas:
        ids.setdefault(llano(p["n"]), []).append(p["id"])
    filas = almacen.leer(datos / "movimientos.jsonl")
    titular_de = {}
    for r in filas:
        if r["tipo"] == "licencia" and r["suplente"]:
            titular_de.setdefault(llano(r["suplente"]), {})[llano(r["nombre"])] = r["nombre"]
    salida, vistos = [], set()
    for r in sorted(filas, key=lambda r: r["fecha"] or "", reverse=True):
        quien = llano(r["nombre"])
        k = (r["tipo"], quien, r["fecha"])
        if r["fecha"] and k in vistos:        # el SITL repite algunos en dos periodos
            continue
        vistos.add(k)
        otro = r["suplente"] if r["tipo"] == "licencia" else ""
        if r["tipo"] == "protesta" and len(titular_de.get(quien, {})) == 1:
            otro = next(iter(titular_de[quien].values()))
        id_ = ids.get(quien, [])
        salida.append([r["fecha"] or "", r["tipo"], id_[0] if len(id_) == 1 else "", r["nombre"], r["grupo"],
                       r["grupo_anterior"], otro, r["entidad"]])
    return salida


def titular(s):
    s = " ".join(w if i and w in ("de", "del", "la", "las", "los", "el", "y", "e") else w.capitalize()
                 for i, w in enumerate(s.lower().split()))
    return re.sub(r"(?<=[-(.])[a-zñ]", lambda m: m[0].upper(), s)


def armar_secciones(datos):
    """{entidad como la escribe el SITL: tramos de secciones y distritos de cada municipio}"""
    nombres = {d["entidad"] for d in almacen.leer(datos / "diputados.jsonl")}
    salida = {}
    for r in almacen.leer(datos / "secciones.jsonl"):
        op = [n for n in nombres if (llano(r["nombre"]) + " ").startswith(llano(n) + " ")]
        if not op:
            raise SystemExit(f"entidad sin diputaciones: {r['nombre']}")
        salida[max(op, key=len)] = {"s": r["secciones"], "m": {titular(m): d for m, d in r["municipios"].items()},
                                    "c": r["corte"]}
    return salida


def js(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def texto_datos(filas, corte, propios={}):
    return f"window.DATOS_INFO={js(corte)};\nwindow.NOMBRES={js(propios)};\nwindow.TEMAS={js([[t["clave"], t["nombre"]] for t in temas.reglas()])};\nwindow.DATOS={js(filas)};\n"


def armar_leyes(datos, filas):
    """Cada ley con las claves (las de los enlaces del sitio) de las iniciativas que la nombran."""
    leyes = almacen.leer(datos / "leyes.jsonl")
    nombra = cruces.leyes_en_titulo(leyes)
    por = {}
    for f in filas:
        for k in nombra(f["t"]):
            por.setdefault(k, []).append(f.get("k") or f["n"].split("/")[-1][:-4])
    return [{"k": r["clave"], "n": r["nombre"], "p": r["publicada"], "u": r["ultima_reforma"], "x": r["ultima_texto"],
             "o": r["nota"], "v": int(r["vigente"]), "r": r["reformas_url"], "pdf": r["pdf_url"], "i": por.get(r["clave"], [])}
            for r in leyes]


PARTICULAS = ("de", "del", "la", "las", "los", "y")


def nombres_propios(diputados):
    """{nombre del SITL: en orden natural} donde contar palabras no basta («Ruiz Massieu Salinas Claudia»).

    El correo oficial empieza con uno de los nombres de pila: ahí se parte."""
    ini = {r["nombre"]: llano(re.split(r"[._@ -]", r["correo"])[0]) for r in diputados if r.get("correo")}
    pila, apellidos = set(ini.values()), set()
    for r in diputados:
        w = [llano(x) for x in r["nombre"].split()]
        apellidos |= set(w[:2]) if len(w) in (3, 4) else set()
    salida = {}
    for n, i in ini.items():
        w = n.split()
        ll = [llano(x) for x in w]
        if i not in ll[1:]:
            continue
        k = visto = ll.index(i, 1)
        # El correo puede traer el segundo nombre: se retrocede mientras lo anterior sea nombre de pila
        while k > 2 and (ll[k - 1] in pila or {"maria", "ma", "jose"} & set(ll[2:k]) or (len(w) == 4 and ll[k - 1] not in apellidos)):
            k -= 1
        if ll[k - 1] in PARTICULAS:         # partió un apellido: «Rementería Del | Puerto Julen»
            k = visto
        if ll[k - 1] in PARTICULAS:
            continue
        natural = " ".join(w[k:] + w[:k])
        if natural != nombre_natural(n):
            salida[n] = natural
    return salida


# Con «de», «del» o «y» contar palabras no basta: «Vargas del Villar Enrique» salía como «Villar Enrique Vargas del»
PARTICULA = re.compile(r"(?i)\b(de|del|la|las|los|y)\b")
COLECTIVO = re.compile(r"(?i)^(senador|grupo|ejecutivo|president|senado|comisi|partido|movimiento|congreso|asamblea|coordinaci|diversos|ciudadan)")
# El segundo apellido lleva partícula: nada en el texto dice si sigue otro apellido («Ponce de León Valdés») o ya el nombre.
# Revisados a mano; uno que no esté aquí se queda como lo escribe la Cámara.
A_MANO = {
    "Bañuelos De la Torre Geovanna del Carmen": "Geovanna del Carmen Bañuelos De la Torre",
    "Loera de la Rosa Juan Carlos": "Juan Carlos Loera de la Rosa",
    "Martín del Campo Martín del Campo Juan Antonio": "Juan Antonio Martín del Campo Martín del Campo",
    "Martínez y Hernández Ifigenia Martha": "Ifigenia Martha Martínez y Hernández",
    "Ponce de León Valdés Gerardo": "Gerardo Ponce de León Valdés",
    "Rementería Del Puerto Julen": "Julen Rementería Del Puerto",
    "Vargas del Villar Enrique": "Enrique Vargas del Villar",
    "Márquez Alkadef Cortes Cecilia": "Cecilia Márquez Alkadef Cortes",
    "López Ochoa Mijares Braulio": "Braulio López Ochoa Mijares",
    # De la legislatura 2021-2024. «(DECESO)» es una nota del SITL, no parte del nombre
    "Andazola Gómez Socorro Irma (DECESO)": "Socorro Irma Andazola Gómez",
    "Reyes López Valentín (DECESO)": "Valentín Reyes López",
    "Sánchez Romero Celeste (DECESO)": "Celeste Sánchez Romero",
    "Bañuelos de la Torre Geovanna": "Geovanna Bañuelos de la Torre",
    "Bolaños Cacho Cué Raúl": "Raúl Bolaños Cacho Cué",
    "Castell de Oro Palacios María Teresa": "María Teresa Castell de Oro Palacios",
    "Chavira De La Rosa María Guadalupe": "María Guadalupe Chavira De La Rosa",
    "Díaz Tejeda Nelida Ivonne Sabrina": "Nelida Ivonne Sabrina Díaz Tejeda",
    "Espinosa Cházaro Luis Ángel Xariel": "Luis Ángel Xariel Espinosa Cházaro",
    "Esquivel Nava María Magdalena Olivia": "María Magdalena Olivia Esquivel Nava",
    "García Cabeza de Vaca Ismael": "Ismael García Cabeza de Vaca",
    "García De La Parra Enrique": "Enrique García De La Parra",
    "Godínez del Rio Enrique": "Enrique Godínez del Rio",
    "Gómez del Campo Gurza Mariana": "Mariana Gómez del Campo Gurza",
    "Lagunes Soto Ruíz Alejandra": "Alejandra Lagunes Soto Ruíz",
    "Lara Carreón Diana María Teresa": "Diana María Teresa Lara Carreón",
    "Ochoa Mejía Ma Teresa Rosaura": "Ma Teresa Rosaura Ochoa Mejía",
    "Ortega De la Cruz Jessica": "Jessica Ortega De la Cruz",
    "Prado de los Santos Miguel": "Miguel Prado de los Santos",
    "Quadri de La Torre Gabriel Ricardo": "Gabriel Ricardo Quadri de La Torre",
    "Rodarte De Lara Miguel Humberto": "Miguel Humberto Rodarte De Lara",
    "Rojas Díaz Durán Alejandro": "Alejandro Rojas Díaz Durán",
    "Sodi Gabriela": "Gabriela Sodi",
    "Rosales San Román Indira de Jesús": "Indira de Jesús Rosales San Román",
    "Sánchez Cordero Dávila Olga María del Carmen": "Olga María del Carmen Sánchez Cordero Dávila",
    "Álvarez Icaza Longoria Emilio": "Emilio Álvarez Icaza Longoria",
}


def con_particula(n):
    """«Guzmán Avilés María del Rosario» → «María del Rosario Guzmán Avilés»; None si no es seguro dónde partir."""
    if n in A_MANO:
        return A_MANO[n]
    m = re.fullmatch(r"(?i)((?:(?:de|del|la|las|los)\s+)*(?!(?:de|del|la|las|los|y)\s)\S+\s+(?!(?:de|del|la|las|los|y)\s)\S+)\s+(?!(?:de|del|la|las|los|y)\s)(\S.*)", n)
    return f"{m[2]} {m[1]}" if m and PARTICULA.search(n) and not COLECTIVO.match(n) else None


def nombres(datos, gente=None):
    """Lo que publica el sitio en NOMBRES: lo verificado con el correo y, de todos los demás, los que llevan partícula."""
    propios = nombres_propios(almacen.leer(datos / "diputados.jsonl"))
    otros = {r["autor"] for a in ("iniciativas", "proposiciones") for r in almacen.leer(datos / f"{a}.jsonl")}
    otros |= {r[c] for r in almacen.leer(datos / "movimientos.jsonl") for c in ("nombre", "suplente")} | {p["n"] for p in gente or []}
    for n in sorted(x.strip() for x in otros if x):
        if n not in propios and (natural := con_particula(n)):
            propios[n] = natural
    return propios


def nombre_natural(n, propios={}):
    """Igual que el sitio: el SITL escribe primero los apellidos; con otra cantidad de palabras no se adivina."""
    if n in propios:
        return propios[n]
    w = n.split()
    if PARTICULA.search(n) or COLECTIVO.match(n):
        return n
    return " ".join([*w[2:], *w[:2]]) if len(w) in (3, 4) else n


def fecha_mx(f):
    return "/".join(reversed(f.split("-"))) if f else ""


def clave_estado(e):
    """La dirección de cada estado; index.html la calcula igual."""
    return "estado-de-mexico" if e == "México" else llano(e).replace(" ", "-")


def armar_enlaces(datos, filas, votaciones, personas, sinopsis=None, ediciones=()):
    """{ruta: página} de cada iniciativa, votación, diputación, estado y ley, con el índice y el mapa para buscadores.

    Las claves viejas conservan su página, pero solo la vigente va en el mapa. ediciones: [(ruta, fecha)] de semana/."""
    salida, sinopsis = {}, sinopsis or {}
    mapa = {g: [] for g in ("iniciativas", "votaciones", "diputaciones", "estados", "leyes", "minutas")}
    natural = {d["clave"]: d for d in almacen.leer(datos / "diputados.jsonl")}
    propios = nombres(datos, personas)
    archivo = lambda k: k.replace("/", "_") + ".html"
    clave = lambda f: f.get("k") or f["n"].split("/")[-1][:-4]
    llega = lambda f: f"{fecha_mx(f['f'])} · {f.get('s', '')}".strip(" ·")
    por_clave = {clave(f): f for f in filas}
    persona = {p["n"]: p for p in personas}
    recientes = lambda l: sorted(l, key=lambda f: f["f"], reverse=True)
    renglones = lambda l: [(f"i/{archivo(clave(f))}", corta(f.get("td") or f["t"], 200), llega(f)) for f in recientes(l)[:MAX_LISTA]]
    leyes = armar_leyes(datos, filas)
    de_ley, de_persona = {}, {}
    for l in leyes:
        for k in l["i"]:
            de_ley.setdefault(k, []).append(l)
    for f in filas:
        if f.get("a") in persona:
            de_persona.setdefault(f["a"], []).append(f)
        k, ruta = clave(f), f"i/{archivo(clave(f))}"
        de = " · ".join(x for x in (f.get("a"), f.get("p")) if x)
        quien = persona.get(f.get("a"))
        nombre = e(nombre_natural(f.get("a") or "", propios))
        pag = pagina_enlace(corta(f.get("td") or f["t"], 150), f"Iniciativa presentada el {fecha_mx(f['f'])}. Proponente: {de}. "
                            "Su trámite, documentos y votación.", "?ficha=" + quote(k, safe=""), ruta=ruta, cuerpo=ficha([
                                ("Presentada", fecha_mx(f["f"])),
                                ("Proponente", (f'<a href="../d/{e(quien["id"])}.html">{nombre}</a>' if quien else nombre) + (f" ({e(PARTIDO.get(f['p'], f['p']))})" if f.get("p") else "")),
                                ("Comisión", e(f.get("c") or "")),
                                ("Estatus en el SITL", e(f.get("s") or "") + (f", {fecha_mx(f['sf'])}" if f.get("sf") else "")),
                                ("Leyes que menciona", ", ".join(f'<a href="../l/{e(l["k"])}.html">{e(l["n"])}</a>' for l in de_ley.get(k, []))),
                                ("Documentos oficiales", liga(f.get("u"), "SITL") + liga(f.get("ga"), "Gaceta Parlamentaria")),
                            ]) + (f"<h2>Título completo</h2><p>{e(f['t'])}</p>" if f.get("td") and f["td"] != f["t"] else "")
                            + (f"<h2>Resumen oficial</h2><p>{e(sinopsis[k])}</p>" if k in sinopsis else ""))
        for c in [k, *f.get("kp", [])]:
            salida[f"i/{archivo(c)}"] = pag
        mapa["iniciativas"].append((ruta, max(f["f"], f.get("sf") or "")))
    for v in votaciones["v"]:
        t = v["t"]
        salida[f"v/{v['id']}.html"] = pagina_enlace(
            corta("Votación: " + v["a"], 150), f"{fecha_mx(v['f'])}. {t[0]} a favor, {t[1]} en contra, {t[2]} "
            f"{'abstención' if t[2] == 1 else 'abstenciones'} y {t[3] + t[4]} sin votar. Cómo votó cada quien.", "?voto=" + quote(v["id"]),
            ruta=f"v/{v['id']}.html", boton="Ver cómo votó cada persona", cuerpo=ficha([
                ("Fecha", fecha_mx(v["f"])), ("Qué se votó", e(v.get("e") or "")), ("A favor", str(t[0])), ("En contra", str(t[1])),
                ("Abstenciones", str(t[2])), ("Sin votar", str(t[3] + t[4]))]) + votos(v)
            + (f"<h2>Título completo</h2><p>{e(v['a'])}</p>" if len("Votación: " + v["a"]) > 150 else ""))
        mapa["votaciones"].append((f"v/{v['id']}.html", v["f"]))
    por_estado = {}
    for p in personas:
        d = natural.get(p["id"])
        lugar = f", {d['entidad']}" if d else ""
        n, suyas = nombre_natural(p["n"], propios), de_persona.get(p["n"], [])
        grupo_p = PARTIDO.get(p.get("g"), p.get("g") or "")
        if d and d.get("entidad"):
            por_estado.setdefault(d["entidad"], []).append((f"d/{p['id']}.html", n, grupo_p))
        salida[f"d/{p['id']}.html"] = pagina_enlace(
            n, f"{'Diputación' if d else 'Integró la Cámara de Diputados'}{lugar}. Cómo vota, a qué sesiones asiste y qué propone.", "?diputado=" + p["id"], "diputado/" + p["id"],
            ruta=f"d/{p['id']}.html", boton="Ver cómo vota y a qué asiste", cuerpo=ficha([
                ("Cargo", "Diputación federal, LXVI Legislatura" if d else "Integró la Cámara de Diputados, LXVI Legislatura"), ("Grupo", e(grupo_p)),
                ("Estado", f'<a href="../e/{clave_estado(d["entidad"])}.html">{e(d["entidad"])}</a>' if d and d.get("entidad") else ""),
                ("Iniciativas a su nombre", f"{len(suyas):,}")]) + lista("Iniciativas a su nombre", renglones(suyas), len(suyas)))
        mapa["diputaciones"].append((f"d/{p['id']}.html", ""))
    estados = []
    for x in sorted({d["entidad"] for d in natural.values() if d.get("entidad")}):
        c, n, a = clave_estado(x), {"México": "Estado de México"}.get(x, x), {"México": "al Estado de México", "Ciudad de México": "a la Ciudad de México"}.get(x, "a " + x)
        salida[f"e/{c}.html"] = pagina_enlace(f"{n} en la Cámara de Diputados", f"Quién representa {a}, cómo vota, cuánto falta y qué propone. Datos oficiales.",
                                              "?estado=" + c, imagen=f"e/{c}.png", ruta=f"e/{c}.html", boton="Ver las tarjetas del estado",
                                              cuerpo=lista(f"Quién representa {a}", sorted(por_estado.get(x, []), key=lambda r: llano(r[1]))))
        estados.append((f"e/{c}.html", n, ""))
        mapa["estados"].append((f"e/{c}.html", ""))
    for l in leyes:
        suyas = [por_clave[k] for k in l["i"] if k in por_clave]
        salida[f"l/{l['k']}.html"] = pagina_enlace(
            l["n"], "Qué iniciativas de esta Legislatura quieren cambiarla, y cuándo se reformó por última vez.", "?ley=" + quote(l["k"]), "ley/" + l["k"],
            ruta=f"l/{l['k']}.html", boton="Ver todas y filtrarlas", cuerpo=ficha([
                ("Publicada", fecha_mx(l["p"]) if l["p"] else ""), ("Última reforma", fecha_mx(l["u"]) if l["u"] else ""),
                ("Vigente", "" if l["v"] else "No"), ("Iniciativas que la mencionan", f"{len(suyas):,}"), ("Texto oficial", liga(l["pdf"], "PDF de la Cámara de Diputados"))])
            + lista("Iniciativas que la mencionan", renglones(suyas), len(suyas)))
        mapa["leyes"].append((f"l/{l['k']}.html", ""))
    for r in almacen.leer(datos / "minutas.jsonl"):
        ruta = f"m/{archivo(r['clave'])}"
        pag = pagina_enlace(corta(r["titulo"], 150), f"Minuta recibida en la Cámara de Diputados el {fecha_mx(r['fecha'])}. Su trámite, paso por paso.",
                            "?vista=minutas&minuta=" + quote(r["clave"], safe=""), ruta=ruta, boton="Ver su trámite completo", cuerpo=ficha([
                                ("Recibida", fecha_mx(r["fecha"])), ("Viene de", "Cámara de Senadores" if r.get("camara_origen") == "Senadores" else ""),
                                ("Estatus en el SITL", e(r.get("estatus") or "") + (f", {fecha_mx(r['estatus_fecha'])}" if r.get("estatus_fecha") else ""))])
                            + (f"<h2>Título completo</h2><p>{e(r['titulo'])}</p>" if len(r["titulo"]) > 150 else "")
                            + (f"<h2>Resumen oficial</h2><p>{e(r['sinopsis'])}</p>" if len(r.get("sinopsis") or "") >= 10 else ""))
        for c in [r["clave"], *r["claves_previas"]]:
            salida[f"m/{archivo(c)}"] = pag
        mapa["minutas"].append((ruta, max(r["fecha"], r.get("estatus_fecha") or "")))
    salida["indice.html"] = indice(estados, sorted(((f"l/{l['k']}.html", l["n"], "") for l in leyes), key=lambda r: llano(r[1])),
                                   [(f"v/{v['id']}.html", corta(v["a"], 200), " · ".join(x for x in (fecha_mx(v["f"]), v.get("e")) if x))
                                    for v in sorted(votaciones["v"], key=lambda v: (v["f"], int(v["id"]) if v["id"].isdigit() else 0), reverse=True)])
    salida.update(armar_mapa({**mapa, **({"semanas": ediciones} if ediciones else {})}))
    return salida


def con_foto(sitio):
    """Los ids con foto oficial en fotos/{id}.jpg. Se ponen a mano; sin ella, el sitio muestra el círculo del grupo."""
    return {f.stem for f in (sitio / "fotos").glob("*.jpg")}


def archivos(datos, fotos=()):
    """Todo lo que el sitio necesita: {ruta: texto}, más las filas y el corte."""
    filas, corte = armar(datos)
    registros = almacen.leer(datos / "iniciativas.jsonl")
    votaciones = armar_votaciones(datos, registros)
    gente = armar_diputados(datos, votaciones["v"])
    firma = firmas.conjuntas([p["n"] for p in gente["p"]], filas, almacen.leer(datos / "gaceta.jsonl"))
    for p in gente["p"]:
        if p["n"] in firma:
            p["fc"] = [clave_sitio(registros[i]) for i in firma[p["n"]]]
        if p["id"] in fotos:
            p["ft"] = 1
    propios = nombres(datos, gente["p"])
    natural = lambda n: con_particula(n) or nombre_natural(n, propios)
    previas = antecedentes.armar(datos, registros, natural)
    for f, r in zip(filas, registros):
        if r["clave"] in previas:
            f["an"] = 1
    leyes = armar_leyes(datos, filas)
    salida = {"datos.js": texto_datos(filas, corte, propios), "votaciones.js": f"window.VOTACIONES={js(votaciones)};\n",
              "diputados.json": js(gente) + "\n",
              "secciones.json": js(armar_secciones(datos)) + "\n",
              "leyes.json": js(leyes) + "\n"}
    resumenes = armar_resumenes(registros)
    sinopsis = {k: t for g in resumenes for k, t in g.items()}
    salida.update(avisos.armar(datos, filas, votaciones, gente, leyes, lambda n: nombre_natural(n, propios), SITIO))
    salida["minutas.json"] = js(armar_minutas(datos)) + "\n"
    salida["comparaciones.json"] = js(comparar.armar(datos, registros, filas)) + "\n"
    salida["antecedentes.json"] = js({clave_sitio(r): {**x, "t": titulo_descriptivo(x["t"])} for r in registros
                                      if (x := previas.get(r["clave"]))}) + "\n"
    salida["anterior.json"] = js(anterior.armar(datos, natural, titulo_descriptivo)) + "\n"
    salida["anterior_hoy.json"] = js(anterior.en_la_actual(previas, registros, clave_sitio)) + "\n"
    salida["noticias.json"] = js(noticias.armar(datos, votaciones)) + "\n"
    salida["salud.json"] = js(salud.armar(datos, filas, votaciones, gente)) + "\n"
    exhortos, textos = armar_exhortos(datos)
    salida["exhortos.json"] = js(exhortos) + "\n"
    from . import semanas          # aquí y no arriba: semanas.py usa boletin.py, que usa este archivo
    vistos = avisos.detectados(datos)
    resueltas = {clave_sitio(r): max(f["sf"], vistos.get((r["clave"], f["s"]), "")) for f, r in zip(filas, registros) if f["s"] != "Pendiente" and f["sf"]}
    paginas_semana, ediciones = semanas.armar(salida, resueltas)
    salida.update(paginas_semana)
    salida.update(armar_enlaces(datos, filas, votaciones, gente["p"], sinopsis, ediciones))
    for i, g in enumerate(textos):
        salida[f"exhortos/{i}.json"] = js(g) + "\n"
    for k, x in sencillo.armar(datos, clave_sitio).items():         # en el mismo archivo: la ficha ya lo baja
        resumenes[grupo(k)].setdefault("ia", {})[k] = x
    for i, g in enumerate(resumenes):
        salida[f"resumenes/{i}.json"] = js(g) + "\n"
    tarjetas = [{} for _ in range(GRUPOS)]
    for k, x in inserta.armar(filas, votaciones, lambda f: f.get("k") or f["n"].split("/")[-1][:-4], lambda n: nombre_natural(n, propios)).items():
        tarjetas[grupo(k)][k] = x
    for i, g in enumerate(tarjetas):
        salida[f"inserta/{i}.json"] = js(g) + "\n"
    salida["inserta/corte.json"] = js(inserta.fecha(corte["corte"])) + "\n"      # aparte: así las tarjetas sin cambios no se vuelven a subir
    salida["significado/iniciativas.bin"] = significado.armar(datos, registros)      # en el mismo orden que datos.js
    return salida, filas, corte


def main(argv=None):
    p = argparse.ArgumentParser(prog="recolector.publicar")
    p.add_argument("--datos", default="datos", type=Path)
    p.add_argument("--sitio", required=True, type=Path, help="carpeta con index.html")
    a = p.parse_args(argv)
    salida, filas, corte = archivos(a.datos, con_foto(a.sitio))
    for ruta, texto in salida.items():
        almacen._escribir(a.sitio / ruta, texto)
    indice_html = a.sitio / "index.html"
    almacen._escribir(indice_html, portada.poner(indice_html.read_text(encoding="utf-8"), salida, filas, corte))
    from . import semanas
    semanas.dibujar(a.sitio)
    print(f"{len(salida)} archivos en {a.sitio}: {corte}")


if __name__ == "__main__":
    sys.exit(main())
