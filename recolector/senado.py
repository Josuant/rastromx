"""Con cuántos votos aprobó el Senado cada dictamen.

El sitio del Senado no permite consultas automáticas, así que se usan tres documentos de la Cámara de Diputados:
el proceso legislativo del SITL, la portada del expediente de cada decreto (biblioteca) y, si no coinciden, el acta
de la sesión del Senado que viene en ese expediente. Nunca se elige por parecido: o coinciden, o el acta lo dice, o
se publican las dos cifras.
"""
import re
import unicodedata

from .destino import iso
from .texto import limpio

FECHA = r"(\d{1,2})\S? de (\w+) (?:del? )?(\d{4})"
SENADORES = 128      # con más votos que estos no es el Senado; Diputados no sesiona con menos de 251
MINIMO = 43          # un tercio: con menos, es la votación de una comisión
PASO = re.compile(r"(?:^|\s)\d{1,2}\. (?=[A-ZÁÉÍÓÚÑ])")
FAVOR = r"(\d{2,3}) ?(?:votos? )?(?:son )?(?:a favor|en pro)"
CONTRA = r"(\d{1,3}) ?(?:votos? )?(?:son )?(?:en )?contra"
ABSTENCION = r"(\d{1,3}) ?(?:votos? )?(?:de |en )?abstenci"
NUMEROS = {"cero": "0", "ningun": "0", "ninguno": "0", "ninguna": "0", "un": "1", "uno": "1", "una": "1", "dos": "2", "tres": "3", "cuatro": "4", "cinco": "5"}


def es_senado(v):
    return v is not None and MINIMO <= sum(x or 0 for x in v) <= SENADORES


def cuenta(texto):
    """[a favor, en contra, abstenciones] del primer resultado del texto; None en lo que no se dice."""
    f = re.search(FAVOR, texto, re.I) or re.search(r"votación nominal por (\d{2,3})\b", texto, re.I)
    if not f:
        return None
    resto = re.split(FAVOR, texto[f.end():], maxsplit=1, flags=re.I)[0][:90]
    c, a = re.search(CONTRA, resto, re.I), re.search(ABSTENCION, resto, re.I)
    return [int(f[1]), int(c[1]) if c else None, int(a[1]) if a else None]


def del_sitl(proceso):
    """[(fecha, cuenta)] de las votaciones del Senado en el proceso legislativo, en orden."""
    salida = []
    for paso in PASO.split(limpio(proceso)):
        # La cámara no se toma del texto: el SITL a veces pone una por otra. El número de votos no engaña
        m = re.search(r"aprobad|votación nominal", paso, re.I)
        if not m:
            continue
        f = re.search(FECHA, paso)
        partes = [x for x in re.split(r"(?=\bbloque\b)", paso[m.start():])] if "bloque" in paso else [paso[m.start():]]
        for v in map(cuenta, partes):
            if es_senado(v):
                salida.append((iso(*f.groups()) if f else "", v))
    return salida


def de_portada(texto):
    """Lo mismo, de la portada del expediente: «05-11-2025 … APROBACIÓN en lo general…, por 82 votos en pro, 34 en contra»."""
    salida = []
    for m in re.finditer(FAVOR, texto, re.I):
        v = cuenta(texto[m.start():m.end() + 90])
        if es_senado(v):
            f = re.findall(r"\b(\d\d)-(\d\d)-(\d{4})\b", texto[:m.start()])
            v = (f"{f[-1][2]}-{f[-1][1]}-{f[-1][0]}" if f else "", v)
            if v not in salida:
                salida.append(v)
    return salida


def de_acta(texto):
    """[(cuenta, si es la votación en lo general)] de los resultados que se leyeron en voz alta."""
    t = llano_con_numeros(texto)
    salida = []
    for m in re.finditer(r"(?:emitieron|recibieron|registraron) .{0,220}|\d{2,3} votos (?:a favor|en pro),? \d+ (?:votos )?en contra.{0,60}", t):
        dicho = re.split(r"\b(?:preside|el president|la president)", re.sub(r"^\D+ (?=\d|1 total|votos|a favor|en pro)", "", m[0]))[0]
        f = re.search(r"(\d+) (?:votos? )?(?:son )?(?:a favor|en pro)", dicho) or re.search(r"(?:a favor|en pro):? (\d+)", dicho)
        if not f:
            continue
        c = re.search(r"(\d+) (?:votos? )?(?:son )?en contra", dicho) or re.search(r"en contra:? (\d+)", dicho)
        a = re.search(r"(\d+) (?:votos? )?(?:en )?abstenci", dicho) or re.search(r"abstenci\w+:? (\d+)", dicho)
        total = re.match(r"(?:1 total de )?(\d+) votos(?! a favor| en pro)", dicho)
        # Si alguien vota después de leído el resultado, el número leído ya no es el definitivo
        if re.search(r"adicional|se acaba de|acaba de|corrige|\b1 mas\b|con (?:la|el) (?:del|de la) senador", t[m.start():m.end() + 120]):
            continue
        n = [int(f[1]), int(c[1]) if c else 0, int(a[1]) if a else 0]
        if total and int(total[1]) != sum(n) or not total and not c or not es_senado(n):
            continue
        # «Quedan aprobados los artículos 2, 3 y 5…» es la votación de los reservados, aunque después se diga
        # que todo el decreto queda aprobado en lo general
        aprueba = re.search(r"(?:aprobad|aprueba)\w*(.{0,80})", t[m.start():m.end() + 260])
        antes = aprueba and aprueba[1].split("en lo general")
        salida.append((n, bool(antes and len(antes) > 1 and not re.search(r"articulo|reserva|encabezado", antes[0]))))
    return salida


def llano_con_numeros(texto):
    """Sin acentos ni mayúsculas, con «cero» como 0. Conserva la puntuación: separa una cifra de la siguiente."""
    t = unicodedata.normalize("NFKD", limpio(texto)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[a-z]+", lambda m: NUMEROS.get(m[0], m[0]), t)


def misma(a, b):
    """Iguales, si lo que una calla la otra lo tiene en cero."""
    return all((x or 0) == (y or 0) for x, y in zip(a, b))


def ultima(votos):
    """La última vez que votó. Si ese día hubo varias votaciones, todas."""
    if not votos:
        return "", []
    f = votos[-1][0]
    return f, [v for g, v in votos if g == f]


def mas_completa(s, p):
    """¿El SITL solo dice los votos a favor, y son los mismos? Entonces no contradice a la portada."""
    return len(s) == len(p) and all(a[0] == b[0] and a[1] is None and a[2] is None for a, b in zip(s, p))


def acuerdo(s, p):
    """Las cuentas en que ambas fuentes coinciden, o []. La portada a veces agrega votaciones de artículos reservados."""
    if len(s) == 1:
        return [b for b in p if misma(s[0], b)][:1]
    return p if len(s) == len(p) and all(misma(a, b) for a, b in zip(s, p)) else []


def pide_acta(sitl, portada):
    s, p = ultima(sitl)[1], ultima(portada)[1]
    return len(s) == len(p) == 1 and not acuerdo(s, p) and not mas_completa(s, p)


def resultado(proceso, expediente=None, fecha=""):
    """{f: fecha, e: de dónde sale, v: cuentas} o None. `e`: dos (coinciden), acta, sitl, biblioteca o difieren.

    Con «difieren», v trae lo que dice el SITL y b lo que dice la biblioteca. `fecha`: la que el SITL da por separado;
    desempata si el texto y la portada traen fechas distintas. Si no desempata, no se publica fecha."""
    e = expediente or {}
    (fs, s), (fp, p) = ultima(del_sitl(proceso)), ultima([tuple(x) for x in e.get("portada", ())])
    if not s and not p:
        return None
    f = fs or fp if fs == fp or not (fs and fp) else fecha if fecha in (fs, fp) else ""
    if not p:
        return {"f": f, "e": "sitl", "v": s}
    if not s or mas_completa(s, p) and not acuerdo(s, p):
        return {"f": f, "e": "biblioteca", "v": p}
    if acuerdo(s, p):
        return {"f": f, "e": "dos", "v": [[x or 0 for x in v] for v in acuerdo(s, p)]}
    if len(s) == len(p) == 1:
        # Solo cuenta la votación en lo general: la de artículos reservados es otra
        leidas = [n for n, general in e.get("acta") or () if general]
        dice = [any(misma(n, x) for n in leidas) for x in (s[0], p[0])]
        if dice[0] != dice[1]:
            return {"f": f, "e": "acta", "v": [[x or 0 for x in (s if dice[0] else p)[0]]]}
    return {"f": f, "e": "difieren", "v": s, "b": p}
