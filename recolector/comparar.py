"""Qué cambió entre una iniciativa y la vez anterior que se presentó (los pares de repetidas.py).

Compara solo lo que propone cambiar en la ley: deja fuera la exposición de motivos, los transitorios, las notas y
las firmas. No cuentan la puntuación, las mayúsculas, los acentos, «Artículo Único» por «Único», «4o.» por «4», el número de
un inciso ni los renglones de puntos («I. a VI. ...»), que solo dicen que esa parte de la ley no se toca. Un párrafo, o una frase de 8 palabras o más,
que sigue en otra parte de la otra versión no es un cambio: estaba repetido o se movió.

Ante la duda no se compara: si no se halla dónde empieza lo propuesto, o si alguno viene de un PDF (los renglones
cortados parecen cambios) y no resultan idénticos.
"""
import re
from difflib import SequenceMatcher

from . import almacen
from .enlaces import sin_ajenas
from .fuentes.gaceta_textos import SITIO, leer_dia, partes
from .texto import llano

FRASE = 8          # palabras seguidas que, si siguen en la otra versión, no cuentan
PARECIDO = 0.4     # para poner frente a frente dos párrafos
MAXIMO = 500       # palabras: más que eso, entre textos 90% iguales, es que el corte salió mal

FIRMA = re.compile(r"^(dad[oa] en|palacio legislativo|sal[oó]n de sesiones|c[aá]mara de diputados.{0,40}a \d|ciudad de m[eé]xico,? a|diputad[oa]s?\b.*r[uú]brica"
                   r"|\(?r[uú]brica|atentamente|recinto legislativo|sede de la comisi)", re.I)
NOTAS = re.compile(r"^(notas?|referencias|bibliograf\w*|fuentes?)\b.{0,20}$|^https?:|^\[?\d{1,2}\]?\s?\S.*(https?:|disponible en|consultado|ib[ií]dem|p\. ?\d|p[áa]g)", re.I)
VIGOR = re.compile(r"(entrar[aáà]n?|iniciar[aá]n?)\s+(su\s+)?(en\s+)?(vigor|vigencia)", re.I)
TRANSITORIOS = re.compile(r"^((r[eé]gimen|art[ií]culos?|disposici[oó]n(es)?)\s+)?t\s?r\s?a\s?n\s?s\s?i\s?t\s?o\s?r\s?i\s?[oa]\s?s?\b.{0,14}$", re.I)
TRANSITORIO = re.compile(r"^(art[ií]culo\s+)?([uú]nico|primero|el presente|este|la presente)", re.I)
PRIMERO = re.compile(r"^(art[ií]culo\s+)?(primero|[uú]nico|1o|1|uno)\b", re.I)
CAMBIA = re.compile(r"\b(se\s+)?(reform|adicion|derog|expid|modific|abrog|inscr[ií]b|declar|instituy|crea\b)", re.I)
DECRETO = re.compile(r"^(proyecto de |iniciativa con proyecto de )?decreto\b", re.I)
SIN_ARTICULO = re.compile(r"^(proyecto de |iniciativa con proyecto de )?(decreto )?(por el que|que|mediante el cual) ", re.I)


def propuesto(texto):
    """Los párrafos de lo que propone, o None si no se halla dónde empieza."""
    lineas = [re.sub(r"\s+", " ", x).strip() for x in re.sub(r"P[áa]gina \d+ de \d+", " ", texto).split("\n")]
    lineas = [x for x in lineas if x]
    inicios = [i for i, x in enumerate(lineas) if PRIMERO.match(x) and CAMBIA.search(x[:400]) and not VIGOR.search(x[:300])]
    if not inicios:       # sin artículo único: «Decreto por el que se reforma…» y enseguida el texto
        inicios = [i + 1 for i, x in enumerate(lineas[:-1]) if i > len(lineas) * .3 and len(x) < 900 and SIN_ARTICULO.match(x) and CAMBIA.search(x)
                   and re.match(r"^(art[ií]culo|ley |t[ií]tulo|cap[ií]tulo|[uú]nico|primero)", lineas[i + 1], re.I)]
    if not inicios:
        return None
    # El último, salvo que uno anterior esté bajo el mismo «Decreto» (el artículo 1 de una ley nueva, por ejemplo)
    titulo = max((i for i, x in enumerate(lineas[:inicios[-1]]) if DECRETO.match(x)), default=None)
    ini = next((i for i in inicios if titulo is not None and i > titulo), inicios[-1])
    resto = range(ini + 1, len(lineas))
    fin = next((i for i in resto if TRANSITORIOS.match(lineas[i])), None)
    if fin is None:
        fin = next((i for i in resto if VIGOR.search(lineas[i]) and TRANSITORIO.match(lineas[i])), len(lineas))
    fin = min(fin, next((i for i in resto if FIRMA.match(lineas[i]) or NOTAS.match(lineas[i])), len(lineas)))
    return [x for x in lineas[ini:fin] if llano(x)]


NUMERO = r"(?:articulo )?(?:\d+|[ivxl]+|[a-z])(?: (?:bis|ter|quater|quinquies))?"


def _puntos(p):
    """«I. a VI. ...», o solo «Artículo 108.» con los puntos en el renglón siguiente."""
    c = " ".join(x for x in _palabras(p) if x)
    return bool(re.search(r"\.\s?\.\s?\.|…", p)) and len(c.split()) <= 6 or bool(re.fullmatch(rf"{NUMERO}(?: (?:a|al|y) {NUMERO})?", c))


def _palabras(p):
    """Una forma por cada palabra escrita; vacía si no cuenta."""
    w = [re.sub(r"^(\d+)[oa]$", r"\1", llano(x)) for x in p.split()]
    if len(w) > 1 and w[0] == "articulo" and re.match(r"(unico|primero|segundo|tercero|cuarto|quinto)$", w[1]):
        w[0] = ""
    return w


def _clave(p):
    return " ".join(x for x in _palabras(p) if x)


def _inicio(p):
    """Lo que numera un párrafo («artículo 7», «XXVI Bis», «a»), para saber si la otra versión lo dejó en puntos."""
    m = re.match(rf"({NUMERO})\b", _clave(p))
    return m[1] if m else "-"


def _une(x, y):
    """Junta dos párrafos seguidos de `y` si juntos son uno de `x`: la Gaceta a veces los parte."""
    j = 0
    while j < len(y) - 1:
        a, b = _clave(y[j]).split(), _clave(y[j + 1]).split()
        for p in x:
            w = _clave(p).split()
            sim = [SequenceMatcher(None, w, z, autojunk=False).ratio() for z in (a + b, a, b)]
            if sim[0] >= 0.85 and sim[0] > max(sim[1:]) + 0.03:
                y = [*y[:j], y[j] + " " + y[j + 1], *y[j + 2:]]
                break
        else:
            j += 1
    return y


def _parejas(x, y):
    """Pone frente a frente los párrafos que más se parecen, sin cambiar el orden: [(viejo o None, nuevo o None)]."""
    px, py = [_clave(p).split() for p in x], [_clave(p).split() for p in y]
    sim = [[SequenceMatcher(None, a, b, autojunk=False).ratio() for b in py] for a in px]
    mejor = [[0.0] * (len(y) + 1) for _ in range(len(x) + 1)]
    for i in range(len(x) - 1, -1, -1):
        for j in range(len(y) - 1, -1, -1):
            junto = sim[i][j] + mejor[i + 1][j + 1] if sim[i][j] >= PARECIDO else 0
            mejor[i][j] = max(junto, mejor[i + 1][j], mejor[i][j + 1])
    i = j = 0
    while i < len(x) or j < len(y):
        if i < len(x) and j < len(y) and sim[i][j] >= PARECIDO and mejor[i][j] == sim[i][j] + mejor[i + 1][j + 1]:
            yield x[i], y[j]
            i, j = i + 1, j + 1
        elif j == len(y) or (i < len(x) and mejor[i][j] == mejor[i + 1][j]):
            yield x[i], None
            i += 1
        else:
            yield None, y[j]
            j += 1


def _marcas(x, y, todo_x, todo_y):
    """Trozos alternados de cada párrafo: los pares no cambian, los impares sí. Y cuántas palabras cambian."""
    a, b = (x or "").split(), (y or "").split()
    na, nb = _palabras(x or ""), _palabras(y or "")
    if len(na) > 1 and len(nb) > 1 and all(re.fullmatch(r"\d+|[ivxl]+|[a-z]", z[0]) and re.search(r"[.)\-]$", w[0]) for z, w in ((na, a), (nb, b))):
        na[0] = nb[0] = ""           # el mismo inciso con otro número
    lados, n = ([""], [""]), 0
    for op, i, j, k, l in SequenceMatcher(None, na, nb, autojunk=False).get_opcodes():
        # «semi remolque» y «semiremolque» son lo mismo
        igual = op == "equal" or llano("".join(a[i:j])).replace(" ", "") == llano("".join(b[k:l])).replace(" ", "")
        for lado, trozo, w, otro in ((lados[0], a[i:j], na[i:j], todo_y), (lados[1], b[k:l], nb[k:l], todo_x)):
            if not trozo:
                continue
            t = " ".join(trozo)
            w = " ".join(w).split()
            cambia = not igual and bool(w) and not (len(w) >= FRASE and f" {' '.join(w)} " in otro)
            n += len(w) if cambia else 0
            if cambia == (len(lado) % 2 == 0):
                lado[-1] = (lado[-1] + " " + t).strip()
            else:
                lado.append(t)
    return lados[0] if x else 0, lados[1] if y else 0, n


def comparar(antes, ahora):
    """(palabras que cambian, filas): cada fila es cuántos párrafos siguen igual, o [antes, ahora].

    Donde un lado no lo tiene va 0; o 1 si ahí puso «...», es decir, que deja esa parte como está en la ley."""
    a, b = [_clave(x) if not _puntos(x) else "" for x in antes], [_clave(x) if not _puntos(x) else "" for x in ahora]
    todo_a, todo_b = (f" {' '.join(' '.join(z).split())} " for z in (a, b))
    puntos_a, puntos_b = ({n for x in z if _puntos(x) for n in (_inicio(x), re.split(r" (?:a|al|y) ", _clave(x))[-1])} - {"-"} for z in (antes, ahora))
    filas, iguales, total = [], 0, 0
    for op, i, j, k, l in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal" or "".join(a[i:j]).replace(" ", "") == "".join(b[k:l]).replace(" ", ""):       # o el mismo texto, partido distinto
            iguales += sum(map(bool, b[k:l]))
            continue
        vieja, nueva = [x for x, z in zip(antes[i:j], a[i:j]) if z], [x for x, z in zip(ahora[k:l], b[k:l]) if z]
        vieja, nueva = _une(nueva, vieja), _une(vieja, nueva)
        for x, y in _parejas(vieja, nueva):
            x2, y2, n = _marcas(x, y, todo_a, todo_b)
            if not n:
                iguales += y is not None
                continue
            if iguales:
                filas.append(iguales)
            iguales, total = 0, total + n
            filas.append([x2 or int("" in a[i:j] or _inicio(y) in puntos_a), y2 or int("" in b[k:l] or _inicio(x) in puntos_b)])
    if iguales:
        filas.append(iguales)
    return total, filas


def armar(datos, registros, filas):
    """{clave en el sitio: 0 si propone lo mismo, [palabras, filas] si cambia, null si no se puede comparar}."""
    from .publicar import clave_sitio
    limpias = {clave_sitio(r): r for r in sin_ajenas(datos, registros)}
    pares = [(f["rp"], clave_sitio(r)) for f, r in zip(filas, registros) if f.get("rp")]
    escaneados = {r["clave"] + ("#" + t["ancla"] if t["ancla"] else "") for r in almacen.leer(datos / "textos.jsonl") for t in r["textos"] if t.get("escaneadas")}
    dias, salida = {}, {}

    def lee(k):
        u = limpias[k]["gaceta_url"]
        dia, corta = partes(u)[2], u.replace(SITIO, "")
        if dia not in dias:
            dias[dia] = leer_dia(datos, dia)
        return propuesto(dias[dia].get(corta, "")), ".pdf" in u.lower() or corta in escaneados

    for a, b in pares:
        (x, pdf_x), (y, pdf_y) = lee(a), lee(b)
        salida[b] = None
        if x and y:
            n, r = comparar(x, y)
            if not n:
                salida[b] = 0
            elif n <= MAXIMO and not (pdf_x or pdf_y):
                salida[b] = [n, r]
    return salida
