"""Las páginas de cada enlace (i/, v/, d/, e/, l/, m/), el índice y el mapa para buscadores.

Google lee solo los primeros 2 MB de cada archivo y datos.js pesa más: del buscador no alcanza a ver nada.
Por eso cada enlace tiene una página propia, ligera, con los datos principales y la liga a la ficha completa.
No llevan la fecha de consulta: cambiarían todas, todos los días.
"""
import json
from html import escape
from urllib.parse import quote

SITIO = "https://rastromx.com/"
MAX_LISTA = 200         # las leyes con más iniciativas: el resto se ve en el sitio
PARTIDO = {"MORENA": "Morena", "IND": "Independiente"}
FIRMA = ('<svg viewBox="0 0 44 22" width="40" height="20" aria-hidden="true"><path d="M10 11h24" stroke="#111" stroke-width="7"/>'
         '<circle cx="10" cy="11" r="7.5" fill="#fff" stroke="#111" stroke-width="4.5"/><circle cx="34" cy="11" r="9.7"/></svg>RastroMX')


def e(x):
    return escape(str(x), quote=True)


def liga(url, texto):
    """Enlace a un documento oficial; solo http, para no copiar otra cosa que venga en los datos."""
    return f'<a href="{e(url)}" rel="noopener">{e(texto)}</a>' if str(url).startswith(("https://", "http://")) else ""


def datos(pares):
    return "<dl>" + "".join(f"<div><dt>{e(k)}</dt><dd>{v}</dd></div>" for k, v in pares if v) + "</dl>"


def lista(titulo, renglones, total=None):
    """renglones: (ruta desde la raíz, texto, detalle)"""
    if not renglones:
        return ""
    falta = f"<p>Aquí van las {len(renglones)} más recientes de {total:,}.</p>" if total and total > len(renglones) else ""
    return (f"<h2>{e(titulo)}</h2>{falta}<ul>" +
            "".join(f'<li><a href="../{e(ruta)}">{e(t)}</a>{f"<span>{e(d)}</span>" if d else ""}</li>' for ruta, t, d in renglones) + "</ul>")


def encabezado(titulo, detalle, ruta, cabeza="", raiz="../", tipo="article", imagen="vista-previa.png", estilo="enlace.css"):
    """Hasta </head>: el título, la dirección buena y la vista previa para redes."""
    t, d = e(titulo), e(detalle)
    return ('<!DOCTYPE html>\n<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{t} | RastroMX</title><meta name="description" content="{d}"><link rel="canonical" href="{SITIO}{e(quote(ruta, safe="/~"))}">{cabeza}'
            f'<meta property="og:type" content="{tipo}"><meta property="og:site_name" content="RastroMX"><meta property="og:locale" content="es_MX">'
            f'<meta property="og:title" content="{t}"><meta property="og:description" content="{d}">'
            f'<meta property="og:image" content="{SITIO}{imagen}"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">'
            f'<meta name="twitter:card" content="summary_large_image"><link rel="stylesheet" href="{raiz}{estilo}"></head>')


def documento(titulo, detalle, ruta, cuerpo, cabeza="", raiz="../", tipo="article", imagen="vista-previa.png"):
    return (encabezado(titulo, detalle, ruta, cabeza, raiz, tipo, imagen) +
            f'<body><header><a href="{raiz}">{FIRMA}</a></header><main><h1>{e(titulo)}</h1>{cuerpo}</main>'
            f'<footer><a href="{raiz}">Buscar en RastroMX</a><a href="{raiz}indice.html">Índice</a><a href="{raiz}metodologia.html">Metodología</a></footer>'
            f'<script src="{raiz}medir.js" data-pagina></script></body></html>\n')


def pagina_enlace(titulo, detalle, destino, aviso="", imagen="vista-previa.png", ruta="", cuerpo="", boton="Ver la ficha completa"):
    """Página de un enlace. Con «#abrir», que llevan los botones de compartir, pasa directo al sitio.

    Título y descripción solo llevan lo que no cambia de un día a otro: WhatsApp y otros guardan la vista previa por mucho tiempo.
    """
    cabeza = f'<link rel="alternate" type="application/rss+xml" href="{SITIO}avisos/{aviso}.xml">' if aviso else ""
    cabeza += f'<script>location.hash==="#abrir"&&location.replace({json.dumps("../" + destino + "&de=enlace-compartido")})</script>'
    arriba, h2, resto = (cuerpo or f"<p>{e(detalle)}</p>").partition("<h2>")       # el botón, antes de las listas largas
    return documento(titulo, detalle, ruta, f'{arriba}<p><a class="b" href="../{e(destino)}">{e(boton)}</a></p>{h2}{resto}'
                     '<p class="f">Fuente: Cámara de Diputados. La fecha de consulta y los documentos están en la ficha completa.</p>', cabeza, imagen=imagen)


def votos(v, siglas=lambda g: PARTIDO.get(g, g)):
    f = "".join(f"<tr><th>{e(siglas(g))}</th><td>{n[0]}</td><td>{n[1]}</td><td>{n[2]}</td><td>{n[3] + n[4]}</td></tr>"
                for g, n in sorted(v.get("g", {}).items(), key=lambda x: (-x[1][5], x[0])))
    return ('<h2>Cómo votó cada grupo</h2><table><thead><tr><th>Grupo</th><th>A favor</th><th>En contra</th><th>Abstención</th><th>Sin votar</th></tr></thead>'
            f"<tbody>{f}</tbody></table><p>No votar no siempre es faltar: pudo haber permiso o comisión oficial.</p>") if f else ""


def indice(estados, leyes, votaciones):
    """Una página sencilla desde la que se llega a todo sin usar el buscador."""
    def ul(l):
        return "<ul>" + "".join(f'<li><a href="{e(r)}">{e(t)}</a>{f"<span>{e(d)}</span>" if d else ""}</li>' for r, t, d in l) + "</ul>"
    return documento("Índice: estados, leyes y votaciones", "Todos los estados, leyes federales y votaciones de la Cámara de Diputados que puedes consultar en RastroMX.",
                     "indice.html", f"<p><a href=\"semanas.html\">La semana en la Cámara: qué se votó y qué se propuso, semana por semana</a></p><h2>Estados</h2>{ul(estados)}<h2>Leyes federales</h2>{ul(leyes)}<h2>Votaciones</h2>{ul(votaciones)}", raiz="", tipo="website")


FIJAS = ("", "semanas.html", "indice.html", "metodologia.html", "datos.html", "anterior.html", "estado.html")


def mapa(rutas):
    """{archivo: xml}. rutas: {grupo: [(ruta, fecha AAAA-MM-DD o "")]}; la fecha es la del último cambio oficial, si se conoce."""
    ENC = '<?xml version="1.0" encoding="UTF-8"?>\n'
    NS = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'
    salida = {}
    for g, l in {"paginas": [(r, "") for r in FIJAS], **rutas}.items():
        assert len(l) <= 50000, "un mapa admite hasta 50,000 direcciones"
        salida[f"mapas/{g}.xml"] = f"{ENC}<urlset {NS}>\n" + "".join(
            f"<url><loc>{SITIO}{escape(quote(r, safe='/~'))}</loc>{f'<lastmod>{f}</lastmod>' if f else ''}</url>\n" for r, f in l) + "</urlset>\n"
    salida["sitemap.xml"] = f"{ENC}<sitemapindex {NS}>\n" + "".join(f"<sitemap><loc>{SITIO}{a}</loc></sitemap>\n" for a in salida) + "</sitemapindex>\n"
    return salida
