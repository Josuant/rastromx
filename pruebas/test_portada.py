"""La portada escrita dentro de index.html: lo que leen los buscadores sin ejecutar el sitio."""
import re
from pathlib import Path

from recolector import portada
from recolector.propuesta import leer_js

RAIZ = Path(__file__).parent.parent
HTML = (RAIZ / "index.html").read_text(encoding="utf-8")
ESCRITA = portada.MARCAS.search(HTML)[0]


def test_trae_las_cifras_de_los_datos_publicados():
    import json
    n = portada.cifras(leer_js(RAIZ / "datos.js", "DATOS"), leer_js(RAIZ / "votaciones.js", "VOTACIONES"),
                       json.loads((RAIZ / "diputados.json").read_text(encoding="utf-8"))["p"])
    for k in ("iniciativas", "aprobadas", "publicadas"):
        assert f"<b>{n[k]:,}</b>" in ESCRITA, k
    assert f"{n['votaciones']:,} del Pleno" in ESCRITA


def test_un_solo_titulo_y_enlaces_que_existen():
    assert ESCRITA.count("<h1>") == 1 and len(HTML.encode()) < 2_000_000
    rutas = [r for r in re.findall(r'href="([^"]+)"', ESCRITA) if not r.startswith(("?", "#"))]
    assert len([r for r in rutas if r.startswith("e/")]) == 32
    assert len([r for r in rutas if r.startswith("v/")]) == portada.VOTACIONES and len([r for r in rutas if r.startswith("l/")]) == portada.LEYES
    assert all((RAIZ / r).exists() for r in rutas)


def test_cuenta_como_el_sitio():
    f = lambda k, s, **x: {"n": k, "k": k, "s": s, **x}
    filas = [f("a", "Aprobada"), f("b", "Aprobada", kp=["b-antes"]), f("c", "Pendiente"), f("d", "Aprobada")]
    d = [{"s": "Aprobado", "x": "dof", "i": ["a", "b-antes", "c"]}, {"s": "Aprobado", "x": "dof", "i": ["a"]},
         {"s": "Aprobado", "x": "dof", "z": 1, "i": ["d"]}, {"s": "Aprobado", "x": "senado", "i": ["d"]}]
    n = portada.cifras(filas, {"v": [1, 2], "d": d}, [{"e": "Chiapas"}, {}])
    assert n == {"iniciativas": 4, "aprobadas": 3, "publicadas": 2, "votaciones": 2, "diputaciones": 1}


def test_sin_las_marcas_no_cambia_nada_y_el_texto_va_escapado():
    salida = {"votaciones.js": 'window.VOTACIONES={"v":[{"id":"1","f":"2026-01-02","a":"<b>x</b>","t":[1,0,0,0,0,1]}],"d":[]};\n', "diputados.json": '{"p":[]}', "leyes.json": "[]"}
    assert portada.poner("<main></main>", salida, [], {"corte": "2026-01-02"}) == "<main></main>"
    marcas = "<!-- portada escrita -->viejo<!-- fin de la portada escrita -->"
    una = portada.poner(marcas, salida, [], {"corte": "2026-01-02"})
    assert "viejo" not in una and "&lt;b&gt;x" in una and "02/01/2026" in una
    assert portada.poner(una, salida, [], {"corte": "2026-01-02"}) == una


def test_de_un_mismo_dictamen_toma_la_votacion_en_lo_general():
    v = lambda i, e, n: {"id": i, "f": "2026-12-09", "a": "Decreto", "e": e, "d": 0, "t": [n, 0, 0, 0, 0, n]}
    t = portada.escrita([], {"corte": "2026-12-10"}, {"v": [v("2", "En lo particular", 382), v("1", "En lo general y en lo particular", 420)], "d": [{"s": "Aprobado", "i": []}]}, [], [], [])
    assert "420 a favor" in t and "382" not in t and t.count('href="v/') == 1


def test_cada_icono_que_se_usa_existe():
    """Los de tema llevan la clave de temas/temas.txt: un tema nuevo sin icono saldría con el hueco."""
    hay = set(re.findall(r'<symbol id="i-([^"]+)"', HTML))
    temas = re.findall(r"^\[([^\]]+)\]", (RAIZ / "temas/temas.txt").read_text(encoding="utf-8"), re.M)
    puertas = re.findall(r'href="#i-([^"]+)"', ESCRITA)
    assert len(puertas) == 4 and hay >= {*temas, *puertas, "si", "no"}
