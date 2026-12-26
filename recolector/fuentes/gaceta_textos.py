"""Texto completo de las iniciativas, tal como lo publica la Gaceta Parlamentaria.

Los textos pesan mucho para un solo archivo: van en `datos/textos/AAAAMMDD.jsonl.gz`, uno por día de la
Gaceta, y casi nunca se reescriben. El registro (`datos/textos.jsonl`) dice qué documentos se leyeron y
qué tan completo quedó cada texto. Se guardan por su dirección en la Gaceta, no por la clave del SITL.
"""
import gzip
import json
import os
import re
import subprocess
from collections import defaultdict

from lxml import html

from .. import almacen, cruces
from ..calidad import revisar_comun
from ..red import ErrorDescarga, NoExiste
from ..texto import limpio
from .gaceta import SITIO, leer_contenido

NOMBRE = "textos"
TOPE = 60
SIN_BITACORA = ("textos",)
# Donde empieza cada asunto de la página. Las notas al pie también son anclas y no deben cortar el texto
ASUNTO = re.compile(r"""<a\s+(?:id="[^"]*"\s+)?name="((?:Iniciativa|Proposici|Comunicaci|Minuta|Dictamen|Convocatoria|Invitaci|Excitativa|Acuerdo|Acta"""
                    r"""|Proyecto|Prevenci|Programa|Informe|Solicitud|Oficio|Licencia|Efem|Intervenci|Declaratoria)\w*)"[^>]*>""", re.I)
POCO = 80          # letras: con menos, la página es una imagen


def direcciones(iniciativas, anexos):
    """{clave: dirección en la Gaceta}, la del SITL o la que ubicamos."""
    halladas = cruces.gaceta_de_iniciativas(iniciativas, anexos)
    return {r["clave"]: u for r in iniciativas if (u := r["gaceta_url"] or halladas.get(r["clave"], ""))}


def _iniciativas(datos):
    from ..enlaces import sin_ajenas      # aquí y no arriba: enlaces.py usa este módulo
    return sin_ajenas(datos, almacen.leer(datos / "iniciativas.jsonl"))


def partes(url):
    ruta, _, ancla = url.replace(SITIO, "").partition("#")
    dia = re.search(r"(\d{8})", ruta)
    return ruta, ancla, dia[1] if dia else ""


def parrafos(fuente):
    doc = html.fromstring("<div>" + fuente + "</div>")
    for x in doc.xpath(".//script|.//style"):
        x.drop_tree()
    for x in doc.iter("p", "br", "li", "tr", "div", "h1", "h2", "h3", "h4"):
        x.tail = "\n\n" + (x.tail or "")
    for x in doc.iter("td", "th"):
        x.tail = " " + (x.tail or "")
    return "\n".join(p for p in map(limpio, doc.text_content().split("\n\n")) if p)


def leer_html(fuente, anclas):
    """{ancla: texto} de cada asunto pedido. Sin ancla numerada, solo si la página trae una iniciativa."""
    m = ASUNTO.split(fuente)
    trozos = {}
    for nombre, t in zip(m[1::2], m[2::2]):
        if parrafos(t):                       # dos anclas seguidas: la segunda es la que trae texto
            trozos.setdefault(nombre.lower(), t)
    unicas = [k for k in trozos if re.match(r"iniciativa[a-z]*\d", k)]
    salida = {}
    for a in anclas:
        k = a.lower() if a.lower() in trozos and re.search(r"\d", a) else unicas[0] if len(unicas) == 1 and not re.search(r"\d", a) else None
        if k:
            salida[a] = {"texto": parrafos(re.split(r'<div class="BrincoS"|<script', trozos[k])[0])}
    return salida


def paginas(contenido):
    """Texto de cada página, con pdftotext (paquete poppler-utils)."""
    r = subprocess.run(["pdftotext", "-enc", "UTF-8", "-", "-"], input=contenido, capture_output=True, timeout=180)
    if not r.stdout:
        raise ErrorDescarga("el PDF no se pudo leer")
    return r.stdout.decode("utf-8", "replace").rstrip("\f").split("\f")


def leer_pdf(pags, anclas):
    """{ancla: texto} desde su página hasta donde empieza la siguiente iniciativa."""
    def num(a):
        m = re.fullmatch(r"page=(\d+)", a)
        return int(m[1]) if m else 2
    inicios = {num(a) for a in anclas} | {int(k.split("=")[1]) for k, _ in leer_contenido("\n".join(pags[:3])) if "=" in k}
    salida = {}
    for a in anclas:
        ini = num(a)
        fin = min((x for x in inicios if x > ini), default=len(pags) + 1)
        suyas = pags[ini - 1:fin - 1]
        if suyas:
            salida[a] = {"texto": "\n".join(filter(None, map(_pagina, suyas))), "paginas": len(suyas),
                         "sin_texto": sum(len(re.sub(r"\s", "", p)) < POCO for p in suyas)}
    return salida


def _pagina(p):
    bloques = [limpio(b) for b in re.split(r"\n\s*\n", p)]
    return "\n".join(b for b in bloques if b and not re.fullmatch(r"(?:Página )?\d{1,4}(?: de \d+)?", b))


def ruta_dia(datos, dia):
    return datos / "textos" / f"{dia}.jsonl.gz"


def leer_dia(datos, dia):
    p = ruta_dia(datos, dia)
    if not p.exists():
        return {}
    with gzip.open(p, "rt", encoding="utf-8") as f:
        return {r["url"]: r["texto"] for r in map(json.loads, f)}


def guardar_dia(datos, dia, textos):
    p = ruta_dia(datos, dia)
    p.parent.mkdir(parents=True, exist_ok=True)
    cuerpo = "".join(json.dumps({"url": u, "texto": t}, ensure_ascii=False, separators=(",", ":")) + "\n" for u, t in sorted(textos.items()))
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_bytes(gzip.compress(cuerpo.encode(), 9, mtime=0))      # sin fecha: mismo texto, mismo archivo
    os.replace(tmp, p)


def pendientes(dirs, tengo):
    """{día: {ruta: [anclas]}} de lo que falta leer, del más reciente al más viejo."""
    faltan = defaultdict(lambda: defaultdict(set))
    for u in dirs.values():
        ruta, ancla, dia = partes(u)
        if dia and ancla not in {t["ancla"] for t in tengo.get(ruta, {}).get("textos", [])}:
            faltan[dia][ruta].add(ancla)
    return dict(sorted(faltan.items(), reverse=True))


def bajar(cliente, anteriores=(), datos=None, tope=TOPE, **_):
    tengo = {r["clave"]: r for r in anteriores}
    dirs = direcciones(_iniciativas(datos), almacen.leer(datos / "gaceta.jsonl"))
    pedidos = 0
    for dia, rutas in pendientes(dirs, tengo).items():
        if pedidos >= tope:
            break
        textos, leidos = leer_dia(datos, dia), {}
        for ruta, nuevas in sorted(rutas.items()):
            anclas = sorted(nuevas | {t["ancla"] for t in tengo.get(ruta, {}).get("textos", [])})
            pedidos += 1
            try:
                if ruta.lower().endswith(".pdf"):
                    r = leer_pdf(paginas(cliente.pedir_pdf(SITIO + ruta)), anclas)
                else:
                    r = leer_html(cliente.pedir(SITIO + ruta, codificacion="latin-1").texto, anclas)
            except NoExiste:
                r = {}
            except (ErrorDescarga, subprocess.TimeoutExpired) as e:
                if cliente._fallas.get("gaceta.diputados.gob.mx", 0) >= cliente.fallas_max:
                    raise
                print(f"   {ruta}: {e}")       # se intenta otra vez en la próxima corrida
                continue
            fichas = []
            for a in anclas:
                x = r.get(a, {"texto": ""})
                if x["texto"]:
                    textos[ruta + "#" + a if a else ruta] = x["texto"]
                fichas.append({"ancla": a, "letras": len(x["texto"]), **{k: x[k] for k in ("paginas", "sin_texto") if k in x}})
            leidos[ruta] = {"clave": ruta, "dia": dia, "textos": fichas}
        guardar_dia(datos, dia, textos)
        tengo.update(leidos)
    return sorted(tengo.values(), key=lambda r: r["clave"].split("/")[-1])


def revisar(registros, anteriores, rev, hoy):
    revisar_comun(registros, anteriores, ("dia", "textos"), rev, baja_max=0)
    t = [(r["clave"], x) for r in registros for x in r["textos"]]
    vacios = [c + "#" + x["ancla"] for c, x in t if not x["letras"]]
    rev.exige(len(vacios) <= max(20, len(t) * 0.1), f"{len(vacios)} de {len(t)} textos vacíos: cambió la forma de la Gaceta")
    rev.avisa(not vacios, f"{len(vacios)} de {len(t)} sin texto: {vacios[-3:]}")
    parte = sum(bool(x.get("sin_texto")) for _, x in t)
    rev.avisa(not parte, f"{parte} con páginas escaneadas como imagen, sin texto")


def de_iniciativas(datos):
    """Recorre (clave, texto) de las iniciativas que lo tienen. Para los análisis."""
    por_dia = defaultdict(list)
    for k, u in direcciones(_iniciativas(datos), almacen.leer(datos / "gaceta.jsonl")).items():
        por_dia[partes(u)[2]].append((k, u.replace(SITIO, "")))
    for dia, l in sorted(por_dia.items()):
        textos = leer_dia(datos, dia)
        for k, u in l:
            if u in textos:
                yield k, textos[u]
