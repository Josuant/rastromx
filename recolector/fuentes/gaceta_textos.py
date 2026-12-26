"""Texto completo de las iniciativas, tal como lo publica la Gaceta Parlamentaria.

Los textos pesan mucho para un solo archivo: van en `datos/textos/AAAAMMDD.jsonl.gz`, uno por día de la
Gaceta, y casi nunca se reescriben. El registro (`datos/textos.jsonl`) dice qué documentos se leyeron y
qué tan completo quedó cada texto. Se guardan por su dirección en la Gaceta, no por la clave del SITL.

Las páginas escaneadas como imagen se leen con tesseract. Ese texto trae errores (notas al pie, números romanos,
firmas): sirve para buscar y comparar, no para citar. `escaneadas` cuenta las páginas leídas así.
"""
import gzip
import json
import os
import re
import shutil
import subprocess
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

from lxml import html

from .. import almacen, cruces
from ..calidad import revisar_comun
from ..red import ErrorDescarga, NoExiste
from ..texto import limpio
from .gaceta import SITIO, leer_contenido

NOMBRE = "textos"
TOPE = 60
TOPE_ESCANEADAS = 1200      # páginas por corrida, unos diez minutos
CONFIANZA = 70               # de 0 a 100, según tesseract: con menos, son firmas o sellos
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


def tramos(pags, anclas):
    """{ancla: páginas que le tocan}, desde la suya hasta donde empieza la siguiente iniciativa."""
    def num(a):
        m = re.fullmatch(r"page=(\d+)", a)
        return int(m[1]) if m else 2
    inicios = {num(a) for a in anclas} | {int(k.split("=")[1]) for k, _ in leer_contenido("\n".join(pags[:3])) if "=" in k}
    fin = lambda ini: min((x for x in inicios if x > ini), default=len(pags) + 1)
    return {a: t for a in anclas if (t := range(num(a), min(fin(num(a)), len(pags) + 1)))}


def es_imagen(p):
    return len(re.sub(r"\s", "", p)) < POCO


def leer_pdf(pags, anclas, leidas=None):
    """{ancla: texto}. `leidas` = {página: texto} de las escaneadas; None si no se intentó leerlas."""
    salida = {}
    for a, t in tramos(pags, anclas).items():
        suyas = [(leidas or {}).get(n) or pags[n - 1] for n in t]
        salida[a] = {"texto": "\n".join(filter(None, map(_pagina, suyas))), "paginas": len(suyas), "sin_texto": sum(map(es_imagen, suyas))}
        if leidas is not None:
            salida[a]["escaneadas"] = sum(n in leidas for n in t)
    return salida


def puede_leer_imagenes():
    return bool(shutil.which("tesseract") and shutil.which("pdftoppm"))


def leer_imagenes(contenido, numeros):
    """{página: texto} de las que se alcanzan a leer. Las vacías y las que solo traen firmas no salen."""
    env = {**os.environ, "OMP_THREAD_LIMIT": "1"}

    def una(n):
        try:
            img = subprocess.run(["pdftoppm", "-r", "200", "-gray", "-f", str(n), "-l", str(n), "-"], input=contenido, capture_output=True, timeout=120).stdout
            tsv = subprocess.run(["tesseract", "-", "-", "-l", "spa", "tsv"], input=img, capture_output=True, timeout=180, env=env).stdout if img else b""
        except subprocess.TimeoutExpired:
            return n, ""
        return n, texto_tsv(tsv.decode("utf-8", "replace"))

    with ThreadPoolExecutor(os.cpu_count() or 2) as hilos:
        return {n: t for n, t in hilos.map(una, numeros) if t}


def texto_tsv(tsv):
    """El texto de una página, con un párrafo por bloque, o "" si tesseract no está seguro de lo que leyó."""
    parrafos_, peso, letras = defaultdict(list), 0, 0
    for l in tsv.split("\n")[1:]:
        c = l.split("\t")
        if len(c) == 12 and c[11].strip() and float(c[10]) >= 0:
            peso, letras = peso + float(c[10]) * len(c[11]), letras + len(c[11])
            parrafos_[int(c[2]), int(c[3])].append((int(c[4]), int(c[5]), c[11]))
    if letras < POCO or peso / letras < CONFIANZA:
        return ""
    unidos = (" ".join(w for *_, w in sorted(p, key=lambda x: x[:2])) for _, p in sorted(parrafos_.items()))
    return "\n\n".join(re.sub(r"(?<=[a-záéíóúñü])- (?=[a-záéíóúñü])", "", p) for p in unidos)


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


def pendientes(dirs, tengo, imagenes=False):
    """{día: {ruta: [anclas]}} de lo que falta leer, del más reciente al más viejo.
    Con `imagenes`, también lo que tiene páginas escaneadas que nunca se intentaron leer."""
    listo = lambda t: not (imagenes and t.get("sin_texto") and "escaneadas" not in t)
    faltan = defaultdict(lambda: defaultdict(set))
    for u in dirs.values():
        ruta, ancla, dia = partes(u)
        if dia and ancla not in {t["ancla"] for t in tengo.get(ruta, {}).get("textos", []) if listo(t)}:
            faltan[dia][ruta].add(ancla)
    return dict(sorted(faltan.items(), reverse=True))


def bajar(cliente, anteriores=(), datos=None, tope=TOPE, tope_escaneadas=TOPE_ESCANEADAS, **_):
    tengo = {r["clave"]: r for r in anteriores}
    dirs = direcciones(_iniciativas(datos), almacen.leer(datos / "gaceta.jsonl"))
    imagenes = puede_leer_imagenes()
    pedidos = escaneadas = 0
    for dia, rutas in pendientes(dirs, tengo, imagenes).items():
        if pedidos >= tope or escaneadas >= tope_escaneadas:
            break
        textos, leidos = leer_dia(datos, dia), {}
        for ruta, nuevas in sorted(rutas.items()):
            anclas = sorted(nuevas | {t["ancla"] for t in tengo.get(ruta, {}).get("textos", [])})
            pedidos += 1
            try:
                if ruta.lower().endswith(".pdf"):
                    pdf = cliente.pedir_pdf(SITIO + ruta)
                    pags, leidas = paginas(pdf), None
                    if imagenes:
                        mudas = sorted({n for t in tramos(pags, anclas).values() for n in t if es_imagen(pags[n - 1])})
                        leidas = leer_imagenes(pdf, mudas)
                        escaneadas += len(mudas)
                    r = leer_pdf(pags, anclas, leidas)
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
                fichas.append({"ancla": a, "letras": len(x["texto"]), **{k: x[k] for k in ("paginas", "sin_texto", "escaneadas") if k in x}})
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
    parte = sum(bool(x.get("sin_texto")) and "escaneadas" not in x for _, x in t)
    rev.avisa(not parte, f"{parte} con páginas escaneadas como imagen, por leer")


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
