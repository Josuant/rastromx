"""Mi Rastro: al juntar lo de dos aparatos no se pierde nada ni revive lo que se quitó."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

RASTRO = Path(__file__).parent.parent / "rastro.js"


@pytest.mark.parametrize("base, aqui, alla, queda", [
    ({}, {"a": "1"}, {"b": "1"}, {"a": "1", "b": "1"}),                    # primera vez: se junta todo
    ({"a": "1", "b": "1"}, {"b": "1"}, {"a": "1", "b": "1"}, {"b": "1"}),  # quitado aquí
    ({"a": "1", "b": "1"}, {"a": "1", "b": "1"}, {"b": "1"}, {"b": "1"}),  # quitado en el otro
    ({"a": "1"}, {"a": "1", "b": "1"}, {"c": "1"}, {"b": "1", "c": "1"}),  # agregado aquí, cambiado allá
    ({"a": "1"}, {"a": "2"}, {"a": "1"}, {"a": "2"}),                      # nota editada aquí
    ({"a": "1"}, {"a": "1"}, {"a": "2"}, {"a": "2"}),                      # nota editada allá
    ({"a": "1"}, {"a": "2"}, {"a": "3"}, {"a": "2"}),                      # en los dos: este aparato
    ({"a": "1"}, {}, {"a": "2"}, {"a": "2"}),                              # quitado aquí y editado allá: se conserva
])
def test_une(base, aqui, alla, queda):
    codigo = RASTRO.read_text(encoding="utf-8") + f"\nconsole.log(JSON.stringify(Rastro.une({json.dumps(base)},{json.dumps(aqui)},{json.dumps(alla)})))"
    assert json.loads(subprocess.run(["node", "-e", codigo], capture_output=True, text=True, check=True).stdout) == queda


def test_privacidad_al_dia_si_hay_cuentas():
    """Las cuentas se encienden con cuentas/abre.py, que pone el aviso de privacidad con quien responde."""
    encendidas = "ENCENDIDAS=false" not in RASTRO.read_text(encoding="utf-8")
    texto = (RASTRO.parent / "metodologia.html").read_text(encoding="utf-8")
    assert encendidas == ("Quién responde por tus datos" in texto)
    assert not encendidas or not ("no pide registro" in texto or "No pide correo ni registro" in texto)


@pytest.mark.skipif("ENCENDIDAS=false" not in RASTRO.read_text(encoding="utf-8"), reason="ya se abrieron")
def test_abre(tmp_path):
    raiz, archivos = RASTRO.parent, ["metodologia.html", "datos.html", "rastro.js"]
    for a in archivos:
        (tmp_path / a).write_text((raiz / a).read_text(encoding="utf-8"), encoding="utf-8")
    corre = lambda *a: subprocess.run([sys.executable, str(raiz / "cuentas/abre.py"), *a, "--sitio", str(tmp_path)], capture_output=True, text=True)
    for malo in [("", ""), ("[NOMBRE]", "Calle 1, Colonia, Ciudad"), ("Ana Pérez", "[DOMICILIO] por definir ya")]:
        assert corre(*malo).returncode
    assert all((tmp_path / a).read_text(encoding="utf-8") == (raiz / a).read_text(encoding="utf-8") for a in archivos)
    r = corre("Ana Pérez & Cía", "Calle Uno 1, Centro, Ciudad de México")
    assert r.returncode == 0, r.stderr
    m = (tmp_path / "metodologia.html").read_text(encoding="utf-8")
    assert "Ana Pérez &amp; Cía, con domicilio en Calle Uno 1" in m and "no pide registro" not in m and "No pide correo ni registro" not in m
    assert m.count('id="noContar"') == m.count('id="mide"') == m.count('id="gaceta"') == m.count('id="glosario"') == 1
    assert "ENCENDIDAS=true" in (tmp_path / "rastro.js").read_text(encoding="utf-8")
    assert corre("Ana Pérez", "Calle Uno 1, Centro, Ciudad").returncode      # no se corre dos veces
