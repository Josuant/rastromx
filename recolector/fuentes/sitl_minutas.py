"""Minutas turnadas en la LXVI Legislatura: proyectos que el Senado aprobó y mandó, o que devolvió con cambios."""
import hashlib
import re
from collections import Counter
from urllib.parse import urljoin

from lxml import html

from ..calidad import revisar_comun
from ..red import ErrorDescarga
from ..texto import fecha_iso, limpio, llano
from .sitl_iniciativas import enlace_gaceta, expediente

NOMBRE = "minutas"
BASE = "https://sitl.diputados.gob.mx/LXVI_leg/"
CONSULTA = BASE + "minutas_buscadorlxvi.php?filit=&pert=0&edot=T&comt=0"
CUADRO = BASE + "cuadro_minutas_origen_statuslxvi.php"
ESTATUS = {"Pendiente", "Aprobada", "Desechada"}


def leer_pagina(texto):
    """Exige que se lean todas las filas, numeradas 1..N sin huecos."""
    filas = []
    for tr in html.fromstring(texto).iter("tr"):
        tds = [c for c in tr if c.tag == "td" and "stilotabla" in (c.get("class") or "")]
        if len(tds) == 4 and "Proponente:" in tds[0].text_content():
            filas.append(_fila(tds))
    esperadas = texto.count("Proponente:")
    if len(filas) != esperadas or [f["numero"] for f in filas] != list(range(1, esperadas + 1)):
        raise ErrorDescarga(f"se leyeron {len(filas)} minutas y la página trae {esperadas}")
    return filas


def pasos(texto):
    """«1. … 2. …» → un paso por renglón. Solo corta donde sigue el número que toca."""
    t, salida, n, i = limpio(texto).lstrip("}{ "), [], 2, 0
    if not t.startswith("1."):
        return [t] if t.strip(" .-") else []
    while m := re.compile(rf"(?:(?:(?<=\s)|(?<=[.)])){n}\.\s*|(?<=[.)]\s){n}\s+)(?=[A-ZÁÉÍÓÚ]|el\s)").search(t, i + 2):
        salida.append(t[i:m.start()].strip())
        i, n = m.start(), n + 1
    salida.append(t[i:])
    return [re.sub(r"^\d+\.?\s*", "", s) for s in salida]


def _fila(tds):
    c1, c2, c3, c4 = tds
    m = re.match(r"(\d+)\s+(.*?)\s*Proponente:\s*(.*?)\s*Fecha de presentación:\s*(.*?)\s*Cámara de Origen:\s*(.*)$", limpio(c1.text_content()))
    turno, _, gaceta = limpio(c2.text_content()).partition("Publicación en Gaceta")
    dictamina, _, opina = turno.partition("Con Opinión de")
    tramite, _, proceso = limpio(c4.text_content()).partition("Proceso ")
    estado = re.search(r"Estado Actual:\s*(\w+)", tramite)
    pdf = next((limpio(x.get("href")) for x in c1.iter("a") if ".pdf" in (x.get("href") or "").lower()), "")
    dictamen = next((limpio(x.get("href")) for x in c4.iter("a") if "dictameneslxvi" in (x.get("href") or "")), "")

    def nombres(t):      # el SITL pone «- e» cuando no hubo turno a comisión
        return [x for x in (re.sub(r"\s+Unidas$", "", limpio(y)) for y in re.split(r"(?:^|\s)- (?=[A-ZÁÉÍÓÚ])", t)[1:]) if len(x) > 3]
    sinopsis = limpio(c3.text_content())
    return {
        "numero": int(m[1]),
        "expediente": _expediente(pdf),
        "titulo": m[2],
        "tipo": "devuelta" if "devuelta" in m[3].lower() else "minuta",
        "camara_origen": m[5].replace("Cámara de ", ""),
        "fecha": fecha_iso(m[4]),
        "comisiones": nombres(dictamina),
        "opinan": nombres(opina),
        "estatus": estado[1] if estado else "",
        "estatus_fecha": fecha_iso(tramite),
        "sinopsis": sinopsis if sinopsis.strip(" .-") else "",
        "proceso": pasos(re.sub(r"^[Ll]egislativo:\s*", "", proceso)),
        "gaceta_fecha": fecha_iso(gaceta),
        "gaceta_url": next(filter(None, (enlace_gaceta(limpio(x.get("href"))) for x in c2.iter("a"))), ""),
        "pdf_url": urljoin(BASE, re.sub(r"(%20|\s)+$", "", pdf).replace(" ", "%20")) if pdf else "",
        "dictamen_url": urljoin(BASE, dictamen) if dictamen else "",
    }


def _expediente(pdf):
    m = re.search(r"/([MD]*[A-Z]*)(\d+)-", pdf)
    x = expediente(re.sub(r"/[A-Z]+(?=\d+-)", "/", pdf)) if m else ""
    return x.replace("/", "/" + m[1], 1) if x else ""


def leer_cuadro(texto):
    """(total, devueltas, aprobadas, pendientes) del cuadro estadístico del SITL."""
    filas = {}
    for tr in html.fromstring(texto).iter("tr"):
        c = [limpio(x.text_content()) for x in tr if x.tag == "td"]
        if len(c) == 11 and c[1].isdigit():
            filas[c[0]] = [int(x) for x in c[7:]]
    if "Total" not in filas:
        raise ErrorDescarga("el cuadro de minutas cambió de forma")
    t = filas["Total"]
    return t[0], sum(v[0] for k, v in filas.items() if k.startswith("Devuelta")), t[1], t[3]


def poner_claves(filas):
    """Expediente si lo hay y no se repite; si no, una huella de título y fecha."""
    cuenta, vistas = Counter(f["expediente"] for f in filas), Counter()
    for f in filas:
        k = f["expediente"] if f["expediente"] and cuenta[f["expediente"]] == 1 else \
            "M-" + hashlib.sha256(f"{llano(f['titulo'])}|{f['fecha']}|{f['tipo']}".encode()).hexdigest()[:10]
        vistas[k] += 1
        f["clave"] = k if vistas[k] == 1 else f"{k}-{vistas[k]}"
    return filas


def bajar(cliente, anteriores=(), **_):
    filas = poner_claves(leer_pagina(cliente.pedir(CONSULTA, ("PROCESO LEGISLATIVO",)).texto))
    cuadro = leer_cuadro(cliente.pedir(CUADRO, ("Turnadas",)).texto)
    leido = (len(filas), sum(f["tipo"] == "devuelta" for f in filas), sum(f["estatus"] == "Aprobada" for f in filas),
             sum(f["estatus"] == "Pendiente" for f in filas))
    if leido != cuadro:
        raise ErrorDescarga(f"la lista dice {leido} y el cuadro oficial {cuadro} (total, devueltas, aprobadas, pendientes)")
    # Cuando le asignan expediente cambia de clave: se conserva la vieja para que su enlace siga sirviendo
    previa, ahora = {a["clave"]: a for a in anteriores}, {f["clave"] for f in filas}
    libres = {(llano(a["titulo"]), a["fecha"], a["tipo"]): a for a in anteriores if a["clave"] not in ahora}
    for f in filas:
        del f["numero"]
        a = previa.get(f["clave"])
        v = None if a else libres.pop((llano(f["titulo"]), f["fecha"], f["tipo"]), None)
        f["claves_previas"] = a["claves_previas"] if a else [*v["claves_previas"], v["clave"]] if v else []
    filas.sort(key=lambda r: (r["fecha"] or "", r["clave"]))
    return [{"clave": f.pop("clave"), **f} for f in filas]


def renombradas(registros):
    return {p: r["clave"] for r in registros for p in r["claves_previas"]}


def revisar(registros, anteriores, rev, hoy):
    nuevas = renombradas(registros)
    revisar_comun(registros, [{**a, "clave": nuevas.get(a["clave"], a["clave"])} for a in anteriores],
                  ("titulo", "fecha", "estatus", "camara_origen"), rev)
    raros = {r["estatus"] for r in registros} - ESTATUS
    rev.exige(not raros, f"estatus desconocidos: {sorted(raros)[:5]}")
    sin = [r["clave"] for r in registros if r["estatus"] == "Pendiente" and not r["comisiones"]]
    rev.avisa(not sin, f"{len(sin)} minutas pendientes sin comisión publicada: {sin[:5]}")
