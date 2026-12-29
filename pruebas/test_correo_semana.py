"""El correo de la semana que deja listo el sitio: con y sin votaciones, con la baja y con lo que llena el servicio."""
import json
from pathlib import Path

from recolector import correo_semana as c
from recolector.boletin import Semana, carga
from recolector.semanas import armar

RAIZ = Path(__file__).parent.parent


class Sitio(dict):
    def __missing__(self, n):
        return (RAIZ / n).read_text(encoding="utf-8")


def test_correo():
    d = carga(Sitio().__getitem__)
    s = Semana(d, "2026-12-07")
    for t in (c.html(s, d, "x"), c.html(Semana(d, "2026-12-14"), d, "x")):
        assert t.count("[SIGUE]") == t.count("[BAJA]") == 1 and "Ver la semana completa" in t
        assert len(t.encode()) < 60_000                   # Gmail corta los de más de 102 KB, y falta lo de cada quien
    assert "También se votó" not in c.html(Semana(d, "2026-12-14"), d, "x")


def test_archivo():
    """Los cambios de semanas sin edición van en la siguiente; los posteriores, no."""
    k = [f["n"].split("/")[-1][:-4] for f in carga(Sitio().__getitem__)["filas"][:3]]
    x = json.loads(armar(Sitio(), {k[0]: "2000-01-01", k[1]: "2026-12-08", k[2]: "2099-01-01"})[0]["semana/correo.json"])
    assert list(x["guardo"]) == [k[1]] and len(x["guardo"][k[1]]) == 3
    assert x["foto"].endswith(f"semana/{x['semana']}-correo.png") and x["texto"].count("[BAJA]") == 1
    assert all(n > 0 for t in ("tema", "ley", "diputado") for _, n in x[t].values())
