"""El mapa para buscadores: que todo lo que lista exista, sea la dirección buena y Google alcance a leerlo."""
import re
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree

import pytest

from recolector import paginas

RAIZ = Path(__file__).parent.parent
NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
MAPAS = [x.text.removeprefix(paginas.SITIO) for x in ElementTree.parse(RAIZ / "sitemap.xml").iter(NS + "loc")]


def test_robots_y_guardado_diario():
    assert "Sitemap: https://rastromx.com/sitemap.xml" in (RAIZ / "robots.txt").read_text()
    guarda = next(l for l in (RAIZ / ".github/workflows/recolectar.yml").read_text().splitlines() if "git add datos " in l).split()
    assert {"mapas", "sitemap.xml", "indice.html", "i", "v", "d", "e", "l", "m", "semana", "semanas.html"} <= set(guarda)
    assert len(MAPAS) == 8


@pytest.mark.parametrize("mapa", MAPAS)
def test_cada_direccion_existe_y_es_la_buena(mapa):
    vistas = [x.text for x in ElementTree.parse(RAIZ / mapa).iter(NS + "loc")]
    assert vistas and len(vistas) == len(set(vistas)) <= 50000
    for u in vistas:
        archivo = RAIZ / (unquote(u.removeprefix(paginas.SITIO)) or "index.html")
        t = archivo.read_text()
        assert f'<link rel="canonical" href="{u}">' in t, u
        if mapa != "mapas/paginas.xml":
            assert archivo.stat().st_size < 2_000_000 and "<h1>" in t, u          # Google lee los primeros 2 MB


def test_paginas_no_llevan_fecha_de_consulta():
    # Si la llevaran, las 10 mil cambiarían todos los días
    corte = re.search(r'"corte":"([\d-]+)"', (RAIZ / "datos.js").open().readline())[1]
    dia = "/".join(reversed(corte.split("-")))
    assert not any(f"consultado el {dia}" in p.read_text() for p in (RAIZ / "d").glob("*.html"))


def test_solo_enlaza_documentos_http():
    assert paginas.liga("javascript:alert(1)", "x") == "" and paginas.liga("", "x") == ""
    assert paginas.liga('https://a/"b', "<x>") == '<a href="https://a/&quot;b" rel="noopener">&lt;x&gt;</a>'
