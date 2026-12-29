"""La semana en la Cámara: una página por semana con votaciones (semana/AAAA-MM-DD.html, el lunes) y la lista (semanas.html).

Se arma sola con los datos publicados. Las cuentas son las del boletín de correo (boletin.py). Sin votaciones no hay
edición: en los recesos saldría casi vacía. No llevan la fecha de consulta: cambiarían todas, todos los días.
"""
import hashlib
import json
import re
import shutil
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlencode

from . import almacen
from .boletin import Semana, carga, corta, mil, png
from .paginas import SITIO, e, encabezado
from .reporte import ARCO, clave, dia, hemiciclo, linea, marca, rango
from .texto import llano

DESDE = "2026-08-31"           # la primera semana del periodo que empezó el 1 de septiembre de 2026
DIAS = "Lunes Martes Miércoles Jueves Viernes Sábado Domingo".split()
MES = "ene feb mar abr may jun jul ago sep oct nov dic".split()


# ---------------------------------------------------------------- títulos cortos
def leyes_en(t, leyes):
    """Las leyes que nombra el título, en orden. None si queda alguna sin reconocer: no se da un número dudoso."""
    t = re.sub(r",? reglamentaria de .*?mexicanos", "", llano(t))
    hallo = []
    for n in ["Ley de Amparo", *leyes]:
        i = t.find(llano(n))
        if i >= 0:
            hallo.append((i, n))
            t = t.replace(llano(n), "#" * len(llano(n)))
    return None if re.search(r"\b(ley|leyes|codigo|constitucion politica)\b", t) else [n for _, n in sorted(hallo)]


def con_articulo(n):
    if n.startswith("Constitución Política"):
        return "la Constitución"
    return ("el " if n.startswith(("Código", "Reglamento", "Presupuesto", "Estatuto")) else "la ") + n


def materia(t, leyes):
    """Lo que sigue al último «en materia de», si no es parte del nombre de una ley."""
    m = re.search(r".*\ben materia (del? |electoral$)([^;]*)$", t)
    if not m:
        return ""
    if m[1] == "electoral":
        return "Materia electoral"
    if len(m[2]) > 129 or any(llano(m[2]).startswith(llano(n).split(" en materia de ")[1][:20]) for n in leyes if " en materia de " in llano(n)):
        return ""
    return m[2][:1].upper() + m[2][1:]


def nueva(t):
    """El nombre de la ley que se expide; llega hasta donde empieza otra cosa, no hasta la primera coma."""
    m = re.search(r"\bexpiden? ((?:la|el) (?:Ley|Código) .+?)(?=;|,? y se |,? reglamentaria |$)(; (?:la|el) (?:Ley|Código))?", t, re.I)
    return f"Se expide {m[1]}" + (" y otras leyes" if m[2] else "") if m else ""


def breve(titulo, leyes):
    """Un título corto con las palabras del oficial, por reglas fijas. Si ninguna aplica, el oficial. leyes: sus nombres, del más largo al más corto."""
    t = re.sub(r"\s+", " ", titulo).strip().rstrip(".")
    m = re.search(r"\bdeclara (.+)$", t)
    if m and len(m[1]) < 150:
        return "Se declara " + re.sub(r",? como:? ", " como ", re.sub(r"^al año", "el año", m[1]), count=1)
    if re.search(r"\bdel (decreto|diverso)\b|\bdiversos? decretos?\b|artículos? transitorios? .*\bexpiden? ", t, re.I):      # cambia un decreto anterior, no la ley
        return corta(t, 170)
    if x := nueva(t):
        return x if len(x) < 200 else corta(t, 170)
    ls = leyes_en(t, leyes)
    cambia = re.search(r"reforma|adiciona|deroga", t, re.I) and not re.search(r"expide|abroga", t, re.I)
    que = ""
    if ls and cambia:
        otras = len(ls) - 1
        que = re.sub(r"^a el ", "al ", "a " + con_articulo(ls[0])) + (f" y {otras} leyes más" if otras > 1 else " y a otra ley" if otras else "")
    if "transitori" in t and que:
        return f"Artículos transitorios de la reforma {que}"
    return materia(t, leyes) or (f"Cambios {que}" if que else corta(t, 170))


# ---------------------------------------------------------------- la página
def liga(**q):
    return "../?" + urlencode(q)


def plural(n, palabra):
    return " ".join([mil(n), *(p + "s" * (n != 1) for p in palabra.split())])


def firma(oscuro=False):
    return f'<div class="fi">{marca("#fff" if oscuro else "#111", "#111" if oscuro else "#fff", 30)}RastroMX</div>'


def grupos(v):
    return sorted(v["g"], key=lambda g: ARCO.index(g) if g in ARCO else 99)


def sin_voto(t):
    return t[2] + t[3] + t[4]


def cuenta(v):
    t = v["t"]
    return f'<p class="cu"><b>{t[0]}</b> a favor <b>{t[1]}</b> en contra <b>{sin_voto(t)}</b> sin votar{" o en abstención" * bool(t[2])}</p>'


def tira(v):
    t = v["t"]
    partes = [(v["g"][g][0], linea(g)[0]) for g in grupos(v)] + [(t[1], "#111"), (sin_voto(t), "#d9d9d4")]
    return '<div class="tira" aria-hidden="true">' + "".join(f'<i style="flex:{n};background:{c}"></i>' for n, c in partes if n) + "</div>"


def despues(d):
    """Qué pasó tras la votación, con la fecha del hecho cuando el SITL la da."""
    x, el = d.get("x"), lambda f: f" el {dia(f, True)}" if f else ""
    return {"senado": "Pasó al Senado" + el(d.get("xf")), "ejecutivo": "Pasó al Ejecutivo para publicarse", "dof": "Se publicó en el Diario Oficial" + el(d.get("df")),
            "vuelve": "El Senado la devolvió" + el(d.get("xf")), "estados": "Pasó a los congresos locales"}.get(x, "")


def detalles(a):
    s = "".join(f'<p>Artículos reservados: <b>{o["t"][0]}</b> a favor y <b>{o["t"][1]}</b> en contra.</p>' for o in a["v"][1:] if "reservados en" in o["e"])
    n = len(a["d"].get("i", []))
    pie = [x for x in (f"Reúne {n} iniciativas" if n > 1 else "", despues(a["d"])) if x]
    return s + (f'<p>{". ".join(pie)}.</p>' if pie else "")


def barras(xs):
    """[(texto, liga, n, color)]"""
    tope = max(n for *_, n, _ in xs)
    return '<ul class="ba">' + "".join(f'<li><span>{f"<a href={chr(34)}{e(u)}{chr(34)}>{e(t)}</a>" if u else e(t)}</span><b>{mil(n)}</b>'
                                       f'<i style="--w:{n / tope * 100:.1f}%;--c:{c}"></i></li>' for t, u, n, c in xs) + "</ul>"


def oficial(titulo, b, n):
    """El título oficial debajo del corto, salvo que ya sean el mismo."""
    return "" if b == corta(titulo, 170) else f'<p class="of">{e(corta(titulo, n))}</p>'


def via(s):
    """Una estación por día: el tamaño dice cuántas iniciativas y abajo van los asuntos votados."""
    ini, asuntos = date.fromisoformat(s.ini), s.asuntos + s.solemnes
    por = [[sum(f["f"] == str(ini + timedelta(i)) for f in s.nuevas), sum(a["v"][0]["f"] == str(ini + timedelta(i)) for a in asuntos)] for i in range(7)]
    tope, r = max(n for n, _ in por) or 1, ""
    for i, (n, k) in enumerate(por):
        ancho = lambda a, b: round(a + (b - a) * (n / tope) ** .5)
        r += (f'<li class="{"si" if n or k else "no"}"><div class="ci"><i style="--r:{ancho(26, 92)}px;--rm:{ancho(20, 60)}px"></i></div><h2>{DIAS[i]} {(ini + timedelta(i)).day}</h2>'
              + (f"<p><b>{mil(n)}</b> iniciativa{'s' * (n != 1)}</p>" if n else "") + (f"<p><b>{k}</b> asunto{'s' * (k != 1)} votado{'s' * (k != 1)}</p>" if k else "")
              + ("" if n or k else "<p>Sin registros</p>") + "</li>")
    return f'<ol class="di">{r}</ol>'


def resumen(s):
    return f"{plural(len(s.asuntos) + len(s.solemnes), 'asunto votado')} y {plural(len(s.nuevas), 'iniciativa')}"


def pagina(s, otras, leyes):
    corto = lambda a: breve(a["t"], leyes)
    liga_voto = lambda a: e(liga(voto=a["v"][0]["id"]))
    n, semana = len(s.asuntos) + len(s.solemnes), {"desde": s.ini, "hasta": s.fin}
    c = (f'<section class="an ini"><h1>La semana en la Cámara</h1><p class="ra">Diputados, {rango(s.ini, s.fin)}</p>'
         f'<p class="re">Se {"votó" if n == 1 else "votaron"} <b>{plural(n, "asunto")}</b> y se {"registró" if len(s.nuevas) == 1 else "registraron"} <b>{plural(len(s.nuevas), "iniciativa")}</b>.'
         + (f" La ley que más se propuso cambiar fue <b>{e(con_articulo(s.leyes[0][1]))}</b>." if s.leyes[0][0] > s.leyes[1][0] else "")
         + f'</p>{via(s)}{firma()}<div class="bo"><button type="button" class="b" id="comparte">Compartir</button>'
         f'<a class="b c" href="{s.ini}.png" download="rastromx_semana_{s.ini}.png">Descargar imagen</a></div><p class="vh" role="status" id="dice"></p></section>')
    if s.asuntos:
        a = s.asuntos[0]
        v = a["v"][0]
        dibujo = re.search(r"<svg.*?</svg>", hemiciclo(v), re.S)[0]
        quienes = "".join(f'<li><i style="background:{linea(g)[2]}"></i><b>{linea(g)[4]}</b><span>{v["g"][g][0]} a favor, {v["g"][g][1]} en contra</span></li>' for g in grupos(v) if v["g"][g][5] > 1)
        c += (f'<section class="ne"><div class="an"><h2>La votación {"más dividida" if v["t"][1] and len(s.asuntos) > 1 else "de la semana"}</h2><div class="dos"><div><small>{dia(v["f"])}</small>'
              f'<h3>{e(corto(a))}</h3>{oficial(a["t"], corto(a), 330)}{cuenta(v)}<div class="ex">{detalles(a)}</div><a class="b" href="{liga_voto(a)}">Ver cómo votó cada persona</a></div>'
              f'<div>{dibujo}<ul class="gr">{quienes}</ul><p class="ay">Punto lleno, a favor. Aro, en contra. Punto chico, sin votar o en abstención.</p></div></div>{firma(True)}</div></section>')
    if s.asuntos[1:] or s.solemnes:
        filas = "".join(f'<li><div><small>{dia(a["v"][0]["f"])}</small><h3><a href="{liga_voto(a)}">{e(corto(a))}</a></h3>{oficial(a["t"], corto(a), 210)}</div>'
                        f'<div>{tira(a["v"][0])}{cuenta(a["v"][0])}{detalles(a)}</div></li>' for a in s.asuntos[1:])
        solemnes = "".join(f'<li><a href="{liga_voto(a)}">{e(corto(a))}</a>: <b>{a["v"][0]["t"][0]}</b> a favor, <b>{a["v"][0]["t"][1]}</b> en contra</li>' for a in s.solemnes)
        c += (f'<section class="an"><h2>{"También se votó" if s.asuntos else "Qué se votó"}</h2>' + ('<p class="nt">Color, a favor por partido. Negro, en contra. Gris, sin votar o en abstención.</p>'
              f'<ul class="vo">{filas}</ul>' if filas else "") + (f'<ul class="so">{solemnes}</ul>' if solemnes else "") + firma() + "</section>")
    if s.nuevas:
        tope = max(n for _, n in s.ritmo)
        ritmo = "".join(f'<li{" class=hoy" if i == 11 else ""}><b>{n}</b><i style="height:{max(2, round(150 * n / tope))}px"></i><span>{d.day} {MES[d.month - 1]}</span></li>' for i, (d, n) in enumerate(s.ritmo))
        antes = f" {mil(s.antes)} ya {'había' if s.antes == 1 else 'habían'} salido en la Gaceta antes de esta semana." if s.antes else ""
        quien = [(linea(g)[4], liga(partido=g, **semana) if g in ARCO and g != "IND" else "", n, linea(g)[0]) for g, n in s.partidos]
        quien += [("Ejecutivo, Senado, congresos y otros", "", s.fuera, "#6f6f6a")] * bool(s.fuera)
        leyes_ = [(t, liga(ley=k, **semana), n, "#111") for n, t, k in s.leyes if n]
        c += (f'<section class="gris"><div class="an"><h2>{plural(len(s.nuevas), "iniciativa registrada")}</h2><p class="nt">Por semana, según la fecha que les da la Cámara.{antes}</p><ol class="ri">{ritmo}</ol>{firma()}</div></section>'
              f'<section class="an tres"><div><h2>Quién las presentó</h2>{barras(quien)}</div>'
              + (f'<div><h2>De qué tratan</h2>{barras([(t, liga(tema=k, **semana), n, "#111") for k, t, n in s.temas])}<p class="ay">Una puede contar en varios temas.</p></div>' if s.temas else "")
              + (f"<div><h2>Qué leyes tocan</h2>{barras(leyes_)}</div>" if leyes_ else "")
              + f'</section><div class="an"><a class="b" href="{e(liga(**semana))}">Ver {"la iniciativa" if len(s.nuevas) == 1 else f"las {mil(len(s.nuevas))} iniciativas"}</a>{firma()}</div>')
    if s.repetidas:
        filas = "".join(f'<li><small>{e(linea(f["p"])[4]) if f["p"] else e(f["or"] or "Sin partido")}, {dia(f["f"], True)}</small><h3><a href="{e(liga(ficha=clave(f)))}">{e(corta(f["td"]))}</a></h3>'
                        f'<p>Casi igual a una del {dia(x["f"], True)}{f" ({linea(x['p'])[4]})" if x["p"] else ""}, {e(x["s"].lower())}.</p></li>' for f, x in s.repetidas[:3])
        falta = f'<p class="ay">Aquí van 3 de {len(s.repetidas)}.</p>' if len(s.repetidas) > 3 else ""
        c += (f'<section class="an"><h2>Ya se había propuesto</h2><p class="nt">Se parecen a iniciativas de la legislatura anterior. Eso no significa que se hayan copiado.</p>'
              f'<ul class="vo un">{filas}</ul>{falta}</section>')
    if otras:
        c += ('<section class="gris"><div class="an"><h2>Otras semanas</h2><ul class="ot">'
              + "".join(f'<li><a href="{o.ini}.html"><b>{rango(o.ini, o.fin)}</b><span>{resumen(o)}</span></a></li>' for o in otras) + "</ul></div></section>")
    return cascaron(f"La semana en la Cámara: {rango(s.ini, s.fin)}", f"Qué se votó y qué se propuso en la Cámara de Diputados del {rango(s.ini, s.fin)}. Datos oficiales.",
                    f"semana/{s.ini}.html", c, f"semana/{s.ini}.png")


def cascaron(titulo, detalle, ruta, cuerpo, imagen="vista-previa.png", raiz="../"):
    return (encabezado(titulo, detalle, ruta, raiz=raiz, imagen=imagen, estilo="semana.css")
            + f'<body><header class="an"><a class="lo" href="{raiz}">{marca()}RastroMX</a>' + (f'<a class="to" href="{raiz}semanas.html">Todas las semanas</a>' if raiz else '<a class="to" href="./">Buscar en RastroMX</a>')
            + f'</header><main>{cuerpo}</main><footer class="an"><p>Datos de la Cámara de Diputados (SITL). Esta página se arma sola con datos oficiales; nadie la redacta. En qué va hoy cada asunto está en su ficha.</p>'
            f'<nav aria-label="Más"><a href="{raiz}">Buscar en RastroMX</a><a href="{raiz}metodologia.html#semanas">Cómo se hace</a><a href="{raiz}indice.html">Índice</a></nav></footer>'
            f'<script src="{raiz}medir.js" data-pagina></script>' + (f'<script src="{raiz}semana.js"></script>' if imagen.startswith("semana/") else "") + "</body></html>\n")


def lista(ss, leyes):
    filas = "".join(f'<li><a href="semana/{s.ini}.html"><b>{rango(s.ini, s.fin)}</b><span>{resumen(s)}</span>'
                    f'<em>{e(breve((s.asuntos or s.solemnes)[0]["t"], leyes))}</em></a></li>' for s in ss)
    return cascaron("La semana en la Cámara, semana por semana", "Qué se votó y qué se propuso cada semana en la Cámara de Diputados. Datos oficiales.", "semanas.html",
                    '<section class="an ini"><h1>La semana en la Cámara</h1><p class="re">Qué se votó y qué se propuso, semana por semana. Cada lunes sale la anterior, si hubo votaciones.</p>'
                    f'<ul class="ot to-l">{filas}</ul></section>', raiz="")


# ---------------------------------------------------------------- lo que usa publicar.py
def ediciones(d):
    """Las semanas completas con votaciones, de la más reciente a la más antigua."""
    lunes = {str((f := date.fromisoformat(v["f"])) - timedelta(f.weekday())) for v in d["votaciones"]["v"] if v["f"] >= DESDE}
    return [Semana(d, l) for l in sorted(lunes, reverse=True) if str(date.fromisoformat(l) + timedelta(6)) < d["corte"]]


def nombres(d):
    return sorted((l["n"] for l in d["leyes"]), key=len, reverse=True)


def armar(salida, resueltas=None):
    """({ruta: página}, [(ruta, fecha)] para el mapa). salida: los archivos del sitio que arma publicar.py.
    resueltas: {iniciativa: día en que supimos que se resolvió}, para el resumen por correo."""
    from . import correo_semana      # aquí y no arriba: usa este archivo
    d = carga(salida.__getitem__)
    d["gente"] = json.loads(salida["diputados.json"])["p"]
    ss, leyes = ediciones(d), nombres(d)
    r = {f"semana/{s.ini}.html": pagina(s, [o for o in ss if o is not s][max(0, min(i - 1, len(ss) - 4)):][:3], leyes) for i, s in enumerate(ss)}
    r["semanas.html"] = lista(ss, leyes)
    if ss:                                    # los cambios de semanas sin edición, como las de receso, van en la siguiente
        desde = ss[1].fin if ss[1:] else ""
        r["semana/correo.json"] = json.dumps(correo_semana.archivo(ss[0], d, {k: f for k, f in (resueltas or {}).items() if desde < f <= ss[0].fin}), ensure_ascii=False, separators=(",", ":")) + "\n"
    return r, [(f"semana/{s.ini}.html", s.fin) for s in ss]


CSS = """*{box-sizing:border-box}body{background:#111;color:#fff;font:500 25px/1.35 'Hanken Grotesk'}.k{position:relative;width:1200px;height:630px;padding:52px 56px}
.l{display:flex;align-items:center;gap:13px;font:700 30px 'Montserrat Alternates'}h1{font:700 27px/1.2 'Montserrat Alternates';margin:44px 0 4px}.f{color:#c9c9c3;font-size:23px}
.t{font:700 38px/1.18 'Montserrat Alternates';margin-top:26px;width:520px;text-wrap:balance}.t.m{font-size:32px}.t.g{font-size:26px}.x{position:absolute;left:56px;bottom:48px;color:#c9c9c3;font-size:23px}
svg.hemi{position:absolute;right:44px;top:150px;width:580px}.hemi text{text-anchor:middle;fill:#fff}.r{font-family:'Montserrat Alternates';font-weight:700}.g{font-size:74px}.m{font-size:27px}.n{font:600 17px 'Hanken Grotesk'}.p{font-size:14px}
.q{position:absolute;right:44px;bottom:48px;width:580px;display:flex;justify-content:center;gap:20px;font-size:21px}.q i{display:inline-block;width:15px;height:15px;border-radius:50%;margin-right:7px}"""


def tarjeta(s, leyes):
    """La imagen de la semana. Solo votaciones: el número de iniciativas de una semana sigue creciendo cuando el SITL registra tarde."""
    n = len(s.asuntos) + len(s.solemnes)
    a = (s.asuntos or s.solemnes)[0]
    v, t = a["v"][0], breve(a["t"], leyes)
    t = corta(t, 130)
    return (f'<div class="k"><div class="l">{marca("#fff", "#111", 58)}RastroMX</div><h1>La semana en la Cámara</h1><div class="f">{rango(s.ini, s.fin)}</div>'
            f'<div class="t{" g" if len(t) > 95 else " m" if len(t) > 55 else ""}">{e(t)}</div>{re.search(r"<svg.*?</svg>", hemiciclo(v), re.S)[0]}'
            f'<div class="q">{"".join(f"<span><i style=background:{linea(g)[2]}></i>{linea(g)[4]}</span>" for g in grupos(v) if v["g"][g][5] > 1)}</div>'
            f'<div class="x">{f"{plural(n, "asunto votado")} esa semana. " if n > 1 else ""}rastromx.com</div></div>')


def dibujar(sitio):
    """semana/AAAA-MM-DD.png: dibuja solo las que faltan o cambiaron. Si Chrome falla, queda la imagen general y mañana se intenta otra vez."""
    d = carga(lambda n: (sitio / n).read_text(encoding="utf-8"))
    leyes, ruta = nombres(d), sitio / "semana" / "imagenes.json"
    hechas = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
    ahora = {}
    for s in ediciones(d):
        cuerpo, sale = tarjeta(s, leyes), sitio / "semana" / f"{s.ini}.png"
        huella = hashlib.sha256((CSS + cuerpo).encode()).hexdigest()[:16]
        if hechas.get(s.ini) != huella or not sale.exists():
            try:
                sale.write_bytes(png(cuerpo, 1200, 630, CSS, 1))
            except (SystemExit, OSError, subprocess.SubprocessError) as x:
                print(f"::warning::sin imagen de la semana {s.ini}: {type(x).__name__}", file=sys.stderr)
                if not sale.exists() and (sitio / "vista-previa.png").exists():
                    shutil.copy(sitio / "vista-previa.png", sale)
                continue
        ahora[s.ini] = huella
    from . import correo_semana
    for s in ediciones(d)[:1]:                # la de arriba del correo; las anteriores se quedan, porque hay correos que las muestran
        cuerpo, ancho, alto, css = correo_semana.cabeza(s)
        k, huella = f"{s.ini}-correo", hashlib.sha256((css + cuerpo).encode()).hexdigest()[:16]
        sale = sitio / "semana" / f"{k}.png"
        if hechas.get(k) != huella or not sale.exists():
            try:
                sale.write_bytes(png(cuerpo, ancho, alto, css))
            except (SystemExit, OSError, subprocess.SubprocessError) as x:      # sin imagen, el servicio espera
                print(f"::warning::sin imagen del correo {s.ini}: {type(x).__name__}", file=sys.stderr)
                continue
        ahora[k] = huella
    if ahora or hechas:
        almacen._escribir(ruta, json.dumps(ahora, indent=0) + "\n")
