"""La regla de «Grandes cambios con votos divididos» es fija: aquí está qué entra y qué no."""
import re
from pathlib import Path

import pytest

from recolector.divididas import CONSTITUCION, DINERO, LEY, corto, dividida, marca, tipo

CPEUM = "la Constitución Política de los Estados Unidos Mexicanos"


def test_uno_de_cada_cinco_gane_quien_gane():
    assert dividida(400, 100) and dividida(100, 400) and dividida(259, 234)
    assert not dividida(401, 100) and not dividida(480, 0) and not dividida(0, 0)


def test_solo_en_lo_general():
    t = f"Decreto por el que se reforma el artículo 19 de {CPEUM}, en materia de prisión preventiva oficiosa."
    assert marca(t, "En lo general y en lo particular", 335, 108, "Modificaciones Constitucionales") == [CONSTITUCION, "Prisión preventiva oficiosa"]
    assert marca(t, "En lo particular los artículos reservados", 335, 108, "Modificaciones Constitucionales") is None
    assert marca(t, "En lo general", 480, 2, "Modificaciones Constitucionales") is None


@pytest.mark.parametrize("titulo, oficial, esperado", [
    ("Decreto por el que se reforman diversas disposiciones de la Ley General de Salud", "Modificaciones a Leyes existentes", None),
    ("Decreto por el que se reforma la Ley del ISR y se expiden disposiciones de vigencia transitoria", "", None),
    (f"Decreto por el que se reforma la Ley de Amparo, Reglamentaria de los Artículos 103 y 107 de {CPEUM}", "", None),
    (f"DECRETO QUE REFORMA EL ARTÍCULO 41, FRACCIÓN VI, DE {CPEUM.upper()}", "", CONSTITUCION),
    ("Minuta con proyecto de decreto por el que se expide la Ley General de Aguas", "", LEY),
    ("Decreto por el que se expide el Reglamento de la Comisión Permanente", "Decreto", None),
    ("Presupuesto de Egresos de la Federación para el Ejercicio Fiscal 2027", "Decreto", DINERO),
    ("Decreto por el que se expide la Ley de Ingresos de la Federación para el Ejercicio Fiscal de 2025.", "Nueva Ley", DINERO),
])
def test_tipo(titulo, oficial, esperado):
    assert tipo(titulo, oficial) == esperado


@pytest.mark.parametrize("titulo, de, esperado", [
    ("Ley de Ingresos de la Federación para el Ejercicio Fiscal de 2026.", DINERO, "Ley de Ingresos 2026"),
    ("Decreto por el que se expide la Ley General de Aguas, y se reforman diversas disposiciones de la Ley de Aguas Nacionales.", LEY, "Ley General de Aguas"),
    ("Decreto por el que se expide la Ley Uno; la Ley Dos; y se reforma otra", LEY, "Ley Uno y otras"),
    ("Decreto que crea un ordenamiento", LEY, "Decreto que crea un ordenamiento"),
    (f"Decreto por el que se reforman diversas disposiciones de {CPEUM}, en materia electoral.", CONSTITUCION, "Materia electoral"),
    (f"Decreto por el que se reforman diversas disposiciones de {CPEUM}", CONSTITUCION, f"Decreto por el que se reforman diversas disposiciones de {CPEUM}"),
    (f"Decreto por el que se reforma el artículo 4o. de {CPEUM}", CONSTITUCION, "Artículo 4 de la Constitución"),
    (f"Decreto por el que se reforman los artículos 115, fracción I; 116, fracción II; y se adiciona al artículo 134, un párrafo, de {CPEUM}", CONSTITUCION, "Artículos 115, 116 y 134 de la Constitución"),
])
def test_nombre_corto_sale_del_titulo(titulo, de, esperado):
    assert corto(titulo, de) == esperado


def test_el_estilo_de_los_cuadros_no_toca_otras_partes():
    # «Últimos movimientos» usaba también la clase «q»: los cuadros de voto taparon sus títulos
    html = (Path(__file__).parent.parent / "index.html").read_text(encoding="utf-8")
    assert not re.search(r'<(?!i\b)\w+ class="q[ "]', html) and ".pm .q" not in html
