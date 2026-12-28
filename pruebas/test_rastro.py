"""Mi Rastro: al juntar lo de dos aparatos no se pierde nada ni revive lo que se quitó."""
import json
import subprocess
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
    """No se encienden las cuentas mientras Metodología diga que el sitio no pide registro."""
    encendidas = "ENCENDIDAS=false" not in RASTRO.read_text(encoding="utf-8")
    texto = (RASTRO.parent / "metodologia.html").read_text(encoding="utf-8")
    assert not encendidas or not ("no pide registro" in texto or "No pide correo ni registro" in texto)
