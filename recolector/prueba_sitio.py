"""python -m recolector.prueba_sitio — abre el sitio en Chrome y comprueba que las páginas muestran los datos.

Es la última revisión antes de que la actualización diaria se fusione sola: nadie la va a ver antes que el público.
"""
import argparse
import functools
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from datetime import date, timedelta
from html import unescape
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote

from . import portada
from .propuesta import leer_js

NAVEGADORES = ("google-chrome", "chromium", "chromium-browser", "/opt/pw-browsers/chromium")


class Callado(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def paginas(sitio):
    """[(dirección, lo que debe leerse)] según los datos que se van a publicar."""
    filas = leer_js(sitio / "datos.js", "DATOS")
    votaciones = leer_js(sitio / "votaciones.js", "VOTACIONES")
    votos = votaciones["v"]
    dip = json.loads((sitio / "diputados.json").read_text(encoding="utf-8"))
    gente = [p for p in dip["p"] if p.get("e")]
    n = portada.cifras(filas, votaciones, dip["p"])
    carta = sum("re" in p for p in gente)
    persona = gente[0]
    faltas = max(sum(x in "IV" for x in p.get("q", "")) for p in gente)
    ley = next(l for l in json.loads((sitio / "leyes.json").read_text(encoding="utf-8")) if l["i"])
    f = filas[-1]
    clave = f.get("k") or f["n"].split("/")[-1][:-4]
    previa = json.loads((sitio / "antecedentes.json").read_text(encoding="utf-8"))
    con = next(iter(previa))
    ia = next(((k, x) for f in sorted((sitio / "resumenes").glob("*.json")) for k, x in json.loads(f.read_text(encoding="utf-8")).get("ia", {}).items()), None)
    sencillo = [("?ficha=" + quote(ia[0]), "En palabras sencillas " + ia[1]["q"][:60]), ("metodologia.html", "Resúmenes hechos con IA")] if ia else []
    chiapas = [p for p in gente if p["e"] == "Chiapas"]
    reeleccion = [("?estado=chiapas", f"Reelección 2027 {sum('re' in p for p in chiapas)} de {len(chiapas)} diputaciones de Chiapas entregaron carta"), ("?vista=diputados&reeleccion=si", f"{carta} diputaciones de {len(gente)} en funciones"), ("?vista=balance", f"{carta} de las {len(gente)} personas en funciones")] if dip.get("re") else []
    ultima = max((sitio / "semana").glob("*.html")).stem                  # la página de la semana y su enlace al buscador dan la misma cifra
    fin = str(date.fromisoformat(ultima) + timedelta(6))
    suyas = sum(ultima <= f["f"] <= fin for f in filas)
    semana = [("semanas.html", "La semana en la Cámara"), (f"semana/{ultima}.html", f"{suyas:,} iniciativa"), (f"?desde={ultima}&hasta={fin}", f"{suyas:,} iniciativa")]
    return reeleccion + sencillo + semana + [("?ficha=" + quote(con), "Resumen oficial de esa iniciativa. " + previa[con]["r"][:60]), ("?ficha=" + quote(con), "En qué va"), ("?ficha=" + quote(con), "PDF del cuadro comparativo"), ("", f"cada una de las {len(gente)} diputaciones"), ("", f"Más faltas sin justificar {faltas} faltas sin justificar"), ("", "Seguir temas"), ("?vista=todas", f"{len(filas):,} iniciativas"), ("?vista=todas", f"Ver la lista: {len(filas):,} ↓"), ("?ficha=" + clave, f["td"][:60]), ("?vista=votaciones", f"{len(votos):,} votaciones del Pleno"),
            ("?diputado=" + persona["id"], "Cómo ha votado"), ("?diputado=" + persona["id"], "En los grandes cambios con votos divididos"), ("?diputado=" + persona["id"], "Su recorrido, mes a mes"), ("?diputado=" + persona["id"], "De dónde sale cada dato"), ("", "¿Hasta dónde llega una iniciativa?"),
            # la portada con datos cuenta lo mismo que la escrita para buscadores (recolector/portada.py)
            ("", f"{n['iniciativas']:,} presentadas"), ("", f"{n['aprobadas']:,} aprobadas por la Cámara,"), ("", f"{n['publicadas']:,} ya publicadas en el Diario Oficial,"),
            ("?vista=votaciones&tipo=grandes", next(v["k"][1] for v in votos if "k" in v)), (f"?vista=comparar&entre={persona['id']}-{gente[1]['id']}", "Qué tanto votaron igual"), ("?vista=senales&tipo=repetidas", "Ver qué cambió"), ("?vista=senales&tipo=antes", "Comparar los dos resúmenes"), ("?vista=senales&tipo=destino", "En el Senado desde el"), ("?estado=chiapas", "Chiapas en la Cámara de Diputados"), ("?ley=" + ley["k"], ley["n"]),
            ("inserta.html?i=" + quote(clave), f["td"][:60]), ("inserta.html?v=" + votos[0]["id"], f"{votos[0]['t'][0]} a favor"),
            ("anterior.html?q=" + quote(previa[con]["k"].split("/")[-1]), "En la legislatura actual se propuso algo parecido"), ("estado.html", "Consultado por última vez"), ("mi-rastro.html", "abre pronto" if "ENCENDIDAS=false" in (sitio / "rastro.js").read_text(encoding="utf-8") else "Crea tu cuenta gratis"), ("datos.html", f"{len(filas):,} iniciativas Consultado el")]


def texto(dom):
    """Solo lo que se lee: el código de la página también contiene los rótulos."""
    dom = re.sub(r"<(script|style)\b.*?</\1>", " ", dom, flags=re.S | re.I)
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", dom)))


def abrir(navegador, url):
    with tempfile.TemporaryDirectory() as perfil:
        r = subprocess.run([navegador, "--headless", "--no-sandbox", "--disable-gpu", f"--user-data-dir={perfil}", "--virtual-time-budget=10000", "--dump-dom", url],
                           capture_output=True, text=True, timeout=90)
    return texto(r.stdout)


def main(argv=None):
    p = argparse.ArgumentParser(prog="recolector.prueba_sitio")
    p.add_argument("--sitio", default=".", type=Path)
    a = p.parse_args(argv)
    navegador = next((n for n in map(shutil.which, NAVEGADORES) if n), None)
    if not navegador:
        raise SystemExit("no hay Chrome para probar el sitio")
    servidor = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Callado, directory=str(a.sitio)))
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    fallas = 0
    for ruta, debe in paginas(a.sitio):
        bien = " ".join(debe.split()) in abrir(navegador, f"http://127.0.0.1:{servidor.server_port}/{ruta}")
        fallas += not bien
        print("ok   " if bien else "FALLA", ruta or "inicio", "·", debe)
    servidor.shutdown()
    return 1 if fallas else 0


if __name__ == "__main__":
    sys.exit(main())
