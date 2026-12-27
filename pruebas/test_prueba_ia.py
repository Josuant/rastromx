import json
import random

from recolector import prueba_ia as p

BIEN = {"resumen": "Propone multas de 500 pesos.", "efectos": [{"efecto": "Habría multas.", "cita": "se impondrá multa de 500 pesos a quien"}],
        "consecuencias": ["Podría haber menos basura."], "no_aclara": ""}
O = {"clave": "0001", "titulo": "Reforma la Ley <X>", "sinopsis": "Multas.", "texto": "Artículo 1. Se impondrá multa de 500 pesos, a quien tire basura.", "url": ""}


def test_revisa_cifras_citas_y_falta_de_texto():
    assert p.revisa(O, BIEN) == []
    assert "cifras" in p.revisa(O, {**BIEN, "resumen": "Multas de 900 pesos."})[0]
    assert "cita" in p.revisa(O, {**BIEN, "efectos": [{"efecto": "x", "cita": "se cobrará una multa de 500 pesos"}]})[0]
    assert "da efectos sin tener el texto" in p.revisa({**O, "texto": "", "sinopsis": "500"}, BIEN)


def test_lee_rechaza_lo_incompleto():
    assert p.lee(json.dumps(BIEN)) == BIEN
    assert p.lee("```json\n" + json.dumps(BIEN) + "\n```") == BIEN
    for malo in ("hola", "[]", '{"resumen": "x"}', json.dumps({**BIEN, "efectos": ["x"]})):
        assert p.lee(malo) is None


def test_a_ciegas_no_dice_que_modelo_es_y_la_clave_cuadra():
    resp = {m: [{"texto": json.dumps({**BIEN, "resumen": f"Versión {i}"}), "modelo": m}] * 40 for i, m in enumerate(p.MODELOS)}
    ciegas, clave = p.a_ciegas([O] * 40, resp, random.Random(1))
    visto = json.dumps(ciegas) + p.pagina(ciegas)
    assert not any(m in visto for m in p.MODELOS) and "Ley &lt;X&gt;" in p.pagina(ciegas)
    for c, k in zip(ciegas, clave):
        for letra, m in k["letras"].items():
            assert c["respuestas"][letra]["resumen"] == json.loads(resp[m][0]["texto"])["resumen"]
    assert len({k["letras"]["A"] for k in clave}) == 3


def test_una_respuesta_fallida_no_entra_a_la_votacion():
    resp = {m: [{"texto": json.dumps(BIEN)}] for m in p.MODELOS}
    resp["deepseek-flash"] = [{"error": "length"}]
    ciegas, _ = p.a_ciegas([O], resp)
    assert sum("resumen" in r for r in ciegas[0]["respuestas"].values()) == 2
    assert "<section>" not in p.pagina(ciegas)


def test_la_muestra_es_siempre_la_misma_y_no_pasa_del_tope():
    datos = p.lee_datos("datos")
    a, b = p.elige(*datos, 100), p.elige(*datos, 100)
    assert a == b and len({o["clave"] for o in a}) == 100
    assert sum(not o["texto"] for o in a) == 10
    assert sum(p.peor_caso(a).values()) < p.TOPE
