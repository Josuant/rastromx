"""Índices de iniciativas de la Gaceta Parlamentaria, solo de los días en que el SITL deja huecos.

Cada registro es un anexo, con las iniciativas que lista y dónde empieza cada una. Aquí no se decide
a cuál iniciativa del SITL corresponden: eso lo hace `cruces.gaceta_de_iniciativas`.
"""
import io
import logging
import re
from datetime import date, timedelta

from lxml import html

from .. import almacen
from ..calidad import revisar_comun
from ..red import ErrorDescarga, NoExiste
from ..texto import limpio, llano

NOMBRE = "gaceta"
SITIO = "https://gaceta.diputados.gob.mx"
MESES = "ene feb mar abr may jun jul ago sep oct nov dic".split()
TOPE = 90          # anexos por corrida: lo que falte sigue al día siguiente
AMPLIO_DESDE = "2026-09-01"   # para lo anterior solo se busca cerca de su fecha
SIN_BITACORA = ("iniciativas",)
RECIENTE = 10      # días en que la Gaceta todavía puede agregar anexos


def ruta_dia(f):
    a, m, _ = f.split("-")
    return f"/Gaceta/66/{a}/{MESES[int(m) - 1]}/{f.replace('-', '')}.html"


def anexos(texto, f):
    """Rutas de los anexos I y II (comunicaciones e iniciativas) que enlaza una página de la Gaceta."""
    dia = f.replace("-", "")
    vistos = re.findall(r'href="(/(?:Gaceta|PDF)/66/[^"#\s]+?\.(?:html|pdf))', texto, re.I)
    return list(dict.fromkeys(v for v in vistos if re.search(rf"/{dia}-(?:I|II)(?:-\d+)*\.(?:html|pdf)$", v)))


def leer_html(texto):
    """[[ancla, título], …] según las anclas «Iniciativa1», «Iniciativa2»…"""
    doc = html.fromstring(texto.encode("utf-8"), parser=html.HTMLParser(encoding="utf-8"))
    salida = {}
    for a in doc.iter("a"):
        h = (a.get("href") or "").strip()
        if re.fullmatch(r"#Iniciativa[A-Za-z]*\d+", h) and limpio(a.text_content()):
            salida.setdefault(h, limpio(a.text_content()))
    return [[k, v] for k, v in salida.items()]


EMPIEZA = re.compile(r"(?:Que|De|Del|Por|Con|Iniciativa|Proyecto)\b")
# Un título termina con quién lo firma. Se mira sin espacios: algunos PDF los traen sueltos («More na»)
FIRMA = re.compile(r"cargode|suscrit|presentad|firmad|remitid|enviad")
CIERRA = re.compile(r"(?:parlamentario(?:de(?:l)?\w+)?|diputad[oa]s?\w*|partido|morena|pan|pvem|pri|pt|ciudadano|congresode\w+)$")


def junto(s):
    return llano(s).replace(" ", "")


def leer_contenido(texto):
    """Lo mismo, desde la portada de un anexo en PDF. Los números de página vienen aparte, en orden:
    si no hay uno por iniciativa, no se adivina y el anexo se queda sin leer."""
    m = re.search(r"\bIniciativas?\b(.*?)(?:\bAnexo\s+I|\Z)", texto, re.S)
    titulos, paginas = [], []
    for r in map(limpio, m[1].split("\n") if m else []):
        n = re.match(r"(\d{1,4})(?:\s+(?=Que |De |Por |Con |Iniciativa )|$)", r)
        if n:
            paginas.append(int(n[1]))
            r = r[n.end():]
            if not r:
                continue
        if not r or re.match(r"(?:CONTENIDO|Gaceta|Parlamentaria$|Año |(?:Lunes|Martes|Miércoles|Jueves|Viernes) \d)", r):
            continue
        previo = titulos[-1] if titulos else ""
        if not titulos or n or (EMPIEZA.match(r) and FIRMA.search(junto(previo)) and CIERRA.search(junto(previo))):
            titulos.append(r)
        elif previo.endswith("-"):
            titulos[-1] = previo[:-1] + r
        else:
            titulos[-1] = previo + " " + r
    if len(titulos) == 1 and not paginas:
        return [["#page=2", titulos[0]]]     # el anexo entero es esa iniciativa, tras la portada
    if len(titulos) != len(paginas) or paginas != sorted(set(paginas)):
        return []
    return [[f"#page={p}", t] for p, t in zip(paginas, titulos)]


def portada(contenido):
    from pypdf import PdfReader
    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    texto = ""
    for p in PdfReader(io.BytesIO(contenido)).pages[:4]:     # el índice puede ocupar más de una página
        texto += p.extract_text() + "\n"
        if re.search(r"\bAnexo\s+I", texto):
            break
    return texto


def dias_por_leer(iniciativas, leidos, hoy):
    """Días hábiles de la Gaceta donde pueden estar las iniciativas sin enlace, del más reciente al más viejo.

    El SITL suele fecharlas el día en que se turnan, hasta tres meses después de publicadas.
    """
    dias = set()
    for r in iniciativas:
        if r["gaceta_url"] or not r["fecha"]:
            continue
        f = date.fromisoformat(r["fecha"])
        antes, despues = (90, 10) if r["fecha"] >= AMPLIO_DESDE else (8, 8)
        if r.get("mal_enlace"):              # el SITL dio otro documento: el suyo es de ese día o del que se presentó
            antes = despues = 0
        dias |= {f + timedelta(d) for d in range(-antes, despues + 1)}
        if r["gaceta_fecha"]:
            dias.add(date.fromisoformat(r["gaceta_fecha"]))
    fijo = (date.fromisoformat(hoy) - timedelta(RECIENTE)).isoformat()
    dias = {d.isoformat() for d in dias if d.weekday() < 5}
    return sorted((d for d in dias if "2024-09-01" <= d <= hoy and (d not in leidos or d >= fijo)), reverse=True)


def bajar(cliente, anteriores=(), datos=None, hoy=None, tope=TOPE, **_):
    hoy = hoy or date.today().isoformat()
    tengo = {r["clave"]: r for r in anteriores}
    leidos = {r["fecha"] for r in anteriores if r["clave"] == r["fecha"]}      # solo los días terminados
    fijo = (date.fromisoformat(hoy) - timedelta(RECIENTE)).isoformat()
    pedidos = 0
    from ..enlaces import sin_ajenas          # aquí y no arriba: enlaces.py usa este módulo
    for f in dias_por_leer(sin_ajenas(datos, almacen.leer(datos / "iniciativas.jsonl")), leidos, hoy):
        if pedidos >= tope:
            break
        try:
            cola = anexos(cliente.pedir(SITIO + ruta_dia(f), codificacion="latin-1").texto, f)
        except NoExiste:                     # ese día no hubo Gaceta
            cola = []
        pedidos += 1
        for ruta in cola:                    # la cola crece con los anexos que enlaza el índice II
            crece = f >= fijo and re.search(r"-I{1,2}\.html$", ruta)     # todavía puede cambiar: se relee
            if ruta in tengo and not crece:
                continue
            pedidos += 1
            try:
                if ruta.endswith(".pdf"):
                    try:
                        lista = leer_contenido(portada(cliente.pedir_pdf(SITIO + ruta)))
                    except ErrorDescarga:
                        raise
                    except Exception:        # un PDF dañado no detiene a los demás; se queda sin lista
                        lista = []
                else:
                    t = cliente.pedir(SITIO + ruta, codificacion="latin-1").texto
                    cola += [x for x in anexos(t, f) if x not in cola]
                    lista = leer_html(t)
            except NoExiste:
                lista = []
            tengo[ruta] = {"clave": ruta, "fecha": f, "iniciativas": lista}
        tengo[f] = {"clave": f, "fecha": f, "iniciativas": []}
    return sorted(tengo.values(), key=lambda r: (r["fecha"], r["clave"]))


def revisar(registros, anteriores, rev, hoy):
    revisar_comun(registros, anteriores, ("fecha",), rev, baja_max=0)
    con = [r for r in registros if r["clave"].endswith(".html") and re.search(r"-II-", r["clave"])]
    vacios = [r["clave"] for r in con if not r["iniciativas"]]
    rev.exige(len(vacios) <= max(5, len(con) * 0.1), f"{len(vacios)} de {len(con)} anexos sin iniciativas: cambió la forma de la Gaceta")
    pdf = [r for r in registros if re.search(r"-II-.*pdf$", r["clave"])]
    mudos = [r["clave"] for r in pdf if not r["iniciativas"]]
    rev.avisa(not mudos, f"{len(mudos)} de {len(pdf)} anexos en PDF sin índice legible: {mudos[-3:]}")
