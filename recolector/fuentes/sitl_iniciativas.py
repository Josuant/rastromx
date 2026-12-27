"""Iniciativas de la LXVI Legislatura en el SITL de la Cámara de Diputados."""
import hashlib
import re
from collections import Counter, defaultdict
from urllib.parse import urljoin

from lxml import html

from ..calidad import revisar_comun
from ..red import ErrorDescarga
from ..texto import fecha_iso, limpio, llano

NOMBRE = "iniciativas"
BASE = "https://sitl.diputados.gob.mx/LXVI_leg/"
CONSULTA = BASE + "iniciativas_con_cclxvi.php?filit={o}&pert={p}&edot=T&comt=0"
# Orígenes que ofrece el propio formulario del SITL
ORIGENES = range(1, 14)
PARTIDOS = {"MORENA", "PAN", "PRI", "PVEM", "PT", "MC", "IND"}
OTROS = {"Senadores", "Ejecutivo", "Congresos Locales", "Diversos Grupos", "Ciudadanos"}
ESTATUS = {"Pendiente", "Aprobada", "Desechada", "Retirada", "Atendida"}
OBLIGATORIOS = ("titulo", "autor", "origen", "fecha", "comisiones", "estatus")
CABECERA = ("TURNO A COMISI", "SINOPSIS")


class PaginaRara(Exception):
    """La página cambió de forma: mejor parar que adivinar."""


def leer_pagina(texto, base=BASE):
    """Convierte una página del SITL en registros. Exige la numeración 1..N sin huecos."""
    doc = html.fromstring(texto)
    filas = []
    for tr in doc.iter("tr"):
        celdas = [c for c in tr if c.tag == "td" and "stilotabla" in (c.get("class") or "")]
        if len(celdas) == 4 and "Iniciante:" in celdas[0].text_content():
            filas.append(_fila(celdas, base))
    esperadas = texto.count("Iniciante:")
    if len(filas) != esperadas:
        raise PaginaRara(f"se leyeron {len(filas)} filas y la página trae {esperadas}")
    if [f["numero"] for f in filas] != list(range(1, len(filas) + 1)):
        raise PaginaRara("la numeración de las filas tiene huecos")
    return filas


def _fila(celdas, base):
    c1, c2, c3, c4 = celdas
    entero = limpio(c1.text_content())
    m = re.match(r"(\d+)\s+(.*?)\s*Iniciante:\s*(.*)$", entero)
    if not m:
        raise PaginaRara(f"fila sin título o sin iniciante: {entero[:80]}")
    pdf = next((limpio(a.get("href")) for a in c1.iter("a") if "cuadros_comparativos/" in (a.get("href") or "")), "")
    a = re.match(r"(.*?)\s*\(([^()]*)\)$", m[3])
    autor, origen = (limpio(a[1]), limpio(a[2])) if a else (m[3], "")

    negritas = [limpio(b.text_content()) for b in c2.iter("b")]
    turno = limpio(c2.text_content())
    # Lo que va después de «Con Opinión de» opina, no dictamina
    corte = turno.find("Con Opinión de")
    comisiones, opinan = [], []
    for b in negritas:
        if b.startswith("-"):
            nombre = limpio(b[1:])
            (opinan if corte >= 0 and turno.find("- " + nombre, corte) >= 0
             and turno.find("- " + nombre) >= corte else comisiones).append(nombre)
    if not comisiones:      # el SITL a veces antepone «Con Opinión de» a todas: no se puede distinguir
        comisiones, opinan = opinan, []

    tramite = limpio(c4.text_content())
    e = re.match(r"(\w+)", tramite)
    # La fecha del trámite va antes de «Publicación en Gaceta»; la de Gaceta, después
    antes, _, despues = tramite.partition("Publicación en Gaceta")
    motivo = re.search(r"\((art[^)]*)\)", antes)
    enlaces = [limpio(x.get("href")) for x in c4.iter("a")]
    gaceta = next(filter(None, map(enlace_gaceta, enlaces)), "")
    dictamen = next((x for x in enlaces if "dictameneslxv" in x), "")
    return {
        "numero": int(m[1]),
        "expediente": expediente(pdf),
        "titulo": m[2],
        "autor": autor,
        "origen": origen,
        "fecha": fecha_iso(next((b for b in negritas if not b.startswith("-")), "")),
        "comisiones": comisiones,
        "opinan": opinan,
        "estatus": e[1] if e else "",
        "estatus_motivo": motivo[1] if motivo else "",
        "estatus_fecha": fecha_iso(antes),
        "sinopsis": limpio(c3.text_content()).strip(" .-") and limpio(c3.text_content()),  # «.» = pendiente
        "gaceta_fecha": fecha_iso(despues),
        "gaceta_url": gaceta,
        "pdf_url": urljoin(base, pdf.replace(" ", "%20")) if pdf else "",
        "dictamen_url": urljoin(base, dictamen) if dictamen else "",
    }


def expediente(ruta_pdf):
    """«cuadros_comparativos/1PO1/0389-1PO1-2024 .pdf» → «1PO1/0389-1PO1-24»."""
    m = re.search(r"([^/]+)/(\d+)\s*-\s*([^-/]+?)\s*-\s*(?:20)?(\d\d)\s*\.pdf", ruta_pdf.replace("%20", " "), re.I)
    return f"{m[1]}/{m[2]}-{m[3]}-{m[4]}" if m else ""


def enlace_gaceta(x):
    """Quita lo que el SITL pega de más: la dirección repetida dos veces, espacios o letras sueltas."""
    m = re.match(r"https?://gaceta\.diputados\.gob\.mx/(?:PDF|Gaceta)/.*?\.(?:html?|pdf)(?:#(?:page=\d+|\w*?\d+(?=https?:|\W|$)|\w+))?", x, re.I)
    return m[0] if m else ""


def _huella(r, *extra):
    base = "|".join([llano(r["titulo"]), llano(r["autor"]), r["fecha"] or "", *extra])
    return hashlib.sha256(base.encode()).hexdigest()[:10]


def poner_claves(registros, anteriores=()):
    """Da a cada iniciativa una clave que no cambia de una corrida a otra.

    - Con PDF: su expediente. Si el SITL puso el mismo PDF a dos iniciativas, se
      distinguen con una huella y ninguna se pierde.
    - Sin PDF todavía: «SP-» + huella de título, autor y fecha. Cuando el SITL le
      asigna expediente, `anteriores` permite reconocerla y anotar su clave vieja.
    """
    cuenta = Counter(r["expediente"] for r in registros if r["expediente"])
    vistas = Counter()
    for r in registros:
        x = r["expediente"]
        if x and cuenta[x] == 1:
            k = x
        elif x:
            k = f"{x}~{_huella(r)[:6]}"
        else:
            k = "SP-" + _huella(r)
        vistas[k] += 1
        r["_k"] = k
    tomadas = Counter()
    for r in registros:
        k = r.pop("_k")
        if vistas[k] > 1:
            k += "-" + _huella(r, r["gaceta_url"], llano(r["sinopsis"]))[:4]
        tomadas[k] += 1
        # El SITL a veces repite un renglón idéntico: se conservan ambos, numerados
        r["clave"] = k if tomadas[k] == 1 else f"{k}-{tomadas[k]}"

    # Las que ya se conocían con otra clave
    ahora = {r["clave"] for r in registros}
    por_huella, por_gaceta = defaultdict(list), defaultdict(list)
    previa = {a["clave"]: a.get("claves_previas", []) for a in anteriores}
    for a in anteriores:
        if a["clave"] not in ahora:
            por_huella[_huella(a)].append(a)
            if "#" in a["gaceta_url"]:
                por_gaceta[(a["gaceta_url"], llano(a["autor"]))].append(a)
    usadas = set()
    for r in registros:
        r["claves_previas"] = list(previa.get(r["clave"], []))
        if r["clave"] in previa:
            continue
        for grupo in (por_gaceta[(r["gaceta_url"], llano(r["autor"]))], por_huella[_huella(r)]):
            libres = [a for a in grupo if a["clave"] not in usadas]
            # Con varias candidatas distintas no se adivina; si son idénticas, da igual cuál
            if libres and len({(a["titulo"], a["sinopsis"]) for a in libres}) == 1:
                usadas.add(libres[0]["clave"])
                r["claves_previas"] = libres[0].get("claves_previas", []) + [libres[0]["clave"]]
                break
    return registros


def bajar(cliente, anteriores=(), **_):
    """Pide todo junto; si no llega completo, lo arma origen por origen."""
    try:
        filas = leer_pagina(cliente.pedir(CONSULTA.format(o="", p=0), CABECERA).texto)
    except (ErrorDescarga, PaginaRara):
        filas = []
        for o in ORIGENES:
            filas += leer_pagina(cliente.pedir(CONSULTA.format(o=o, p=0), CABECERA).texto)
    poner_claves(filas, anteriores)
    for f in filas:
        del f["numero"]     # es el renglón de la página, no un dato de la iniciativa
    filas.sort(key=lambda r: (r["fecha"] or "", r["clave"]))
    return [{"clave": f.pop("clave"), **f} for f in filas]


def renombradas(registros):
    return {p: r["clave"] for r in registros for p in r["claves_previas"]}


def revisar(registros, anteriores, rev, hoy):
    nuevas = renombradas(registros)
    previos = [{**a, "clave": nuevas.get(a["clave"], a["clave"])} for a in anteriores]
    revisar_comun(registros, previos, OBLIGATORIOS, rev, vacios_max=0.002)
    if not registros:
        return
    rev.exige({r["estatus"] for r in registros} <= ESTATUS,
              f"estatus desconocidos: {sorted({r['estatus'] for r in registros} - ESTATUS)[:5]}")
    raros = {r["origen"] for r in registros} - PARTIDOS - OTROS
    rev.avisa(not raros, f"orígenes nuevos: {sorted(raros)[:5]}")
    futuras = [r["clave"] for r in registros if (r["fecha"] or "") > hoy]
    rev.avisa(not futuras, f"{len(futuras)} con fecha futura: {futuras[:3]}")
    antes = {a["clave"]: a for a in previos}
    regresan = [r["clave"] for r in registros if r["estatus"] == "Pendiente"
                and antes.get(r["clave"], {}).get("estatus") not in (None, "Pendiente")]
    rev.exige(len(regresan) <= 20, f"{len(regresan)} iniciativas volvieron a «Pendiente» de golpe")
    rev.avisa(not regresan, f"volvieron a «Pendiente»: {regresan[:5]}")
    gemelas = [r["clave"] for r in registros if re.search(r"-[0-9a-f]{4}-\d+$", r["clave"])]
    rev.avisa(not gemelas, f"renglones idénticos repetidos en el SITL: {gemelas[:5]}")
    sin_turno = [r["clave"] for r in registros if any(len(c) < 5 for c in r["comisiones"])]
    rev.avisa(not sin_turno, f"el SITL no dice la comisión de {len(sin_turno)}: {sin_turno}")
    dobles = [r["clave"] for r in registros if "~" in r["clave"]]
    rev.avisa(not dobles, f"{len(dobles)} iniciativas comparten PDF con otra en el SITL")
