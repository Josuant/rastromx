"""El resumen semanal por correo para quien lo pidió en su cuenta: corto, con el diseño del correo para entrar (cuentas/correo).

publicar.py deja semana/correo.json con el de la última semana con votaciones, y el servicio de cuentas/envio lo manda los lunes.
Los datos y los títulos son los de la página de la semana (semanas.py); nadie redacta. Para ver una muestra, sin «Lo que sigues»:

  python -m recolector.correo_semana --semana 2026-12-07        # escribe reportes/correo_semana_AAAA-MM-DD.html
"""
import argparse
import re
from collections import Counter
from html import escape as e
from pathlib import Path
from urllib.parse import urlencode

from .boletin import Semana, carga, corta, imagen, mil, tira
from .publicar import nombre_natural
from .reporte import RASTRO, clave, dia, hemiciclo, linea, marca, rango
from .semanas import breve, con_articulo, despues, grupos, nombres, sin_voto

LETRA = "font-family:'Hanken Grotesk',-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;"
TITULAR = "font-family:'Montserrat Alternates','Trebuchet MS',Helvetica,Arial,sans-serif;font-weight:700;"
CSS = """body{background:#111;color:#fff;font:600 17px 'Hanken Grotesk'}.k{position:relative;width:560px;height:%dpx}.lo{position:absolute;left:40px;top:30px;display:flex;gap:10px;align-items:center;font:700 22px 'Montserrat Alternates'}
h1{position:absolute;left:40px;top:80px;font:700 40px/1.12 'Montserrat Alternates';letter-spacing:-.5px}.f{position:absolute;left:40px;top:180px;color:#c9c9c3}.v{position:absolute;inset:0}
.hemi{position:absolute;left:40px;top:226px;width:480px}.hemi text{text-anchor:middle;fill:#fff}.r{font-family:'Montserrat Alternates';font-weight:700}.g{font-size:74px}.m{font-size:27px}.n{font:600 17px 'Hanken Grotesk'}.p{font-size:14px}"""


def cabeza(s):
    """El encabezado, con el salón y sus votos cuando los hubo."""
    alto = 496 if s.asuntos else 230
    vias = '<svg class="v" viewBox="0 0 560 230" fill="none" stroke="#2e2e2c" stroke-width="7" stroke-linejoin="round"><path d="M600 60H510l-60-60M600 82H501L419 0M600 104H492L388 0"/></svg>'
    sala = re.search(r"<svg.*?</svg>", hemiciclo(s.asuntos[0]["v"][0]), re.S)[0] if s.asuntos else ""
    return (f'<div class="k">{vias}<div class="lo">{marca("#fff", "#111", 44)}RastroMX</div><h1>La semana<br>en la Cámara</h1><div class="f">{rango(s.ini, s.fin)}</div>{sala}</div>', 560, alto, CSS % alto)


def fila(html, arriba=34, tam=16, color="#565652"):
    return f'<tr><td class="m" style="padding:{arriba}px 40px 0;{LETRA}font-size:{tam}px;line-height:1.45;color:{color}">{html}</td></tr>'


def titulo(t):
    return fila(f'<div style="border-top:3px solid #111111;padding-top:20px;{TITULAR}font-size:21px;line-height:1.25;color:#111111">{t}</div>')


def liga(texto, **q):
    return f'<a href="{e(RASTRO + "?" + urlencode(q))}" style="color:#111111;font-weight:700;text-decoration:underline">{texto}</a>'


def estaciones(xs):
    """Lista con el punto y la vía de la casa: [html]."""
    r = "".join(f'<tr><td width="34" valign="top" style="padding-top:1px"><table role="presentation" cellpadding="0" cellspacing="0"><tr><td width="22" height="22" style="width:22px;height:22px;box-sizing:border-box;'
                f'border:5px solid #111111;border-radius:11px;font-size:0;line-height:0">&nbsp;</td></tr></table></td><td valign="top" style="padding-bottom:{16 if i < len(xs) - 1 else 0}px;{LETRA}font-size:16px;line-height:1.45;color:#565652">{x}</td></tr>'
                for i, x in enumerate(xs))
    return fila(f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{r}</table>', 16)


def paso(a):
    """Qué pasó después, sin el año: el correo sale esa misma semana."""
    x = re.sub(r" de \d{4}$", "", despues(a["d"]))
    return f" {x}." if x else ""


def cuantos(n, uno, varios):
    return f"{mil(n)} {uno if n == 1 else varios}"


def fila_sigue(url, t, x):
    return (f'<tr><td width="34" valign="top" style="padding-top:1px"><table role="presentation" cellpadding="0" cellspacing="0"><tr><td width="22" height="22" style="width:22px;height:22px;box-sizing:border-box;'
            f'border:5px solid #111111;border-radius:11px;font-size:0;line-height:0">&nbsp;</td></tr></table></td><td valign="top" style="padding-bottom:16px;{LETRA}font-size:16px;line-height:1.45;color:#565652">'
            f'<a href="{url}" style="color:#111111;font-weight:700;text-decoration:underline">{t}</a><br>{x}</td></tr>')


def sigue(s, d, cambios):
    """Con qué llena cada quien «Lo que sigues»: lo hace el servicio (cuentas/envio), que sabe qué sigue cada persona.
    tema, ley y diputado: {clave: [nombre, iniciativas de la semana]}. guardo: {clave: [título, estatus, día en que lo vimos]}."""
    filas, temas, gente = {clave(f): f for f in d["filas"]}, {}, {}
    for k, t, n in s.todos_temas:
        temas[k] = [t, n]
    autores = Counter(f["a"] for f in s.nuevas)
    for p in d.get("gente", []):
        if autores[p["n"]]:
            gente[p["id"]] = [nombre_natural(p["n"], d["propios"]), autores[p["n"]]]
    return {"tema": temas, "ley": {k: [n, x] for x, n, k in s.todas_leyes if x}, "diputado": gente,
            "guardo": {k: [corta(filas[k]["td"], 120), filas[k]["s"], f] for k, f in cambios.items() if k in filas}}


def asunto(s):
    if s.asuntos and s.asuntos[0]["v"][0]["t"][1]:
        t = s.asuntos[0]["v"][0]["t"]
        return f"{t[0]} a favor, {t[1]} en contra: la votación más dividida de la semana"
    return f"La semana en la Cámara, {rango(s.ini, s.fin)}"


def html(s, d, foto=None):
    """foto: la dirección de la imagen de arriba; sin ella va adentro, para la muestra. [SIGUE] y [BAJA] los llena el servicio."""
    leyes = nombres(d)
    corto = lambda a: e(breve(a["t"], leyes))
    votos = lambda t: f'<b style="color:#111111">{t[0]}</b> a favor, <b style="color:#111111">{t[1]}</b> en contra'
    c = ""
    if s.asuntos:
        a = s.asuntos[0]
        v, otros = a["v"][0], s.asuntos[1:]
        puntos = " &nbsp;".join(f'<span style="color:{linea(g)[0]}">&#9679;</span>&nbsp;{linea(g)[4]}' for g in grupos(v) if v["g"][g][5] > 1)
        c += fila(f"{puntos}<br>Punto lleno, a favor. Aro, en contra. Punto chico, sin votar.", 20, 14)
        c += fila(f'La votación {"más dividida" if v["t"][1] else "de la semana"}, {dia(v["f"])}', 26, 15)
        c += fila(f'<div style="{TITULAR}font-size:25px;line-height:1.22;color:#111111">{corto(a)}</div>', 4)
        c += fila(f'{votos(v["t"])} y <b style="color:#111111">{sin_voto(v["t"])}</b> sin votar{" o en abstención" * bool(v["t"][2])}.{paso(a)}', 10, 17)
        c += (f'<tr><td class="m bt" style="padding:22px 40px 0"><a href="{e(RASTRO)}?voto={v["id"]}" style="display:inline-block;background:#111111;color:#ffffff;{LETRA}font-size:18px;font-weight:700;line-height:24px;'
              f'text-align:center;text-decoration:none;padding:15px 30px;border-radius:30px">Ver cómo votó tu diputación</a></td></tr>')
    c += "[SIGUE]"
    if s.asuntos[1:]:
        r = [f'{liga(corto(a), voto=a["v"][0]["id"])}<br>{votos(a["v"][0]["t"])}.{paso(a)}' for a in s.asuntos[1:5]]
        c += titulo("También se votó") + estaciones(r)
        if resto := len(s.asuntos[5:]) + len(s.solemnes):
            c += fila(f"Y {cuantos(resto, 'asunto más', 'asuntos más')} en la página de la semana.", 14, 15)
    if s.nuevas:
        tope = s.temas[0][2]
        barras = "".join(f'<tr><td style="padding:10px 0 4px;{LETRA}font-size:16px;line-height:1.35">{liga(e(t), tema=k, desde=s.ini, hasta=s.fin)}</td><td align="right" valign="bottom" style="padding:10px 0 4px;{TITULAR}font-size:18px;color:#111111">{mil(n)}</td></tr>'
                         f'<tr><td colspan="2">{tira([(n, "#111111"), (tope - n, "#efefec")], 8)}</td></tr>' for k, t, n in s.temas[:3])
        c += titulo(f"{cuantos(len(s.nuevas), 'iniciativa registrada', 'iniciativas registradas')}")
        ley = f' La ley que más se propuso cambiar: <b style="color:#111111">{e(con_articulo(s.leyes[0][1]))}</b>.' if s.leyes[0][0] > s.leyes[1][0] else ""
        c += fila(f"Los temas que más se repiten.{ley}", 6) + fila(f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{barras}</table>', 6)
    pagina = f"{RASTRO}semana/{s.ini}.html"
    c += fila(f'<a href="{pagina}" style="display:block;border:3px solid #111111;color:#111111;{LETRA}font-size:18px;font-weight:700;line-height:24px;text-align:center;text-decoration:none;padding:13px 24px;border-radius:30px">Ver la semana completa</a>')
    c += fila('Datos oficiales de la Cámara de Diputados. Este resumen se arma solo: nadie lo redacta ni opina.<br><br>Te llega porque lo pediste en RastroMX. '
              f'<a href="[BAJA]" style="color:#111111">Dejar de recibirlo</a> · <a href="{RASTRO}mi-rastro.html" style="color:#111111">Cambiar lo que sigo</a><br><br>'
              f'<a href="{RASTRO}" style="color:#111111;font-weight:700">RastroMX.com</a> · Sigue las decisiones que mueven a México', 34, 14)
    t = asunto(s)
    previo = f"{breve(s.asuntos[0]['t'], leyes)}. " if s.asuntos else ""
    alt = f"RastroMX. La semana en la Cámara, {rango(s.ini, s.fin)}." + (f" {s.asuntos[0]['v'][0]['t'][0]} votos a favor y {s.asuntos[0]['v'][0]['t'][1]} en contra." if s.asuntos else "")
    return (f'<!DOCTYPE html>\n<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark"><title>{e(t)}</title>'
            '<style>@media (max-width:480px){.m{padding-left:24px!important;padding-right:24px!important}.bt a{display:block!important}}</style></head><body style="margin:0;padding:0;background:#efefec">'
            f'<div style="display:none;max-height:0;overflow:hidden">{e(previo)}Y lo demás que se votó y se propuso.</div>'
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#efefec"><tr><td align="center" style="padding:24px 12px">'
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;background:#ffffff;border-radius:20px;overflow:hidden">'
            f'<tr><td style="background:#111111;border-radius:20px 20px 0 0"><img src="{foto or imagen(*cabeza(s))}" width="560" alt="{e(alt)}" style="display:block;width:100%;height:auto;border:0;border-radius:20px 20px 0 0;color:#ffffff;{LETRA}font-size:24px;font-weight:700"></td></tr>'
            f'{c}<tr><td style="height:36px;line-height:36px;font-size:1px">&nbsp;</td></tr></table></td></tr></table></body></html>\n')


def texto(s, d):
    """La versión sin diseño, para los programas que solo leen texto."""
    leyes = nombres(d)
    r = [f"La semana en la Cámara, {rango(s.ini, s.fin)}", ""]
    for a in s.asuntos[:5]:
        t = a["v"][0]["t"]
        r += [f"{breve(a['t'], leyes)}: {t[0]} a favor, {t[1]} en contra.{paso(a)}", ""]
    return "\n".join(r + ["[SIGUE]" + cuantos(len(s.nuevas), "iniciativa registrada.", "iniciativas registradas."), "", f"La semana completa: {RASTRO}semana/{s.ini}.html", "",
                          "Te llega porque lo pediste en RastroMX. Para dejar de recibirlo: [BAJA]", ""])


def archivo(s, d, cambios):
    """Lo que lee el servicio cada lunes: semana/correo.json."""
    foto = f"{RASTRO}semana/{s.ini}-correo.png"
    return {"semana": s.ini, "asunto": asunto(s), "foto": foto, "html": html(s, d, foto), "texto": texto(s, d),
            "titulo": titulo("Lo que sigues"), "bloque": fila('<table role="presentation" width="100%" cellpadding="0" cellspacing="0">[FILAS]</table>', 16),
            "fila": fila_sigue("[URL]", "[TITULO]", "[TEXTO]"), **sigue(s, d, cambios)}


def main(argv=None):
    p = argparse.ArgumentParser(prog="recolector.correo_semana")
    p.add_argument("--sitio", default=".", type=Path)
    p.add_argument("--semana", required=True, help="el lunes, AAAA-MM-DD")
    a = p.parse_args(argv)
    d = carga(lambda n: (a.sitio / n).read_text(encoding="utf-8"))
    s = Semana(d, a.semana)
    sale = a.sitio / "reportes" / f"correo_semana_{a.semana}.html"
    sale.parent.mkdir(exist_ok=True)
    sale.write_text(html(s, d).replace("[SIGUE]", ""), encoding="utf-8")
    print(f"{sale}\nAsunto: {asunto(s)}")


if __name__ == "__main__":
    main()
