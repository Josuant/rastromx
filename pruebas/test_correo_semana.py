"""El resumen semanal por correo: sale con y sin votaciones, trae la baja y solo dice «Lo que sigues» si hay algo."""
from pathlib import Path

from recolector import correo_semana as c
from recolector.boletin import Semana, carga

RAIZ = Path(__file__).parent.parent


def test_correo(monkeypatch):
    monkeypatch.setattr(c, "imagen", lambda *a: "data:,")
    d = carga(lambda n: (RAIZ / n).read_text(encoding="utf-8"))
    s = Semana(d, "2026-12-07")
    t = c.html(s, d)
    assert "[BAJA]" in t and "Ver la semana completa" in t and "Lo que sigues" not in t
    assert len(t.encode()) < 100_000                      # Gmail corta los más pesados
    assert "Lo que sigues" in c.html(s, d, [s.temas[0][0]])
    vacia = c.html(Semana(d, "2026-12-14"), d)
    assert "También se votó" not in vacia and "[BAJA]" in vacia
