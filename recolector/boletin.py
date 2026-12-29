"""Boletín semanal general, en formato de correo. Se arma solo: nadie redacta nada, todo sale de los datos publicados.

  python -m recolector.boletin --semana 2026-12-07

Escribe `reportes/boletin_AAAA-MM-DD.html` (muestra con las imágenes adentro) y el asunto. No envía nada: para mandarlo
hay que publicar las imágenes, porque Gmail no muestra las que van dentro del correo, y poner el enlace real de baja.
Todo son tablas y estilos en línea: es lo que entienden los programas de correo. Las barras son celdas de color, para
que se vean aunque el lector no cargue imágenes.
"""
import argparse
import base64
import json
import re
import shutil
import subprocess
import tempfile
from collections import Counter
from datetime import date, timedelta
from html import escape
from pathlib import Path
from urllib.parse import urlencode

from . import temas
from .prueba_sitio import NAVEGADORES
from .publicar import nombre_natural
from .reporte import ARCO, RASTRO, clave, dia, hemiciclo, linea, marca, origen, rango

SOLEMNE = re.compile(r"muro de honor|letras de oro|moneda|declara (?:al|el) a[nñ]o|declara .{0,40}d[ií]a nacional", re.I)   # de RE_INTERNO, en index.html
DESTINO = {"senado": "Pasó al Senado", "ejecutivo": "Pasó al Ejecutivo para publicarse", "dof": "Ya se publicó en el Diario Oficial",
           "vuelve": "El Senado la devolvió", "estados": "Pasó a los congresos locales"}
LETRA = "font-family:'Hanken Grotesk',Helvetica,Arial,sans-serif;"
TITULAR = "font-family:'Montserrat Alternates','Trebuchet MS',Helvetica,Arial,sans-serif;font-weight:700;"
NEGRO, GRIS, TENUE = "#111111", "#efefec", "#5f5f5b"


def mil(n):
    return f"{n:,}"


def corta(t, n=260):
    t = t.strip().rstrip(".")
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def liga(**q):
    return RASTRO + "?" + urlencode(q)


def carga(lee):
    """Lo que usa Semana. lee(archivo) devuelve el texto de un archivo del sitio."""
    var = lambda n, v: json.loads(re.search(rf"^window\.{v}=(.*?);?$", lee(n), re.M)[1])
    return {"corte": var("datos.js", "DATOS_INFO")["corte"], "propios": var("datos.js", "NOMBRES"), "filas": var("datos.js", "DATOS"),
            "votaciones": var("votaciones.js", "VOTACIONES"), **{n: json.loads(lee(f"{n}.json")) for n in ("leyes", "exhortos", "antecedentes")}}


class Semana:
    def __init__(self, sitio, lunes):
        """sitio: la carpeta del sitio, o lo que devuelve carga()."""
        d = date.fromisoformat(lunes)
        if d.weekday():
            raise SystemExit(f"{lunes} no es lunes; el lunes de esa semana es {d - timedelta(d.weekday())}")
        s = sitio if isinstance(sitio, dict) else carga(lambda n: (Path(sitio) / n).read_text(encoding="utf-8"))
        self.ini, self.fin = lunes, str(d + timedelta(6))
        dentro = lambda f: self.ini <= (f or "") <= self.fin
        self.corte, propios, filas = s["corte"], s["propios"], s["filas"]
        if self.corte < self.fin:
            raise SystemExit(f"los datos llegan al {self.corte}: esa semana todavía no está completa")
        self.nuevas = [f for f in filas if dentro(f["f"])]
        c = Counter(origen(f) if f["p"] else "" for f in self.nuevas)
        self.fuera = c.pop("", 0)                                     # las que no vienen de un grupo de la Cámara
        self.partidos = c.most_common()
        # muchas llegan al SITL semanas después de publicarse en la Gaceta: decirlo evita contarlas como de esta semana
        gaceta = [re.search(r"/(\d{8})", f.get("ga") or "") for f in self.nuevas]
        self.antes = sum(bool(g) and g[1] < lunes.replace("-", "") for g in gaceta)
        nombres = {t["clave"]: t["nombre"] for t in temas.reglas()}
        self.todos_temas = [(m, nombres[m], n) for m, n in Counter(m for f in self.nuevas for m in f["m"]).most_common()]
        self.temas = self.todos_temas[:6]
        self.personas = [(nombre_natural(a, propios), p, n) for (a, p), n in Counter((f["a"], f["p"]) for f in self.nuevas if f["p"]).most_common(3)]
        fecha = {clave(f): f["f"] for f in filas}
        self.todas_leyes = sorted(((sum(dentro(fecha.get(i)) for i in x["i"]), x["n"], x["k"]) for x in s["leyes"]), key=lambda x: (-x[0], x[1]))
        self.leyes = self.todas_leyes[:5]
        self.exhortos = sum(dentro(x["f"]) for x in s["exhortos"])
        antes = s["antecedentes"]
        self.repetidas = [(f, antes[clave(f)]) for f in self.nuevas if clave(f) in antes]
        self.ritmo = []
        for i in range(11, -1, -1):
            a = d - timedelta(7 * i)
            self.ritmo.append((a, sum(str(a) <= f["f"] <= str(a + timedelta(6)) for f in filas)))
        v = s["votaciones"]
        asuntos = {}
        for x in sorted((x for x in v["v"] if dentro(x["f"])), key=lambda x: int(x["id"])):
            asuntos.setdefault(x["a"], []).append(x)
        self.votaciones = sum(map(len, asuntos.values()))
        self.asuntos = [{"t": t, "v": vs, "d": v["d"][vs[0]["d"]] if vs[0]["d"] >= 0 else {}} for t, vs in asuntos.items()]
        # primero lo más dividido: más votos en contra en su primera votación (la general)
        self.asuntos.sort(key=lambda a: (-a["v"][0]["t"][1], a["v"][0]["f"], int(a["v"][0]["id"])))
        self.solemnes = [a for a in self.asuntos if SOLEMNE.search(a["t"])]
        self.asuntos = [a for a in self.asuntos if a not in self.solemnes]

    def asunto(self):
        """El asunto del correo."""
        n = len(self.asuntos) + len(self.solemnes)
        votos = f"{n} asunto{'s' * (n != 1)} votado{'s' * (n != 1)} y " if n else ""
        return f"{votos}{mil(len(self.nuevas))} iniciativas registradas en la Cámara".replace(" 1 iniciativas registradas", " 1 iniciativa registrada")


def imagen(cuerpo, ancho, alto, css=""):
    """El dibujo en data:, para el correo. Los programas de correo no muestran SVG."""
    return "data:image/png;base64," + base64.b64encode(png(cuerpo, ancho, alto, css)).decode()


def png(cuerpo, ancho, alto, css="", escala=2):
    navegador = next((n for n in map(shutil.which, NAVEGADORES) if n), None)
    if not navegador:
        raise SystemExit("no encontré Chrome, que es quien dibuja las imágenes")
    with tempfile.TemporaryDirectory() as t:
        h, sale = Path(t) / "i.html", Path(t) / "i.png"
        h.write_text(f"<!doctype html><meta charset=utf-8><style>{fuentes()}*{{margin:0}}body{{width:{ancho}px;height:{alto}px;overflow:hidden}}{css}</style>{cuerpo}", encoding="utf-8")
        subprocess.run([navegador, "--headless", "--no-sandbox", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={t}/p", f"--force-device-scale-factor={escala}",
                        "--default-background-color=00000000", "--virtual-time-budget=2000", f"--window-size={ancho},{alto}", f"--screenshot={sale}", h.as_uri()],
                       check=True, capture_output=True, timeout=60)
        return sale.read_bytes()


def fuentes():
    d = Path(__file__).resolve().parent.parent / "fuentes"
    return "".join(f"@font-face{{font-family:'{n}';font-weight:{w};src:url(data:font/woff2;base64,{base64.b64encode((d / a).read_bytes()).decode()})}}"
                   for n, w, a in (("Hanken Grotesk", "400 800", "hanken-grotesk.woff2"), ("Montserrat Alternates", "700", "montserrat-alternates-700.woff2")))


def tabla(filas, extra=""):
    return f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" {extra}>{filas}</table>'


def tira(partes, alto=14):
    """Barra de celdas de color: [(cuánto, color)]."""
    total, partes = sum(n for n, _ in partes), [(n, c) for n, c in partes if n]
    return tabla("<tr>" + "".join(f'<td width="{n / total * 100:.2f}%" bgcolor="{c}" style="height:{alto}px;line-height:{alto}px;font-size:1px">&nbsp;</td>' for n, c in partes) + "</tr>",
                 'style="table-layout:fixed"')


def seccion(titulo, cuerpo, bajo="", fondo="#ffffff", tinta=NEGRO):
    b = f'<div style="{LETRA}font-size:15px;line-height:22px;color:{"#c9c9c3" if fondo == NEGRO else TENUE};padding-top:4px">{bajo}</div>' if bajo else ""
    return (f'<tr><td class="m" bgcolor="{fondo}" style="padding:36px 32px 32px;color:{tinta}"><h2 style="{TITULAR}margin:0;font-size:24px;line-height:30px;color:{tinta}">{titulo}</h2>{b}'
            f'<div style="height:18px;line-height:18px;font-size:1px">&nbsp;</div>{cuerpo}</td></tr>')


def boton(texto, url, oscuro=False):
    f, t = ("#ffffff", NEGRO) if oscuro else (NEGRO, "#ffffff")
    return (f'<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin-top:22px"><tr><td bgcolor="{f}" style="border-radius:24px">'
            f'<a href="{escape(url)}" style="{LETRA}display:inline-block;padding:13px 22px;font-size:16px;line-height:20px;font-weight:700;color:{t};text-decoration:none">{texto}</a></td></tr></table>')


def filas_barra(xs):
    """[(texto, liga, n, color)]: nombre y cifra arriba, barra abajo."""
    tope = max(n for *_, n, _ in xs)
    s = ""
    for t, u, n, c in xs:
        nombre = f'<a href="{escape(u)}" style="color:{NEGRO};text-decoration:underline">{escape(t)}</a>' if u else escape(t)
        s += (f'<tr><td style="{LETRA}font-size:16px;line-height:22px;padding:7px 12px 4px 0;font-weight:600;color:{NEGRO}">{nombre}</td>'
              f'<td align="right" valign="bottom" style="{TITULAR}font-size:17px;line-height:22px;padding:7px 0 4px;color:{NEGRO}">{mil(n)}</td></tr>'
              f'<tr><td colspan="2" style="padding-bottom:5px">{tira([(n, c), (tope - n, GRIS)], 8)}</td></tr>')
    return tabla(s)


def tarjeta_voto(a, corte, oscuro=False):
    v, tinta = a["v"][0], "#ffffff" if oscuro else NEGRO
    t, g = v["t"], sorted(v["g"], key=lambda x: ARCO.index(x) if x in ARCO else 99)
    resto = t[2] + t[3] + t[4]
    s = (f'<div style="{LETRA}font-size:14px;line-height:20px;color:{"#c9c9c3" if oscuro else TENUE}">{dia(v["f"])}</div>'
         f'<a href="{escape(liga(voto=v["id"]))}" style="{LETRA}font-size:18px;line-height:25px;font-weight:700;color:{tinta};text-decoration:none">{escape(corta(a["t"]))}</a>')
    if not oscuro:
        s += '<div style="height:12px;line-height:12px;font-size:1px">&nbsp;</div>' + tira([(v["g"][x][0], linea(x)[0]) for x in g] + [(t[1], NEGRO), (resto, "#d9d9d4")])
    s += f'<div style="{LETRA}font-size:15px;line-height:22px;padding-top:7px;color:{tinta}"><b>{t[0]}</b> a favor, <b>{t[1]}</b> en contra, <b>{resto}</b> sin votar o en abstención</div>'
    for o in a["v"][1:]:
        s += f'<div style="{LETRA}font-size:15px;line-height:22px;color:{tinta}">Artículos reservados: <b>{o["t"][0]}</b> a favor, <b>{o["t"][1]}</b> en contra</div>' if "reservados en" in o["e"] else ""
    n, d = len(a["d"].get("i", [])), DESTINO.get(a["d"].get("x"))
    pie = [f"Reúne {n} iniciativas"] * (n > 1) + [f"{d} (al {dia(corte)})"] * bool(d)
    return s + (f'<div style="{LETRA}font-size:15px;line-height:22px;color:{"#c9c9c3" if oscuro else TENUE}">{". ".join(pie)}.</div>' if pie else "")


def html(e):
    logo = lambda osc: imagen(f'<div style="display:flex;align-items:center;gap:9px;font:700 21px Montserrat Alternates;color:{"#fff" if osc else "#111"};height:30px">'
                              f'{marca("#fff" if osc else "#111", "#111" if osc else "#fff", 44)}RastroMX</div>', 170, 30)
    blanco, negro = logo(True), logo(False)
    img = lambda src, w, alt: f'<img src="{src}" width="{w}" alt="{alt}" style="display:block;border:0;max-width:100%;height:auto">'
    firma = lambda src: f'<div align="right" style="padding-top:18px">{img(src, 113, "RastroMX")}</div>'.replace("display:block", "display:inline-block")
    n = len(e.asuntos) + len(e.solemnes)
    cifra = lambda x, t: (f'<td width="33%" valign="top" style="border-top:3px solid #ffffff;padding:10px 8px 0 0"><div class="c" style="{TITULAR}font-size:40px;line-height:46px;color:#ffffff">{mil(x)}</div>'
                          f'<div style="{LETRA}font-size:15px;line-height:20px;color:#c9c9c3">{t}</div></td>')
    s = (f'<tr><td class="m" bgcolor="{NEGRO}" style="padding:28px 32px 34px"><a href="{RASTRO}">{img(blanco, 170, "RastroMX")}</a>'
         f'<h1 class="h" style="{TITULAR}margin:26px 0 0;font-size:42px;line-height:48px;color:#ffffff">La semana en la Cámara</h1>'
         f'<div style="{LETRA}font-size:17px;line-height:24px;color:#c9c9c3;padding:6px 0 26px">Diputados, {rango(e.ini, e.fin)}</div>'
         + tabla("<tr>" + cifra(len(e.nuevas), "iniciativas registradas") + cifra(n, f"asunto{'s' * (n != 1)} votado{'s' * (n != 1)}") + cifra(e.exhortos, "exhortos presentados") + "</tr>") + "</td></tr>")
    if e.asuntos:
        a, resto = e.asuntos[0], e.asuntos[1:]
        v = a["v"][0]
        dividida = v["t"][1] > 0
        dibujo = re.search(r"<svg.*?</svg>", hemiciclo(v), re.S)[0]
        hemi = imagen(dibujo, 536, 276, "body{background:#111}svg{display:block;width:536px}text{text-anchor:middle;fill:#fff}.r{font-family:'Montserrat Alternates';font-weight:700}.g{font-size:74px}.m{font-size:27px}.n{font:600 17px 'Hanken Grotesk'}.p{font-size:14px}")
        s += seccion("La votación más dividida" if dividida else "La votación de la semana", tarjeta_voto(a, e.corte, True) + '<div style="height:18px;line-height:18px">&nbsp;</div>'
                     + img(hemi, 536, f"{v['t'][0]} votos a favor y {v['t'][1]} en contra") + f'<div style="{LETRA}font-size:14px;line-height:20px;color:#c9c9c3;padding-top:12px">'
                     + " &nbsp; ".join(f'<span style="color:{linea(g)[2]}">&#9679;</span>&nbsp;{linea(g)[4]}' for g in sorted(v["g"], key=lambda x: ARCO.index(x) if x in ARCO else 99) if v["g"][g][5] > 1)
                     + "<br>Punto lleno, a favor. Aro, en contra. Punto chico, sin votar o en abstención.</div>" + firma(blanco), fondo=NEGRO, tinta="#ffffff")
        if resto or e.solemnes:
            c = "".join(f'<tr><td style="border-top:1px solid #c9c9c3;padding:16px 0 18px">{tarjeta_voto(x, e.corte)}</td></tr>' for x in resto)
            for x in e.solemnes:
                c += (f'<tr><td style="{LETRA}border-top:1px solid #c9c9c3;padding:12px 0;font-size:15px;line-height:22px;color:{NEGRO}"><a href="{escape(liga(voto=x["v"][0]["id"]))}" style="color:{NEGRO}">'
                      f'{escape(corta(x["t"]))}</a>. <b>{x["v"][0]["t"][0]}</b> a favor, <b>{x["v"][0]["t"][1]}</b> en contra.</td></tr>')
            s += seccion("También se votó", tabla(c) + firma(negro) + boton("Ver cómo votó cada diputación", liga(vista="votaciones")), "Color, a favor por partido. Negro, en contra. Gris, sin votar o en abstención.")
    tope = max(x for _, x in e.ritmo) or 1
    barras = "".join(f'<td valign="bottom" align="center" style="padding:0 2px"><div style="{LETRA}font-size:13px;line-height:18px;font-weight:700;color:{NEGRO}">{x or ""}</div>'
                     f'<div style="height:{max(2, round(110 * x / tope))}px;line-height:1px;font-size:1px;background:{NEGRO if i == 11 else "#b0b0aa"}">&nbsp;</div></td>' for i, (_, x) in enumerate(e.ritmo))
    pies = "".join(f'<td align="center" style="{LETRA}font-size:12px;line-height:15px;padding-top:5px;color:{TENUE}">{a.day}<br>{"ene feb mar abr may jun jul ago sep oct nov dic".split()[a.month - 1] if i == 0 or a.month != e.ritmo[i - 1][0].month else "&nbsp;"}</td>' for i, (a, _) in enumerate(e.ritmo))
    if e.nuevas:
        c = tabla(f"<tr>{barras}</tr><tr>{pies}</tr>", 'style="table-layout:fixed"') + firma(negro)
        sub = lambda t: f'<h3 style="{TITULAR}margin:26px 0 6px;font-size:18px;line-height:24px;color:{NEGRO}">{t}</h3>'
        c += sub("Quién las presentó") + filas_barra([(linea(g)[4], "", x, linea(g)[0]) for g, x in e.partidos] + [("Ejecutivo, Senado, congresos locales y otros", "", e.fuera, TENUE)] * bool(e.fuera))
        c += sub("De qué tratan") + filas_barra([(t, liga(tema=k, desde=e.ini, hasta=e.fin), x, NEGRO) for k, t, x in e.temas])
        c += f'<div style="{LETRA}font-size:14px;line-height:20px;color:{TENUE};padding-top:6px">Los {len(e.temas)} temas con más iniciativas. Una puede contar en varios.</div>'
        c += sub("Las leyes que más se propuso cambiar") + filas_barra([(t, liga(ley=k, desde=e.ini, hasta=e.fin), x, NEGRO) for x, t, k in e.leyes if x])
        c += sub("Quién presentó más a su nombre") + filas_barra([(f"{a} ({linea(p)[4]})", "", x, linea(p)[0]) for a, p, x in e.personas])
        s += seccion(f"{mil(len(e.nuevas))} iniciativas registradas", c + boton("Ver todas las de la semana", liga(desde=e.ini, hasta=e.fin)), f"Por semana, según la fecha que les da el SITL. Cada barra empieza en lunes." + (f" De las {mil(len(e.nuevas))}, {mil(e.antes)} ya habían salido en la Gaceta antes de esa semana." if e.antes else ""))
    if e.repetidas:
        c = ""
        for f, x in e.repetidas[:3]:
            c += (f'<tr><td style="{LETRA}border-top:1px solid #111111;padding:14px 0;font-size:16px;line-height:23px;color:{NEGRO}"><a href="{escape(liga(ficha=clave(f)))}" style="color:{NEGRO};font-weight:700">{escape(corta(f["td"]))}</a>'
                  f'<br>{linea(f["p"])[4]}, {dia(f["f"], True)}. Casi igual a una del {dia(x["f"], True)} ({linea(x["p"])[4]}), {escape(x["s"].lower())}.</td></tr>')
        s += seccion("Ya se había propuesto", tabla(c), "Se parecen a iniciativas de la legislatura anterior. Que se parezcan no significa que se hayan copiado.", GRIS)
    s += (f'<tr><td class="m" bgcolor="{NEGRO}" style="{LETRA}padding:30px 32px 34px;font-size:14px;line-height:21px;color:#c9c9c3">{img(blanco, 136, "RastroMX")}'
          f'<p style="margin:16px 0 0">Datos de la Cámara de Diputados (SITL) al {dia(e.corte, True)}. Este boletín se arma solo con datos oficiales. '
          f'<a href="{RASTRO}metodologia.html" style="color:#ffffff">Cómo se hace</a></p>'
          f'<p style="margin:12px 0 0">Muestra: no se ha enviado a nadie. Aquí irá el enlace para darse de baja.</p></td></tr>')
    aviso = (f"{e.votaciones} votaci{'ones' if e.votaciones != 1 else 'ón'}, q" if e.votaciones else "Q") + "uién presentó más y las leyes que más se propuso cambiar."
    return (f'<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light"><title>{escape(e.asunto())}</title>'
            f'<style>{fuentes()}body{{margin:0}}@media(max-width:600px){{.m{{padding-left:20px!important;padding-right:20px!important}}.h{{font-size:34px!important;line-height:40px!important}}.c{{font-size:32px!important;line-height:38px!important}}}}</style></head>'
            f'<body style="margin:0;background:{GRIS}"><div style="display:none;max-height:0;overflow:hidden">{aviso}</div>'
            + tabla(f'<tr><td align="center" style="padding:0"><table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0" style="width:100%;max-width:600px">{s}</table></td></tr>', f'bgcolor="{GRIS}"') + "</body></html>")


def main(argv=None):
    p = argparse.ArgumentParser(prog="recolector.boletin")
    p.add_argument("--sitio", default=".", type=Path)
    p.add_argument("--semana", required=True, help="el lunes, AAAA-MM-DD")
    p.add_argument("--salida", type=Path)
    a = p.parse_args(argv)
    e = Semana(a.sitio, a.semana)
    salida = a.salida or a.sitio / "reportes" / f"boletin_{a.semana}.html"
    salida.parent.mkdir(exist_ok=True)
    t = html(e)
    salida.write_text(t, encoding="utf-8")
    pesa = len(re.sub(r"data:[^\"')]+", "", t).encode())
    print(f"{salida}\nAsunto: {e.asunto()}\nPesa {pesa // 1024} KB sin imágenes" + (": Gmail lo cortaría" if pesa > 100_000 else ""))


if __name__ == "__main__":
    main()
