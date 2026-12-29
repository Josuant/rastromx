"""El servicio que manda el enlace para entrar: en ensayo no envía, respeta límites y no filtra correos ni enlaces."""
import re
import subprocess
from pathlib import Path

RAIZ = Path(__file__).parent.parent


def test_servicio():
    r = subprocess.run(["node", str(RAIZ / "pruebas" / "envio.mjs")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-1500:]


def test_resumen_semanal():
    r = subprocess.run(["node", str(RAIZ / "pruebas" / "semana.mjs")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-1500:]


def test_encendido_y_sin_claves():
    """Volver a subirlo no lo apaga; y el repositorio, que es público, no lleva claves."""
    ajustes = (RAIZ / "cuentas/envio/wrangler.jsonc").read_text(encoding="utf-8")
    assert re.search(r'"ENVIO": "si"', ajustes)
    todo = "".join(p.read_text(encoding="utf-8") for p in (RAIZ / "cuentas").rglob("*") if p.suffix in {".js", ".cjs", ".jsonc", ".json", ".md"})
    assert not re.search(r"BEGIN (RSA )?PRIVATE KEY|xkeysib-", todo)
