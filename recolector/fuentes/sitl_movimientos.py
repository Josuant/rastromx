"""Licencias, protestas, regresos, salidas y cambios de grupo, con nombre y fecha."""
import re
from collections import Counter

from lxml import html

from ..calidad import revisar_comun
from ..red import ErrorDescarga
from ..texto import fecha_iso, limpio, llano

NOMBRE = "movimientos"
BASE = "https://sitl.diputados.gob.mx/LXVI_leg/"
CUADRO = BASE + "estadistico_movimientos_de_diputadosnplxvi.php"
# Sección de la página -> (tipo, columna del cuadro oficial de totales)
TIPOS = {"solicitudes de licencia": ("licencia", 1), "protestas": ("protesta", 2), "reincorporaciones": ("regreso", 3),
         "sale de funciones": ("salida", 4), "cambio de g p": ("cambio", 5)}
GRUPOS = {"MORENA", "PAN", "PRI", "PVEM", "PT", "MC", "IND", "PRD", "SP"}
CAMBIO = re.compile(r"(.*?)\s*Deja de pertenecer al GP-\s*(\w+) y se integra al GP-\s*(\w+)$", re.I)


def _filas(texto):
    texto = re.sub(r"<(script|style).*?</\1>", "", texto, flags=re.S | re.I)
    for tr in html.fromstring(texto).iter("tr"):
        if not tr.xpath(".//tr"):
            yield [limpio(x.text_content()) for x in tr if x.tag in ("td", "th")]


def _seccion(s):
    return re.sub(r"[^a-z]+", " ", llano(s)).strip()


def leer_periodo(texto, periodo):
    salida, tipo, grupo = [], None, ""
    for r in _filas(texto):
        if not any(r) or r[0].startswith("Legislador"):
            continue
        if not any(r[1:]):
            if _seccion(r[0]) in TIPOS:
                tipo, grupo = TIPOS[_seccion(r[0])][0], ""
            elif r[0] in GRUPOS:
                grupo = r[0]
            else:
                raise ErrorDescarga(f"sección desconocida en movimientos: {r[0][:60]}")
            continue
        if len(r) != 6 or not tipo or not grupo:
            raise ErrorDescarga(f"fila inesperada en movimientos: {r[:2]}")
        nombre, fecha, entidad, distrito, categoria, suplente = (x.rstrip("* ") for x in r)      # «**»: nota al pie del SITL
        de = a = ""
        if tipo == "cambio":
            m = CAMBIO.match(nombre)
            if not m:
                raise ErrorDescarga(f"cambio de grupo sin origen o destino: {nombre[:80]}")
            nombre, de, a = m[1], m[2].upper(), m[3].upper()
        salida.append({"tipo": tipo, "nombre": nombre, "fecha": fecha_iso(fecha), "grupo": a or grupo, "grupo_anterior": de,
                       "entidad": entidad, "distrito_o_circunscripcion": distrito, "categoria": categoria,
                       "suplente": suplente, "periodo": periodo})
    return salida


def leer_totales(texto):
    """Renglón «Total por Legislatura» del cuadro oficial: {tipo: total}"""
    for r in _filas(texto):
        if r and _seccion(r[0]) == "total por legislatura":
            return {t: int(r[i]) for t, i in TIPOS.values()}
    raise ErrorDescarga("el cuadro de movimientos cambió de forma")


def bajar(cliente, anteriores=(), **_):
    cuadro = cliente.pedir(CUADRO, ("Total por Legislatura",)).texto
    periodos = dict.fromkeys((m[1], limpio(a.text_content())) for a in html.fromstring(cuadro).iter("a")
                             if (m := re.search(r"movimientos_de_diputados\w+\.php\?pert=(\d+)", a.get("href") or "")))
    filas = []
    for n, nombre in periodos:
        filas += leer_periodo(cliente.pedir(f"{BASE}movimientos_de_diputadosnplxvi.php?pert={n}", ("Legislador",)).texto, nombre)
    totales, cuenta = leer_totales(cuadro), Counter(f["tipo"] for f in filas)
    if any(cuenta[t] != n for t, n in totales.items()):
        raise ErrorDescarga(f"los nombres dan {dict(cuenta)} y el cuadro oficial {totales}")
    vistas, salida = Counter(), []
    for f in filas:
        k = f"{f['fecha'] or 'sin-fecha'}-{f['tipo']}-{llano(f['nombre']).replace(' ', '-')}"
        vistas[k] += 1
        salida.append({"clave": k if vistas[k] == 1 else f"{k}-{vistas[k]}", **f})
    return sorted(salida, key=lambda r: (r["fecha"] or "", r["clave"]))


def revisar(registros, anteriores, rev, hoy):
    revisar_comun(registros, anteriores, ("nombre", "grupo", "entidad"), rev, baja_max=0.03)
    sin = [r["clave"] for r in registros if not r["fecha"]]      # el SITL escribe «--»
    rev.exige(len(sin) <= 6, f"{len(sin)} movimientos sin fecha")
    rev.avisa(not sin, f"el SITL no da la fecha de: {sin[:5]}")
    dobles = [r["clave"] for r in registros if re.search(r"-\d$", r["clave"])]
    rev.avisa(not dobles, f"movimientos repetidos en el SITL: {dobles[:5]}")
