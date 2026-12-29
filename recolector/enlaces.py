"""Enlaces del SITL a la Gaceta que abren el documento de otra iniciativa.

Se marca un enlace solo si el documento no dice lo que dicen el título y el resumen oficiales. Si además no
nombra a quien la presentó, basta con menos diferencia. Lo que no se lee bien (páginas escaneadas) no se juzga,
y ante la duda el enlace del SITL se queda.
"""
import json
import math
import re
from collections import Counter
from functools import lru_cache

from . import almacen
from .fuentes.gaceta_textos import SITIO, leer_dia, partes
from .texto import llano

MINIMO = 1500      # letras: con menos texto no se juzga
BREVE = 5          # palabras: un resumen más corto no basta para descartar un enlace
LEGIBLE = 0.8      # parte de las palabras del documento que debe existir en títulos y resúmenes
# (título, resumen): qué tanto debe decir el documento de cada uno. Por debajo de ambos, es de otra
OTRA_PERSONA = ((0.8, 0.65),)
MISMA_PERSONA = ((0.7, 0.45), (0.3, 0.65))
COLECTIVO = re.compile(r"(?:a cargo de|suscrit[ao] por|presentad[ao] por) l[ao]s (?:y l[ao]s )?(?:diputad|legislador|integrantes)")

UNA = re.compile(r"a cargo (?:del diputado|de la diputada)")


def ajenas(datos):
    """Las claves de las iniciativas cuyo enlace del SITL abre otro documento."""
    return _malas(datos) | set(a_mano(datos))


def _revisados(datos):
    ruta = datos / "correcciones.json"
    c = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
    return {k: x["gaceta_url"] for k, x in c.items() if "gaceta_url" in x}


def a_mano(datos):
    """{clave: enlace correcto}: los que alguien revisó y puso en correcciones.json."""
    return {k: u for k, u in _revisados(datos).items() if u}


def _malas(datos):
    """Las que detecta el programa y las que alguien revisó y dejó sin enlace («gaceta_url»: "")."""
    return _automaticas(datos) | {k for k, u in _revisados(datos).items() if not u}


def _automaticas(datos):
    marca = lambda n: (datos / n).stat().st_mtime_ns if (datos / n).exists() else 0
    return _ajenas(datos, marca("iniciativas.jsonl"), marca("textos.jsonl"))


def sin_ajenas(datos, iniciativas):
    """Las mismas iniciativas, sin los enlaces equivocados: se buscan como si el SITL no los diera."""
    malas, mano = _malas(datos), a_mano(datos)
    iniciativas = [{**r, "gaceta_url": mano[r["clave"]]} if r["clave"] in mano else r for r in iniciativas]
    dia = lambda r: "-".join(re.fullmatch(r"(\d{4})(\d\d)(\d\d)", partes(r["gaceta_url"])[2]).groups())
    # El documento correcto suele estar el mismo día, junto al equivocado
    return [{**r, "gaceta_url": "", "gaceta_fecha": dia(r), "mal_enlace": True} if r["clave"] in malas and r["clave"] not in mano else r for r in iniciativas]


def _palabras(t):
    return {w for w in llano(t).split() if len(w) > 3 or w.isdigit()}


@lru_cache(maxsize=2)
def _ajenas(datos, *_):
    ini = almacen.leer(datos / "iniciativas.jsonl")
    titulo, resumen = ({r["clave"]: _palabras(r[c]) for r in ini} for c in ("titulo", "sinopsis"))
    vocabulario, medida = set(), {}
    for nombre, grupo in (("t", titulo), ("r", resumen)):
        veces = Counter(w for p in grupo.values() for w in p)
        vocabulario |= set(veces)
        medida[nombre] = {w: math.log((len(ini) + 1) / n) for w, n in veces.items()}     # pesan más las poco comunes

    def dice(m, palabras, texto):
        total = sum(medida[m][w] for w in palabras)
        return sum(medida[m][w] for w in palabras if w in texto) / total if total else 1

    dias, malas = {}, set()
    for r in ini:
        ruta, _, dia = partes(r["gaceta_url"])
        if not dia:
            continue
        if dia not in dias:
            dias[dia] = leer_dia(datos, dia)
        if len(resumen[r["clave"]]) < BREVE:
            continue
        texto = dias[dia].get(r["gaceta_url"].replace(SITIO, ""), "")
        if dice("t", titulo[r["clave"]], llano(texto[:4000]).replace(" ", "")) >= 0.8:        # la gran mayoría
            continue
        plano = llano(texto)
        junto = plano.replace(" ", "")                     # aguanta los espacios que el PDF mete a media palabra
        largas = [w for w in plano.split() if len(w) > 4]
        if len(junto) < MINIMO or sum(w in vocabulario for w in largas) < LEGIBLE * len(largas):
            continue
        t, s = dice("t", titulo[r["clave"]], junto), dice("r", resumen[r["clave"]], junto)
        n = [w for w in llano(r["autor"]).split() if len(w) > 2]
        nombrada = n and n[0] in junto and sum(w in junto for w in n) >= len(n) / 2 or not n \
            or COLECTIVO.search(plano[:1500]) and not UNA.search(plano[:1500])
        if any(t < a and s < b for a, b in (MISMA_PERSONA if nombrada else OTRA_PERSONA)):
            malas.add(r["clave"])
    return frozenset(malas)
