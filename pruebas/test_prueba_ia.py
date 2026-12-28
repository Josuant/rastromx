import json
import random

import pytest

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
    resp["deepseek/deepseek-v4.1-flash"] = [{"error": "length"}]
    ciegas, _ = p.a_ciegas([O], resp)
    assert sum("resumen" in r for r in ciegas[0]["respuestas"].values()) == 2
    assert "<section>" not in p.pagina(ciegas)


def test_la_muestra_es_siempre_la_misma_y_no_pasa_del_tope():
    datos = p.lee_datos("datos")
    a, b = p.elige(*datos, 100), p.elige(*datos, 100)
    assert a == b and len({o["clave"] for o in a}) == 100
    assert sum(not o["texto"] for o in a) == 10
    assert sum(p.peor_caso(a).values()) < p.TOPE


class _R:
    status_code = 200

    def __init__(self, d):
        self.d = d

    def json(self):
        return self.d

    def raise_for_status(self):
        pass


def _bien(cuerpo):
    return {"model": cuerpo["model"], "provider": "x", "usage": {"prompt_tokens": 9, "completion_tokens": 5, "cost": .01},
            "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(BIEN)}}]}


def test_corrida_completa_simulada(monkeypatch, tmp_path):
    pedidos = []

    def post(self, url, json=None, timeout=None):
        pedidos.append(json)
        return _R({"error": {"code": 429, "message": "espera"}} if len(pedidos) == 2 else _bien(json))
    monkeypatch.setenv("OPENROUTER_API_KEY", "x")
    monkeypatch.setattr(p.time, "sleep", lambda s: None)
    monkeypatch.setattr(p.requests, "get", lambda *a, **k: _R({"data": [{"id": m, "pricing": {"prompt": "0.000001", "completion": "0.000002"}} for m in p.MODELOS]}))
    monkeypatch.setattr(p.requests.Session, "post", post)
    monkeypatch.setattr("sys.argv", ["x", "--cuantas", "3", "--salida", str(tmp_path), "--gastar"])
    p.main()
    clave = json.loads((tmp_path / "clave" / "clave.json").read_text())
    assert len(pedidos) == 10 and all(u["dolares"] == .03 and u["sin_respuesta"] == 0 for u in clave["uso"].values())
    assert "openrouter" not in (tmp_path / "ciegas.json").read_text().lower()


def test_reconoce_las_cifras_con_letra_y_perdona_el_numero_de_pagina():
    assert [p.con_letra(n) for n in (16, 81, 100, 180, 365, 1000, 5000, 21600)] == [
        "dieciseis", "ochenta y uno", "cien", "ciento ochenta", "trescientos sesenta y cinco", "mil", "cinco mil", "veintiuno mil seiscientos"]
    o = {"titulo": "", "sinopsis": "", "texto": "Tendrá ciento ochenta días para que las 94 dependencias publiquen las reglas"}
    d = {"resumen": "Habría 180 días.", "no_aclara": "", "consecuencias": [],
         "efectos": [{"efecto": "x", "cita": "para que las dependencias publiquen las reglas"}]}
    assert p.revisa(o, d) == []
    assert "90" in p.revisa(o, {**d, "resumen": "Habría 90 días."})[0]
    d["efectos"][0]["cita"] = "para que las oficinas publiquen las reglas"
    assert "cita" in p.revisa(o, d)[0]


def test_si_cambia_el_original_el_resumen_con_ia_se_quita(monkeypatch, tmp_path):
    from recolector import sencillo
    r = {"clave": "a", "titulo": "T", "sinopsis": "S", "gaceta_url": None}
    x = {"clave": "a", "huella": sencillo.huella(r, ""), "resumen": "Propone algo.", "efectos": [], "consecuencias": [], "no_aclara": ""}
    monkeypatch.setattr(sencillo.almacen, "leer", lambda ruta: [x])
    monkeypatch.setattr(sencillo, "lee_datos", lambda datos, claves: ([r], {}))
    assert sencillo.armar(tmp_path, lambda r: "corta") == {"corta": {"q": "Propone algo."}}
    r["sinopsis"] = "Otra"
    assert sencillo.armar(tmp_path, lambda r: "corta") == {}


def test_si_un_modelo_no_contesta_no_gasta_en_las_demas(monkeypatch, tmp_path):
    pedidos = []

    def post(self, url, json=None, timeout=None):
        pedidos.append(json)
        return _R({"error": {"code": 404, "message": "nadie lo ofrece"}} if "deepseek" in json["model"] else _bien(json))
    monkeypatch.setenv("OPENROUTER_API_KEY", "x")
    monkeypatch.setattr(p, "precios_de_hoy", lambda: None)
    monkeypatch.setattr(p.requests.Session, "post", post)
    monkeypatch.setattr("sys.argv", ["x", "--cuantas", "3", "--salida", str(tmp_path), "--gastar"])
    with pytest.raises(SystemExit, match="nadie lo ofrece"):
        p.main()
    assert len(pedidos) == 3


def test_si_se_acaba_el_saldo_guarda_y_retoma_sin_pagar_dos_veces(monkeypatch, tmp_path):
    pagadas, limite = [], [5]

    def post(self, url, json=None, timeout=None):
        if len(pagadas) >= limite[0]:
            return _R({"error": {"code": 402, "message": "sin saldo"}})
        pagadas.append((json["model"], json["messages"][1]["content"]))
        return _R(_bien(json))
    monkeypatch.setenv("OPENROUTER_API_KEY", "x")
    monkeypatch.setattr(p, "precios_de_hoy", lambda: None)
    monkeypatch.setattr(p.time, "sleep", lambda s: None)
    monkeypatch.setattr(p.requests.Session, "post", post)
    monkeypatch.setattr("sys.argv", ["x", "--cuantas", "4", "--salida", str(tmp_path), "--gastar"])
    p.main()                      # se corta, pero entrega las que contestaron los tres
    assert len(json.loads((tmp_path / "ciegas.json").read_text())) == 1
    assert sum(map(len, json.loads((tmp_path / "avance.json").read_text()).values())) == 5
    limite[0] = 99
    p.main()
    assert len(json.loads((tmp_path / "ciegas.json").read_text())) == 4
    assert len(pagadas) == len(set(pagadas)) == 12


def test_se_detiene_sin_saldo_sin_modelo_o_si_sube_el_precio(monkeypatch):
    monkeypatch.setattr(p.time, "sleep", lambda s: None)
    monkeypatch.setenv("OPENROUTER_API_KEY", "x")
    monkeypatch.setattr(p.requests.Session, "post", lambda *a, **k: _R({"error": {"code": 402, "message": "sin saldo"}}))
    with pytest.raises(SystemExit, match="sin saldo"):
        p.contesta("deepseek/deepseek-v4.1-flash", [O, O])
    monkeypatch.setattr(p.requests, "get", lambda *a, **k: _R({"data": [{"id": "deepseek/otro", "pricing": {}}]}))
    with pytest.raises(SystemExit, match="deepseek/otro"):
        p.precios_de_hoy()
    monkeypatch.setattr(p.requests, "get", lambda *a, **k: _R({"data": [{"id": m, "pricing": {"prompt": "0.001", "completion": "0.001"}} for m in p.MODELOS]}))
    monkeypatch.setattr("sys.argv", ["x", "--cuantas", "3", "--salida", "/tmp/no", "--gastar"])
    with pytest.raises(SystemExit, match="tope"):
        p.main()
