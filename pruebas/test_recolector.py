"""Pruebas con páginas reales del SITL (recortadas) y con fallas simuladas. No usan internet."""
import copy
import gzip
import json
import re
import subprocess
from pathlib import Path

import pytest
import requests

from recolector import almacen, avisos, clientes, comparar, cruces, enlaces, firmas, propuesta, publicar, reeleccion, repetidas, reporte, voz
from recolector.__main__ import correr
from recolector.calidad import Revision
from recolector.fuentes import ine_secciones as ine
from recolector.fuentes import leyes_federales as ley
from recolector.fuentes import sitl_asistencias as asi
from recolector.fuentes import sitl_comisiones as com
from recolector.fuentes import sitl_dictamenes as dic
from recolector.fuentes import sitl_diputados as dip
from recolector.fuentes import sitl_iniciativas as ini
from recolector.fuentes import sitl_movimientos as mov
from recolector.fuentes import sitl_proposiciones as pro
from recolector.fuentes import sitl_sesiones as ses
from recolector.fuentes import sitl_votaciones as vot
from recolector.fuentes import sitl_votos as nom
from recolector.red import Cliente, ClienteDeArchivo, ErrorDescarga, Pagina
from recolector.texto import fecha_iso

MUESTRAS = Path(__file__).parent / "muestras"
HTML = (MUESTRAS / "iniciativas.html").read_text(encoding="utf-8")


def filas():
    return ini.poner_claves(ini.leer_pagina(HTML))


def por(expediente):
    return [r for r in filas() if r["expediente"] == expediente]


# --- Lectura -----------------------------------------------------------------

def test_todos_los_campos():
    r = por("1PO1/0001-1PO1-24")[0]
    assert r["titulo"].startswith("Proyecto de decreto, por el que se reforma el primer párrafo")
    assert (r["autor"], r["origen"], r["fecha"]) == ("Ejecutivo Federal", "Ejecutivo", "2024-09-08")
    assert r["comisiones"] == ["Hacienda y Crédito Público"]
    assert (r["estatus"], r["estatus_fecha"], r["gaceta_fecha"]) == ("Aprobada", "2024-11-26", "2024-09-18")
    assert r["gaceta_url"] == "https://gaceta.diputados.gob.mx/PDF/66/2024/sep/20240918-I-1.pdf"
    assert r["pdf_url"].endswith("/LXVI_leg/cuadros_comparativos/1PO1/0001-1PO1-24.pdf")


def test_la_opinion_no_es_dictamen():
    r = por("1PO1/0067-1PO1-24")[0]
    assert r["opinan"] == ["Presupuesto y Cuenta Pública"] and len(r["comisiones"]) == 1


def test_todas_con_opinion_no_deja_sin_comision():
    assert por("2PO2/0751-2PO2-26")[0]["comisiones"] == ["Igualdad de Género", "Derechos de la Niñez y Adolescencia"]


def test_desechada_conserva_motivo_y_fecha():
    r = next(r for r in filas() if r["estatus"] == "Desechada")
    assert r["estatus_motivo"] == "art. 89" and r["estatus_fecha"]


def test_liga_de_gaceta_repetida_se_limpia():
    assert por("1PO1/0043-1PO1-24")[0]["gaceta_url"] == \
        "https://gaceta.diputados.gob.mx/Gaceta/66/2024/oct/20241002-II-4.html#Iniciativa1"


@pytest.mark.parametrize("sucia,limpia", [
    ("https://gaceta.diputados.gob.mx/PDF/66/2025/sep/20250908-F.pdf#page=2 QW",
     "https://gaceta.diputados.gob.mx/PDF/66/2025/sep/20250908-F.pdf#page=2"),
    ("https://gaceta.diputados.gob.mx/PDF/66/2026/dic/20261208-I-1.pdf n t",
     "https://gaceta.diputados.gob.mx/PDF/66/2026/dic/20261208-I-1.pdf"),
    ("https://gaceta.diputados.gob.mx/Gaceta/66/2025/ago/20250825.html#Iniciativa11 -",
     "https://gaceta.diputados.gob.mx/Gaceta/66/2025/ago/20250825.html#Iniciativa11"),
    (". ", ""), ("https://gacet/", "")])
def test_enlace_gaceta(sucia, limpia):
    assert ini.enlace_gaceta(sucia) == limpia


@pytest.mark.parametrize("ruta,esperado", [
    ("cuadros_comparativos/1PO1/0258-1PO1-2024.pdf", "1PO1/0258-1PO1-24"),
    ("cuadros_comparativos/1PO1/0389-1PO1-24 .pdf", "1PO1/0389-1PO1-24"),
    ("cuadros_comparativos/1PO3/1339 -1PO3-26.pdf", "1PO3/1339-1PO3-26"), ("", "")])
def test_expediente(ruta, esperado):
    assert ini.expediente(ruta) == esperado


def test_fecha():
    assert fecha_iso("3 Septiembre 2024") == "2024-09-03" and fecha_iso("con fecha --") is None


def test_fila_que_no_se_entiende_detiene():
    with pytest.raises(ini.PaginaRara):
        ini.leer_pagina(HTML.replace("<b>3 </b>", "<b>99 </b>"))


# --- Claves ------------------------------------------------------------------

def test_claves_unicas_sin_perder_ninguna():
    f = filas()
    assert len({r["clave"] for r in f}) == len(f) == HTML.count("Iniciante:")
    assert len([r for r in f if r["clave"].startswith("1PO1/0157-1PO1-24~")]) == 2   # un PDF, dos iniciativas
    assert len([r for r in f if r["autor"].startswith("Carrillo Cubillas")]) == 2      # renglón idéntico repetido


def test_reconoce_la_que_recibe_expediente():
    antes = filas()
    ahora = ini.leer_pagina(HTML)
    i = next(i for i, r in enumerate(antes) if r["clave"].startswith("SP-") and r["sinopsis"])
    ahora[i]["expediente"] = "1PO1/7777-1PO1-24"
    ini.poner_claves(ahora, antes)
    assert ahora[i]["clave"] == "1PO1/7777-1PO1-24" and ahora[i]["claves_previas"] == [antes[i]["clave"]]
    # y lo recuerda en las corridas siguientes
    despues = ini.leer_pagina(HTML)
    despues[i]["expediente"] = "1PO1/7777-1PO1-24"
    ini.poner_claves(despues, ahora)
    assert despues[i]["claves_previas"] == [antes[i]["clave"]]


# --- Red ---------------------------------------------------------------------

class Sesion:
    def __init__(self, *respuestas):
        self.headers, self.cola, self.llamadas = {}, list(respuestas), 0

    def get(self, url, timeout):
        self.llamadas += 1
        r = self.cola.pop(0) if len(self.cola) > 1 else self.cola[0]
        if isinstance(r, Exception):
            raise r
        x = requests.Response()
        x.status_code, x._content = r
        return x


BUENA = (200, "<html>año SINOPSIS</html>".encode())


def cliente(*respuestas, **k):
    esperas = []
    c = Cliente(sesion=Sesion(*respuestas), dormir=esperas.append, **k)
    return c, esperas


@pytest.mark.parametrize("falla", [(503, b""), requests.Timeout(), (200, b"<html>cortada"), (200, b"<html>otra cosa</html>")])
def test_reintenta_y_se_recupera(falla):
    c, esperas = cliente(falla, falla, BUENA)
    assert "año" in c.pedir("https://x.mx/a", ("SINOPSIS",)).texto
    assert c.sesion.llamadas == 3 and max(esperas) > 3


def test_no_insiste_si_esta_prohibido():
    c, _ = cliente((403, b""))
    with pytest.raises(ErrorDescarga):
        c.pedir("https://x.mx/a")
    assert c.sesion.llamadas == 1


def test_deja_en_paz_un_sitio_caido():
    c, _ = cliente((500, b""), intentos=1, fallas_max=2)
    for _i in range(4):
        with pytest.raises(ErrorDescarga):
            c.pedir("https://x.mx/a")
    assert c.sesion.llamadas == 2


def test_la_copia_cruda_se_puede_releer(tmp_path):
    c, _ = cliente(BUENA, carpeta_cruda=tmp_path)
    p = c.pedir("https://x.mx/a?b=1")
    assert ClienteDeArchivo(tmp_path).pedir("https://x.mx/a?b=1") == p


# --- Corrida completa --------------------------------------------------------

class Fijo:
    """Cliente que contesta lo mismo a toda petición."""
    def __init__(self, texto):
        self.texto = texto

    def pedir(self, url, debe_tener=(), codificacion="utf-8"):
        if isinstance(self.texto, Exception):
            raise self.texto
        return Pagina(url, self.texto, "", "")


HOY = "2026-12-25T10:00:00-06:00"


def test_corrida_detecta_cambio_de_estatus(tmp_path):
    assert correr(ini, Fijo(HTML), tmp_path, HOY)["resultado"] == "ok"
    otra = HTML.replace("<b>Pendiente</b>", "<b>Retirada</b>", 1)
    assert otra != HTML
    r = correr(ini, Fijo(otra), tmp_path, HOY)
    assert r["cambios"] == {"alta": 0, "cambio": 1, "baja": 0}
    c = almacen.leer(tmp_path / "cambios" / "iniciativas.jsonl")
    assert [(c[0]["campo"], c[0]["antes"], c[0]["ahora"])] == [("estatus", "Pendiente", "Retirada")]


@pytest.mark.parametrize("malo", [ErrorDescarga("caído"), "<html><table></table></html>",
                                  HTML.replace("<b>Pendiente</b>", "<b>Traspapelada</b>")])
def test_si_algo_falla_no_toca_lo_guardado(tmp_path, malo):
    correr(ini, Fijo(HTML), tmp_path, HOY)
    antes = (tmp_path / "iniciativas.jsonl").read_bytes()
    assert correr(ini, Fijo(malo), tmp_path, HOY)["resultado"] in ("error", "detenida")
    assert (tmp_path / "iniciativas.jsonl").read_bytes() == antes


def test_frena_si_desaparecen_muchas():
    antes = [{**copy.deepcopy(filas()[0]), "clave": f"x{i}"} for i in range(2000)]
    rev = Revision()
    ini.revisar(antes[:1950], antes, rev, "2026-12-25")
    assert any("desaparecieron 50" in a for a in rev.altos)


def test_plan_b_por_origen():
    class PorOrigen(Fijo):
        def pedir(self, url, *a, **k):
            if "filit=&" in url:
                raise ErrorDescarga("muy grande")
            vacia = "<html>Iniciativas</html>"
            return Pagina(url, HTML if "filit=1&" in url else vacia, "", "")
    assert len(ini.bajar(PorOrigen(""))) == HTML.count("Iniciante:")


# --- Otras fuentes -----------------------------------------------------------

def test_votacion_cuadra_con_su_total():
    lista = vot.leer_lista((MUESTRAS / "votaciones_lista.html").read_text(encoding="utf-8"))
    assert (lista[0]["clave"], lista[0]["fecha"]) == ("2", "2024-09-03") and lista[2]["fecha"] == "2024-09-18"
    grupos, total = vot.leer_resultado((MUESTRAS / "votacion_2.html").read_text(encoding="utf-8"))
    assert grupos["MORENA"]["favor"] == 250 and grupos["PAN"]["contra"] == 71
    assert all(sum(g[c] for g in grupos.values()) == total[c] for c in vot.COLUMNAS)


def test_diputados():
    pagina = ('<table><tr><td colspan=3><img src="images/pri01.png"></td></tr>'
              '<tr><td><a href="curricula.php?dipt=391">1 Abreu Artiñano Rocío</a></td><td> Campeche</td><td> Circ. 3</td></tr></table>')
    r = dip.leer_pagina(pagina)[0]
    assert (r["clave"], r["nombre"], r["grupo"], r["distrito_o_circunscripcion"]) == ("391", "Abreu Artiñano Rocío", "PRI", 3)
    assert r["eleccion"] == "representación proporcional"


# --- Publicación -------------------------------------------------------------

def test_publica_completo_y_con_correcciones(tmp_path):
    correr_ok = correr(ini, Fijo(HTML), tmp_path, HOY)
    almacen.guardar(tmp_path / "estado.jsonl", [{**correr_ok, "ultima_buena": HOY}])
    almacen.guardar_json(tmp_path / "correcciones.json", {"1PO1/0001-1PO1-24": {"fecha": "2024-09-09"}})
    f, corte = publicar.armar(tmp_path)
    r = next(x for x in f if x["n"] == "1PO1/0001-1PO1-24.pdf")
    assert r["f"] == "2024-09-09" and corte["corte"] == "2026-12-25" and corte["total"] == len(f)
    assert not any(x["t"].endswith("…") or x["td"].endswith("…") for x in f)
    json.dumps(f)


def test_no_publica_sin_corrida_buena(tmp_path):
    correr(ini, Fijo(HTML), tmp_path, HOY)
    with pytest.raises(SystemExit):
        publicar.armar(tmp_path)


def test_publica_fecha_de_estatus_y_clave_para_enlaces():
    r = {**por("1PO1/0001-1PO1-24")[0], "fecha": "2024-09-05", "estatus": "Aprobada", "estatus_fecha": "2024-11-26"}
    f = publicar.fila(0, r, {})
    assert f["sf"] == "2024-11-26" and "k" not in f and "kp" not in f
    assert publicar.fila(0, {**r, "estatus_fecha": "2024-01-01"}, {})["sf"] == ""      # imposible: antes de presentarse
    assert publicar.fila(0, {**r, "estatus_fecha": None}, {})["sf"] == ""
    f = publicar.fila(0, {**r, "clave": "SP-2", "expediente": "", "claves_previas": ["SP-1"]}, {})
    assert f["k"] == "SP-2" and f["kp"] == ["SP-1"]


# --- Propuesta diaria ----------------------------------------------------------
def sitio_de_prueba(tmp_path, registros, html='DATOS_INFO <script src="datos.js?v=rmx18"></script><script src="votaciones.js?v=rmx18"></script>'):
    """Un sitio publicado con `registros` y una carpeta de datos lista para cambiar."""
    datos, sitio = tmp_path / "datos", tmp_path / "sitio"
    sitio.mkdir()
    almacen.guardar(datos / "estado.jsonl", [{"fuente": "iniciativas", "resultado": "ok", "ultima_buena": HOY}])
    almacen.guardar(datos / "iniciativas.jsonl", registros)
    for ruta, texto in publicar.archivos(datos)[0].items():
        almacen._escribir(sitio / ruta, texto)
    (sitio / "index.html").write_text(html, encoding="utf-8")
    return datos, sitio


def test_propuesta_sin_cambios_no_toca_el_sitio(tmp_path):
    datos, sitio = sitio_de_prueba(tmp_path, filas())
    antes = (sitio / "datos.js").read_bytes()
    almacen.guardar(datos / "estado.jsonl", [{"fuente": "iniciativas", "resultado": "ok", "ultima_buena": "2026-12-31T05:43:00-06:00"}])
    assert propuesta.preparar(datos, sitio, filas()) == "el sitio ya tiene estos datos"
    assert (sitio / "datos.js").read_bytes() == antes and "rmx18" in (sitio / "index.html").read_text()


def test_propuesta_a_los_siete_dias_sin_cambios_pone_la_fecha(tmp_path):
    datos, sitio = sitio_de_prueba(tmp_path, filas())
    antes = propuesta.leer_js(sitio / "datos.js", "DATOS")
    almacen.guardar(datos / "estado.jsonl", [{"fuente": "iniciativas", "resultado": "ok", "ultima_buena": "2027-01-01T05:43:00-06:00"}])
    titulo, cuerpo, alto = propuesta.preparar(datos, sitio, filas())
    assert titulo == "Datos al 2027-01-01. Sin cambios, solo la fecha de consulta" and "desde la consulta del 2026-12-25" in cuerpo
    assert propuesta.leer_js(sitio / "datos.js", "DATOS_INFO")["corte"] == "2027-01-01"
    assert propuesta.leer_js(sitio / "datos.js", "DATOS") == antes


def test_propuesta_espera_al_sitio_adaptado(tmp_path):
    datos, sitio = sitio_de_prueba(tmp_path, filas()[:-1], html='<script src="datos.js?v=r9"></script>')
    almacen.guardar(datos / "iniciativas.jsonl", filas())
    assert "adaptado" in propuesta.preparar(datos, sitio, filas()[:-1])


def test_propuesta_describe_los_cambios(tmp_path):
    ahora = copy.deepcopy(filas())
    antes = copy.deepcopy(ahora[:-1])                       # la última es nueva
    pend = next(r for r in antes if r["estatus"] == "Pendiente" and r["expediente"])
    con_exp = next(r for r in antes if r["expediente"] and r is not pend)
    nuevo = {r["clave"]: r for r in ahora}
    nuevo[pend["clave"]].update(estatus="Aprobada", titulo="Avisa a @alguien <b>")
    nuevo[con_exp["clave"]]["claves_previas"] = ["SP-1"]     # recibió expediente: no es alta ni baja
    con_exp.update(clave="SP-1", expediente="")
    datos, sitio = sitio_de_prueba(tmp_path, antes)
    almacen.guardar(datos / "iniciativas.jsonl", ahora)
    titulo, cuerpo, alto = propuesta.preparar(datos, sitio, antes)
    assert titulo == "Datos al 2026-12-25. Nuevas: 1. Cambios de estatus: 1" and alto == [] and "Espera tu revisión" not in cuerpo
    assert "Pendiente → **Aprobada**" in cuerpo and "Recibieron expediente: 1" in cuerpo
    assert "Ya no aparecen" not in cuerpo and "@" not in cuerpo and "<b>" not in cuerpo
    assert len(propuesta.leer_js(sitio / "datos.js", "DATOS")) == len(ahora)
    html = (sitio / "index.html").read_text()
    assert "datos.js?v=20261225" in html and "votaciones.js?v=20261225" in html


def test_propuesta_por_solo_un_cambio_en_votaciones(tmp_path):
    datos, sitio = sitio_de_prueba(tmp_path, filas())
    almacen.guardar(datos / "votaciones.jsonl", [votacion("7", "DECRETO X (EN LO GENERAL)", 300, 100)])
    titulo, cuerpo, alto = propuesta.preparar(datos, sitio, filas())
    assert "| Votaciones del Pleno | 0 | 1 |" in cuerpo


# --- Dictámenes y su cruce con votaciones -----------------------------------------
DICTAMENES = (MUESTRAS / "dictamenes.html").read_text(encoding="utf-8")


def votacion(clave, asunto, favor, contra, fecha="2025-04-23", abst=0):
    n = {"favor": favor, "contra": contra, "abstencion": abst, "solo_asistencia": 0,
         "ausente": 500 - favor - contra - abst, "total": 500}
    return {"clave": clave, "fecha": fecha, "asunto": asunto, "total": n, "grupos": {"MORENA": n}, "cuadra": True}


def test_lee_dictamenes():
    armas, derechos, rechazado, _ = dic.leer_pagina(DICTAMENES)
    assert armas["fecha"] == "2025-04-23" and armas["senado_fecha"] == "2025-04-30" and armas["dof_fecha"] == "2025-05-29"
    assert armas["dof_url"].startswith("https://www.dof.gob.mx/") and armas["comisiones"] == ["Defensa Nacional"]
    assert derechos["titulo"].startswith("Decreto") and rechazado["estado"] == "Rechazado"


class PorIniciativa:
    """El listado completo y, con init=N, el dictamen de una iniciativa. Cuenta las peticiones."""
    def __init__(self, falla=()):
        self.pedidas, self.falla = [], falla

    def pedir(self, url, *_):
        n = dic.numero(url)
        self.pedidas.append(n)
        if n in self.falla:
            raise ErrorDescarga(url)
        if not n:
            return Pagina(url, DICTAMENES, HOY, "")
        fila = DICTAMENES.split("<tr bgcolor")[1]
        return Pagina(url, "<table><tr bgcolor" + fila + "</table>", HOY, "")


def test_vincula_una_sola_vez_y_reintenta_lo_que_fallo(tmp_path):
    liga = dic.URL + "&init="
    almacen.guardar(tmp_path / "iniciativas.jsonl", [{"dictamen_url": liga + "2"}, {"dictamen_url": liga + "9"}, {"dictamen_url": ""}])
    uno = PorIniciativa(falla=("9",))
    r = dic.bajar(uno, datos=tmp_path)
    assert uno.pedidas == ["", "2", "9"] and r[0]["iniciativas"] == ["2"]
    dos = PorIniciativa()
    r = dic.bajar(dos, anteriores=r, datos=tmp_path)
    assert dos.pedidas == ["", "9"] and r[0]["iniciativas"] == ["2", "9"]
    rev = Revision()
    dic.revisar(r, r, rev, HOY[:10])
    assert not rev.altos


def test_cruce_solo_une_lo_seguro():
    d = dic.leer_pagina(DICTAMENES)
    armas, bis = d[0]["clave"], d[3]
    asunto = "DECRETO POR EL QUE SE REFORMAN, ADICIONAN Y DEROGAN DIVERSAS DISPOSICIONES DE LA LEY FEDERAL DE ARMAS DE FUEGO Y EXPLOSIVOS (EN LO GENERAL)"
    u = cruces.votaciones_con_dictamen([
        votacion("1", asunto, 476, 0, abst=2),
        votacion("2", asunto.replace("GENERAL", "PARTICULAR"), 300, 100),             # mismo asunto, otros votos
        votacion("3", asunto, 476, 0, fecha="2025-04-24", abst=2),                    # otro día
        votacion("4", "ACUERDO POR EL QUE SE DESIGNA A UNA PERSONA", 476, 0, abst=2),  # mismos votos, otro tema
        votacion("5", "DECRETO DE LA LEY FEDERAL DEL TRABAJO", 300, 1, fecha=bis["fecha"])], d)
    assert u == {"1": armas, "2": armas}
    assert cruces.partes(asunto)[1] == "EN LO GENERAL"


def test_resumenes_repartidos_y_sin_basura():
    r = [{**x, "sinopsis": "Texto oficial de prueba"} for x in filas()]
    r[0]["sinopsis"] = "i"
    g = publicar.armar_resumenes(r)
    assert sum(map(len, g)) == len(r) - 1 and len(g) == publicar.GRUPOS
    assert publicar.grupo("0001-1PO1-24") == 8          # el mismo que calcula index.html


# --- Voto por persona, comisiones y secciones ----------------------------------------
VOTOS_MC = (MUESTRAS / "votos_mc_348.html").read_text(encoding="utf-8")


def test_lee_votos_por_persona():
    filas_ = nom.leer_lista(VOTOS_MC)
    assert filas_[0] == ("228", "Calzada Mercado Mario", "N")
    assert (len(filas_), sum(f[2] == "F" for f in filas_)) == (29, 25)


@pytest.mark.parametrize("favor, guarda", [(25, True), (24, False)])
def test_votos_solo_si_cuadran_con_el_estadistico(tmp_path, favor, guarda):
    n = {"favor": favor, "contra": 0, "abstencion": 0, "solo_asistencia": 0, "ausente": 29 - favor, "total": 29}
    almacen.guardar(tmp_path / "votaciones.jsonl",
                    [{"clave": "348", "fecha": "2026-12-10", "asunto": "X", "grupos": {"MC": n}, "cuadra": True, "url": ""}])
    antes = [{"clave": "228", "nombre": "Calzada Mercado Mario", "votos": {"PRI": {"1": "F"}}}]
    personas = {p["clave"]: p for p in nom.bajar(Fijo(VOTOS_MC), antes, datos=tmp_path)}
    assert len(personas) == (29 if guarda else 1)
    assert personas["228"]["votos"] == {"PRI": {"1": "F"}, **({"MC": {"348": "N"}} if guarda else {})}


def test_lee_comision():
    filas_ = com.leer_integrantes((MUESTRAS / "comision.html").read_text(encoding="utf-8"))
    cargos = [f[0] for f in filas_]
    assert cargos.count("presidencia") == 1 and cargos.count("secretaria") == 6 and cargos.count("integrante") == 9
    assert filas_[0] == ('presidencia', '221', 'Castillo López Eduardo', 'MORENA')


def test_contacto_solo_guarda_correo_y_suplente():
    t = "<p>Fecha de Nacimiento: 01-enero-1980 Correo electrónico: Ana.Paz@diputados.gob.mx Suplente: Luz Mora COMISIONES A LAS que</p>"
    assert dip.leer_contacto(t) == {"correo": "ana.paz@diputados.gob.mx", "suplente": "Luz Mora"}


CATALOGO = ine.CABEZA + "\r\n" + "\r\n".join(f"1|AGUASCALIENTES|{d}|{m}|{n}|{s}|U" for d, m, n, s in
                                          [(1, 2, "ASIENTOS", 1), (1, 2, "ASIENTOS", 2), (2, 1, "AGUASCALIENTES", 3), (1, 1, "AGUASCALIENTES", 5)])


def test_secciones_por_tramos():
    r = ine.leer_catalogo(CATALOGO)[0]
    assert r["secciones"] == [1, 2, 1, 3, 3, 2, 5, 5, 1] and (r["total"], r["distritos"]) == (4, 2)
    assert r["municipios"] == {"AGUASCALIENTES": [1, 2], "ASIENTOS": [1]}
    with pytest.raises(ValueError):
        ine.leer_catalogo(CATALOGO + "\r\n1|AGUASCALIENTES|2|2|ASIENTOS|1|U")     # una sección en dos distritos


def test_catalogo_mas_reciente():
    a = lambda **k: {"entidad": None, "formato": "txt", "corte": 2026, "corte_mes": "Octubre", **k}
    assert ine.elegir([a(corte_mes="Agosto"), a(), a(entidad=1, corte=2027), a(formato="xlsx", corte=2027)]) == a()


def test_distinto_a_su_grupo():
    voto = lambda k, l, g="PT": {"clave": k, "votos": {g: {"9": l}}}
    assert publicar.distintos([voto("1", "F"), voto("2", "F"), voto("3", "C"), voto("4", "N")]) == {("9", "PT"): "F"}
    assert publicar.distintos([voto("1", "F"), voto("2", "C"), voto("3", "F"), voto("4", "C")]) == {}      # empate
    assert publicar.distintos([voto("1", "F"), voto("2", "F")]) == {}                                      # muy pocos
    assert publicar.distintos([voto(str(i), "F", "IND") for i in range(5)]) == {}                          # no es un grupo


def test_publica_personas_con_cambio_de_grupo(tmp_path):
    almacen.guardar(tmp_path / "diputados.jsonl", [{"clave": "7", "nombre": "Paz Ana", "grupo": "PRI", "entidad": "Colima",
                    "eleccion": "mayoría relativa", "distrito_o_circunscripcion": 1}])
    almacen.guardar(tmp_path / "votos.jsonl", [
        {"clave": "7", "nombre": "Paz Ana", "votos": {"MC": {"1": "F"}, "PRI": {"2": "C"}}},
        {"clave": "8", "nombre": "Sol Luz", "votos": {"PT": {"1": "N"}}}])
    r = publicar.armar_diputados(tmp_path, [{"id": "2"}, {"id": "1"}, {"id": "0"}])
    ana, luz = r["p"]
    assert r["v"] == ["2", "1"]                       # la 0 no tiene votos por persona: no se publica
    assert (ana["g"], ana["v"], ana["gs"], ana["gv"]) == ("PRI", "CF", ["MC", "PRI"], "10")
    assert (luz["v"], luz["g"], "e" in luz) == (".N", "PT", False)      # ya no está en funciones


# --- Asistencia a sesiones -------------------------------------------------------------
ASIS_PAN = (MUESTRAS / "asistencias_pan_30.html").read_text(encoding="utf-8")


def test_lee_calendario_de_sesiones():
    r = ses.leer_calendario((MUESTRAS / "calendario.html").read_text(encoding="utf-8"), "P")
    assert [(x["clave"], x["fecha"]) for x in r[:2]] == [("183", "2026-02-01"), ("184", "2026-02-01")]
    assert {x["periodo"] for x in r} == {"P"} and r[0]["url"].endswith("asisteinifinsesionnplxvi.php?sesiont=183")


def test_lee_asistencias_con_su_motivo():
    filas_, totales = asi.leer_lista(ASIS_PAN)
    assert filas_[0] == ("65", "Anaya Llamas José Guillermo", "A") and len(filas_) == 71
    assert totales == {"A": 68, "C": 0, "O": 1, "P": 0, "J": 2, "I": 0, "V": 0}
    assert asi.leer_lista(ASIS_PAN.replace("OFICIAL COMISIÓN", "OTRA COSA", 1))[0] != filas_       # nunca se adivina


@pytest.mark.parametrize("cambio, guarda", [(("", ""), True), (("Inasistencias justificadas: 2", "Inasistencias justificadas: 3"), False),
                                            (("OFICIAL COMISIÓN", "OTRA COSA"), False)])
def test_asistencias_solo_si_dan_los_totales_de_la_pagina(tmp_path, monkeypatch, cambio, guarda):
    monkeypatch.setattr(asi, "PARTIDOS", {"PAN": 3})
    monkeypatch.setattr(asi, "MINIMO", 50)
    almacen.guardar(tmp_path / "sesiones.jsonl", [{"clave": "30", "fecha": "2024-11-20", "periodo": "P", "url": ""}])
    texto = re.sub(r"\s+", " ", ASIS_PAN)
    assert cambio[0] in texto
    r = asi.bajar(Fijo(texto.replace(*cambio) if cambio[0] else texto), [], datos=tmp_path)
    assert len(r) == (71 if guarda else 0)


def test_asistencia_publicada_por_persona(tmp_path):
    almacen.guardar(tmp_path / "votos.jsonl", [{"clave": "7", "nombre": "Paz Ana", "votos": {"MC": {"1": "N"}}},
                                               {"clave": "8", "nombre": "Sol Luz", "votos": {"PT": {"1": "F"}}}])
    almacen.guardar(tmp_path / "sesiones.jsonl", [{"clave": c, "fecha": f, "periodo": "P", "url": ""} for c, f in
                                                  (("1", "2024-09-01"), ("2", "2024-09-03"), ("3", "2024-09-04"))])
    almacen.guardar(tmp_path / "asistencias.jsonl", [{"clave": "7", "nombre": "Paz Ana", "votos": {"MC": {"1": "A"}, "PRI": {"2": "J"}}}])
    r = publicar.armar_diputados(tmp_path, [{"id": "1"}])
    assert r["f"] == ["2024-09-03", "2024-09-01"]         # la 3 no tiene lista: no se publica
    assert r["p"][0]["q"] == "JA" and "q" not in r["p"][1]


# --- Proposiciones con punto de acuerdo --------------------------------------------------
PROPOSICIONES = (MUESTRAS / "proposiciones.html").read_text(encoding="utf-8")


def test_lee_proposiciones():
    des, apr, rara = pro.leer_pagina(PROPOSICIONES)
    assert (des["estatus"], des["estatus_motivo"], des["estatus_fecha"]) == ("Desechada", "art. 184, num 2", "2025-01-31")
    assert des["fecha"] == "2024-10-02" and des["gaceta_url"].endswith("#Proposicion3") and "infosen.senado" in des["dictamen_url"]
    assert (apr["estatus"], apr["origen"]) == ("Aprobada", "Senadores") and apr["pide"] and apr["aprobado"]
    assert (rara["autor"], rara["origen"]) == ("Moreno Guerra Evangelina", "MORENA")     # el SITL dejó una letra suelta
    with pytest.raises(ErrorDescarga):
        pro.leer_pagina(PROPOSICIONES.replace("<b>2 </b>", "<b>9 </b>"))


class DosPaginas:
    """La lista de proposiciones y el cuadro con el total oficial."""
    def __init__(self, total):
        self.cuadro = "<table><tr><td>Total</td>" + "<td>0</td>" * 9 + f"<td>{total}</td><td>0</td></tr></table>"

    def pedir(self, url, debe_tener=()):
        return Pagina(url, self.cuadro if url == pro.CUADRO else PROPOSICIONES, "", "")


def test_proposiciones_solo_si_dan_el_total_oficial():
    r = pro.bajar(DosPaginas(3))
    assert len({x["clave"] for x in r}) == 3 and [x["fecha"] for x in r] == sorted(x["fecha"] for x in r)
    with pytest.raises(ErrorDescarga):
        pro.bajar(DosPaginas(4))


def test_exhortos_publicados(tmp_path):
    almacen.guardar(tmp_path / "proposiciones.jsonl", pro.bajar(DosPaginas(3)))
    lista, textos = publicar.armar_exhortos(tmp_path)
    assert [x["f"] for x in lista] == sorted((x["f"] for x in lista), reverse=True)
    assert all(textos[publicar.grupo(x["k"])][x["k"]][0] for x in lista)


# --- Licencias y cambios de grupo ---------------------------------------------------------
MOVIMIENTOS = (MUESTRAS / "movimientos.html").read_text(encoding="utf-8")


def test_lee_movimientos():
    f = mov.leer_periodo(MOVIMIENTOS, "P")
    assert (f[0]["tipo"], f[0]["nombre"], f[0]["fecha"], f[0]["suplente"]) == (
        "licencia", "Natale López Juan Carlos", "2024-09-01", "Vázquez Navarro Enrique")
    c = next(x for x in f if x["tipo"] == "cambio")
    assert (c["nombre"], c["grupo_anterior"], c["grupo"]) == ("Acosta Islas Anabel", "MORENA", "PVEM")
    assert not any("*" in x["suplente"] for x in f)
    with pytest.raises(ErrorDescarga):
        mov.leer_periodo(MOVIMIENTOS.replace("Protestas", "Otra cosa"), "P")


@pytest.mark.parametrize("de_mas, guarda", [(0, True), (1, False)])
def test_movimientos_solo_si_dan_los_totales_oficiales(de_mas, guarda):
    n = [10 + de_mas, 9, 6, 5, 7]
    cuadro = ('<a href="movimientos_de_diputadosnplxvi.php?pert=1">P</a><table><tr><td>Total por Legislatura</td>'
              + "".join(f"<td>{x}</td>" for x in n) + "</tr></table>")

    class Sitio:
        def pedir(self, url, debe_tener=()):
            return Pagina(url, cuadro if url == mov.CUADRO else MOVIMIENTOS, "", "")
    if guarda:
        assert len(mov.bajar(Sitio())) == sum(n)
    else:
        with pytest.raises(ErrorDescarga):
            mov.bajar(Sitio())


def test_movimientos_publicados(tmp_path):
    base = {"grupo": "PT", "grupo_anterior": "", "entidad": "X"}
    almacen.guardar(tmp_path / "movimientos.jsonl", [
        {"clave": "1", "tipo": "licencia", "nombre": "Paz Ana", "fecha": "2025-01-01", "suplente": "Sol Luz", **base},
        {"clave": "2", "tipo": "licencia", "nombre": "Paz Ana", "fecha": "2025-01-01", "suplente": "Sol Luz", **base},
        {"clave": "3", "tipo": "protesta", "nombre": "Sol Luz", "fecha": "2025-01-02", "suplente": "", **base}])
    r = publicar.armar_movimientos(tmp_path, [{"id": "7", "n": "Paz Ana"}])
    assert [(m[1], m[2], m[6]) for m in r] == [("protesta", "", "Paz Ana"), ("licencia", "7", "Sol Luz")]     # la repetida, una vez


# --- Páginas para la vista previa de los enlaces --------------------------------------------
def test_pagina_de_enlace_no_deja_pasar_codigo():
    p = publicar.pagina_enlace('Ley "A" <script>x</script>', "B & C", "?ficha=a%2Fb")
    assert "<script>x" not in p and "&quot;A&quot;" in p and "B &amp; C" in p
    assert p.count("<script>") == 1 and 'location.hash==="#abrir"&&location.replace("../?ficha=a%2Fb&de=enlace-compartido")' in p


def test_enlaces_de_claves_viejas_siguen_sirviendo(tmp_path):
    almacen.guardar(tmp_path / "diputados.jsonl", [{"clave": "7", "nombre": "Paz Sol Ana Luz", "correo": "ana.paz@x", "entidad": "Jalisco"}])
    almacen.guardar(tmp_path / "leyes.jsonl", [{"clave": "lgs", "nombre": "Ley General de Salud", "publicada": "1984-02-07", "ultima_reforma": "", "ultima_texto": "",
                                                 "nota": "", "vigente": True, "reformas_url": "", "pdf_url": ""}])
    filas = [{"k": "1PO1/0157-1PO1-24~96b086", "kp": ["SP-abc"], "n": "", "t": "Título", "a": "Paz Ana", "p": "MC", "f": "2024-10-02"}]
    votos = {"v": [{"id": "9", "a": "Decreto", "f": "2024-10-03", "t": [3, 1, 1, 1, 2, 8]}]}
    r = publicar.armar_enlaces(tmp_path, filas, votos, [{"id": "7", "n": "Paz Sol Ana Luz"}])
    assert set(r) == {"i/1PO1_0157-1PO1-24~96b086.html", "i/SP-abc.html", "v/9.html", "d/7.html", "e/jalisco.html", "l/lgs.html",
                      "indice.html", "sitemap.xml", *(f"mapas/{g}.xml" for g in ("paginas", "iniciativas", "votaciones", "diputaciones", "estados", "leyes", "minutas"))}
    assert r["i/SP-abc.html"] == r["i/1PO1_0157-1PO1-24~96b086.html"] and "02/10/2024" in r["i/SP-abc.html"]
    assert "3 a favor, 1 en contra, 1 abstención y 3 sin votar" in r["v/9.html"] and "Ana Luz Paz Sol" in r["d/7.html"]
    # La clave vieja abre, pero solo la vigente va en el mapa y se declara como la buena
    assert "SP-abc" not in r["mapas/iniciativas.xml"] and "/i/1PO1_0157-1PO1-24~96b086.html</loc><lastmod>2024-10-02<" in r["mapas/iniciativas.xml"]
    assert 'rel="canonical" href="https://rastromx.com/i/1PO1_0157-1PO1-24~96b086.html"' in r["i/SP-abc.html"]


def test_cada_estado_tiene_enlace_e_imagen(tmp_path):
    raiz = Path(__file__).parent.parent
    estados = {d["entidad"] for d in almacen.leer(raiz / "datos" / "diputados.jsonl") if d.get("entidad")}
    assert len(estados) == 32
    for e in estados:
        assert (raiz / "e" / f"{publicar.clave_estado(e)}.png").exists(), e
    almacen.guardar(tmp_path / "diputados.jsonl", [{"clave": "7", "nombre": "Paz Sol Ana Luz", "entidad": "México"}])
    p = publicar.armar_enlaces(tmp_path, [], {"v": []}, [])["e/estado-de-mexico.html"]
    assert "representa al Estado de México" in p and "e/estado-de-mexico.png" in p and "../?estado=estado-de-mexico" in p


# --- Minutas ---------------------------------------------------------------------------------
from recolector.fuentes import gaceta, sitl_minutas  # noqa: E402

FILA_MINUTA = """<table><tr><td class="Estilotabla"><b>1</b> <a href="cuadros_comparativos/1PO1/M001-1PO1-24.pdf%20">Proyecto de decreto que reforma X.</a>
Proponente: <b>{tipo}</b> Fecha de presentación: <b>24-Septiembre-2024</b> Cámara de Origen: <b>Cámara de Senadores</b></td>
<td class="Estilotabla"><b>{turno}</b> Publicación en Gaceta: <a href="https://gaceta.diputados.gob.mx/Gaceta/66/2024/sep/20240924-I.html#Minuta1%20">24-Septiembre-2024</a></td>
<td class="Estilotabla">.</td><td class="Estilotabla">Estado Actual: <b>Aprobada</b> con fecha <a href="dictameneslxvi_ld.php?init=5">2-Octubre-2024</a>
Proceso legislativo: 1. Iniciativa del 20 de febrero de 2024. 2. Aprobado por 116 votos. 3.Pasa a la Cámara.</td></tr></table>"""


def test_minuta_se_lee_completa():
    f = sitl_minutas.leer_pagina(FILA_MINUTA.format(tipo="Minutas", turno="- Justicia - Salud Con Opinión de - Marina"))[0]
    assert (f["expediente"], f["tipo"], f["camara_origen"]) == ("1PO1/M001-1PO1-24", "minuta", "Senadores")
    assert f["comisiones"] == ["Justicia", "Salud"] and f["opinan"] == ["Marina"] and f["sinopsis"] == ""
    assert (f["fecha"], f["estatus"], f["estatus_fecha"]) == ("2024-09-24", "Aprobada", "2024-10-02")
    assert f["proceso"] == ["Iniciativa del 20 de febrero de 2024.", "Aprobado por 116 votos.", "Pasa a la Cámara."]
    assert f["gaceta_url"].endswith("20240924-I.html#Minuta1") and f["pdf_url"].endswith("M001-1PO1-24.pdf")


def test_minuta_devuelta_y_sin_comision():
    f = sitl_minutas.leer_pagina(FILA_MINUTA.format(tipo="Minutas devueltas", turno="- e"))[0]
    assert f["tipo"] == "devuelta" and f["comisiones"] == []


def test_minutas_no_pierden_filas():
    with pytest.raises(ErrorDescarga):
        sitl_minutas.leer_pagina("Proponente:" + FILA_MINUTA.format(tipo="Minutas", turno="- Salud"))


# --- Gaceta ----------------------------------------------------------------------------------
def test_indice_de_un_anexo_en_pdf():
    t = ("CONTENIDO\nIniciativas\nQue reforma la Ley Fe-\nderal del Trabajo, a cargo de la diputada Ana Paz, del Grupo\nParlamentario de More na\n"
         "Que expide la Ley\nDe Aguas, a cargo del diputado Luis Sol, del Grupo Parlamentario de Morena\n2\n63\nAnexo II-1-1\n")
    r = gaceta.leer_contenido(t)
    assert [x[0] for x in r] == ["#page=2", "#page=63"] and r[0][1].startswith("Que reforma la Ley Federal del Trabajo")
    assert "De Aguas" in r[1][1]
    assert gaceta.leer_contenido(t.replace("\n63", "")) == []       # falta una página: no se adivina


def test_solo_se_leen_los_anexos_de_ese_dia():
    t = '<a href="/Gaceta/66/2026/dic/20261210-II-1.html"><a href="/PDF/66/2026/dic/20261210-V.pdf"><a href="/PDF/66/2026/dic/20261209-II-1.pdf">'
    assert gaceta.anexos(t, "2026-12-10") == ["/Gaceta/66/2026/dic/20261210-II-1.html"]


def _ini(clave, titulo, autor, url="", fecha="2026-12-10"):
    return {"clave": clave, "titulo": titulo, "autor": autor, "gaceta_url": url, "fecha": fecha}


def test_union_con_la_gaceta_exige_titulo_y_autor():
    x = "Que reforma el artículo 96 de la Ley del Impuesto sobre la Renta, a cargo del diputado {}, del Grupo Parlamentario del PRI"
    anexo = {"clave": "/Gaceta/66/2026/dic/20261208-II-5.html", "fecha": "2026-12-08",
             "iniciativas": [["#Iniciativa1", x.format("Luis Sol Paz")], ["#Iniciativa2", x.format("Ana Mar Ríos")]]}
    t = "Proyecto de decreto que reforma el artículo 96 de la Ley del Impuesto sobre la Renta."
    une = lambda *r: cruces.gaceta_de_iniciativas(list(r), [anexo])
    assert une(_ini("a", t, "Mar Ríos Ana")) == {"a": "https://gaceta.diputados.gob.mx" + anexo["clave"] + "#Iniciativa2"}
    assert une(_ini("a", t, "Otra Persona Eva")) == {}
    assert une(_ini("a", "Proyecto de decreto que expide la Ley General de Aguas.", "Mar Ríos Ana")) == {}
    assert une(_ini("a", t, "Mar Ríos Ana"), _ini("b", t, "Mar Ríos Ana")) == {}                       # dos iguales: no se elige
    assert une(_ini("a", t, "Mar Ríos Ana", fecha="2025-01-10")) == {}
    ya = _ini("b", t, "Mar Ríos Ana", "https://gaceta.diputados.gob.mx" + anexo["clave"] + "#Iniciativa2")
    assert une(_ini("a", t, "Mar Ríos Ana"), ya) == {}                                               # el SITL ya se la dio a otra


# --- Títulos y nombres -----------------------------------------------------------------------
def test_titulo_no_inventa_verbos():
    f = publicar.titulo_descriptivo
    assert f("Proyecto de decreto por el que se declara el 2 de mayo Día Nacional de X.") == "Declara el 2 de mayo Día Nacional de X."
    assert f("Proyecto de decreto que declara Día Nacional de las Cocineras Tradicionales").startswith("Declara")
    assert f("Proyecto de decreto por el que se expiden la Ley A") == "Expiden la Ley A"
    assert f("Proyecto de decreto por el que se reforman y adicionan diversas disposiciones de la Ley A") == "Reforman y adicionan disposiciones de la Ley A"
    assert f("Proyecto de decreto que eforma el artículo 3") == "Reforma el artículo 3"


def test_nombre_natural_con_el_correo_oficial():
    g = [("Ruiz Massieu Salinas Claudia", "claudia.r@x"), ("Salinas Pérez Ana", "ana.s@x"), ("Rosete María", "maria.r@x"),
         ("Moreno Ramírez Claudia Lisbeth", "lisbeth.m@x"), ("Orozco Caballero María del Rosario", "maria.o@x"), ("Pérez Popoca María Fabiola Karina", "karina.p@x")]
    assert publicar.nombres_propios([{"nombre": n, "correo": c} for n, c in g]) == {
        "Ruiz Massieu Salinas Claudia": "Claudia Ruiz Massieu Salinas", "Rosete María": "María Rosete",
        "Orozco Caballero María del Rosario": "María del Rosario Orozco Caballero", "Pérez Popoca María Fabiola Karina": "María Fabiola Karina Pérez Popoca"}


def test_nombre_natural_con_particulas():
    f = publicar.con_particula
    assert f("Vargas del Villar Enrique") == "Enrique Vargas del Villar"
    assert f("Guzmán Avilés María del Rosario") == "María del Rosario Guzmán Avilés"
    assert publicar.nombres_propios([{"nombre": "Rementería Del Puerto Julen", "correo": "julen.r@x"}]) == {"Rementería Del Puerto Julen": "Julen Rementería Del Puerto"}
    assert not [n for n in publicar.nombres(Path("datos")).values() if n.split()[-1].lower() in publicar.PARTICULAS]
    assert f("De la Rosa García Juan Hugo") == "Juan Hugo De la Rosa García"
    # sin saber dónde acaban los apellidos, o si no es una persona, se deja como viene
    assert f("Montes de Oca López Juan") is None and f("Senadores Integrantes del PRI") is None and f("Congreso del Estado de Chihuahua") is None
    assert publicar.nombre_natural("Montes de Oca Juan") == "Montes de Oca Juan" and publicar.nombre_natural("Senadores Integrantes del PRI") == "Senadores Integrantes del PRI"
    assert publicar.nombre_natural("Anaya Cortés Ricardo") == "Ricardo Anaya Cortés"


# --- Leyes federales -----------------------------------------------------------------
def test_lee_leyes():
    l = {r["clave"]: r for r in ley.leer_pagina((MUESTRAS / "leyes.html").read_text(encoding="utf-8"))}
    c = l["cpeum"]
    assert (c["nombre"], c["publicada"], c["ultima_reforma"]) == ("Constitución Política de los Estados Unidos Mexicanos", "1917-02-05", "2026-10-07")
    assert c["pdf_url"] == "https://www.diputados.gob.mx/LeyesBiblio/pdf/CPEUM.pdf" and c["vigente"]
    assert l["lgamvlv"]["nombre"].endswith("Vida Libre de Violencias") and l["lgamvlv"]["antes"].endswith("Vida Libre de Violencia")
    assert l["lical"]["ultima_reforma"] == "" and l["lical"]["ultima_texto"] == "Sin reforma" and not l["lfc"]["vigente"]


@pytest.mark.parametrize("titulo, esperado", [
    ("que reforma el artículo 3 de la Ley General de Salud.", ["lgs"]),
    ("que expide la Ley General de Salud Mental", []),
    ("que expide la Ley General de Salud y Bienestar", []),
    ("que expide la Ley General de Salud y se abroga la anterior", ["lgs"]),
    ("que reforma la Ley de Planeación y Transición Energética", ["lpte"]),
    ("que reforma la Ley de Planeación y la Ley General de Salud, en materia de agua", ["lp", "lgs"]),
    ("que reforma la Ley de la Libre Violencia", ["lv"]),
    ("que reforma la Ley Reglamentaria del artículo 5o. de la Constitución Política", []),
    ("que declara el 3 de mayo Día Nacional del Agua", []),
])
def test_leyes_que_nombra_un_titulo(titulo, esperado):
    r = lambda k, n, antes="": {"clave": k, "nombre": n, "antes": antes, "publicada": "2000-01-01"}
    nombra = cruces.leyes_en_titulo([r("lp", "Ley de Planeación"), r("lpte", "Ley de Planeación y Transición Energética"), r("lgs", "Ley General de Salud"),
                                     r("lv", "Ley de la Libre Violencias", "Ley de la Libre Violencia"), r("cpeum", "Constitución Política")])
    assert nombra("Proyecto de decreto " + titulo) == esperado


# --- Textos completos ------------------------------------------------------------------------
from recolector.fuentes import gaceta_textos  # noqa: E402


def test_texto_html_se_corta_en_el_siguiente_asunto_y_no_en_las_notas():
    t = ('<a href="#Iniciativa1">índice</a><a name="Iniciativas"></a><hr><a name="Iniciativa1"></a><p>Que reforma\n X</p><p>Uno<a name="_ftn1"></a> sigue</p>'
         '<a name="Iniciativa2"></a><p>Otra</p><div class="BrincoS"></div><script>x</script>')
    r = gaceta_textos.leer_html(t, ["Iniciativa1", "Iniciativa2", "Iniciativa9"])
    assert r == {"Iniciativa1": {"texto": "Que reforma X\nUno sigue"}, "Iniciativa2": {"texto": "Otra"}}


def test_texto_pdf_llega_hasta_la_siguiente_y_cuenta_las_escaneadas():
    largo = "Texto de la iniciativa que se repite para llenar la página completa. " * 3
    r = gaceta_textos.leer_pdf(["CONTENIDO", "A " + largo, "", "B " + largo], ["page=2", "page=4"])
    assert r["page=2"]["texto"].startswith("A ") and "B Texto" not in r["page=2"]["texto"]
    assert (r["page=2"]["paginas"], r["page=2"]["sin_texto"]) == (2, 1) and r["page=4"]["sin_texto"] == 0


def test_textos_guardados_no_cambian_de_bytes(tmp_path):
    for _ in range(2):
        gaceta_textos.guardar_dia(tmp_path, "20261208", {"/b": "ñ", "/a#Iniciativa1": "uno"})
        b = gaceta_textos.ruta_dia(tmp_path, "20261208").read_bytes()
    gaceta_textos.guardar_dia(tmp_path, "20261208", gaceta_textos.leer_dia(tmp_path, "20261208"))
    assert gaceta_textos.ruta_dia(tmp_path, "20261208").read_bytes() == b


def test_solo_faltan_los_textos_que_no_se_han_leido():
    g = "https://gaceta.diputados.gob.mx/Gaceta/66/2026/dic/20261208-II-1.html"
    tengo = {g[len("https://gaceta.diputados.gob.mx"):]: {"textos": [{"ancla": "Iniciativa1"}]}}
    f = gaceta_textos.pendientes({"a": g + "#Iniciativa1", "b": g + "#Iniciativa2"}, tengo)
    assert f == {"20261208": {"/Gaceta/66/2026/dic/20261208-II-1.html": {"Iniciativa2"}}}


# --- Relacionadas por significado ----------------------------------------------
def test_significado_python_y_navegador_coinciden(tmp_path):
    """El sitio hace las mismas cuentas: si una palabra se corta distinto, no se encuentra."""
    import json
    import shutil
    import subprocess
    from recolector import significado as s
    if not shutil.which("node"):
        pytest.skip("sin node")
    regs = [{"clave": str(i), "titulo": t, "sinopsis": ""} for i, t in enumerate([
        "Declara el Día Nacional del Maíz", "Reforma el Código Civil Federal, en materia de pensión alimenticia a cargo de deudores",
        "Regula el arrendamiento de inmuebles y el incremento de rentas", "Prohíbe corridas de toros"])]
    b = s.armar(tmp_path, regs)
    assert b == s.armar(tmp_path, regs)
    (tmp_path / "i.bin").write_bytes(b)
    prueba = tmp_path / "p.js"
    prueba.write_text("""const fs=require('fs');global.window={};const d=process.argv[2]+'/';eval(fs.readFileSync(d+'buscar.js','utf8'));
const ab=f=>{const b=fs.readFileSync(f);return b.buffer.slice(b.byteOffset,b.byteOffset+b.length)}, S=window.SIGNIFICADO;
S.prepara(fs.readFileSync(d+'palabras.txt','utf8'),ab(d+'palabras.bin'),fs.readFileSync(d+'coloquial.txt','utf8'),ab(process.argv[3]));
console.log(JSON.stringify([S.total(),['mi ex no paga la pensión','renta cara','toros','qwrtz'].map(q=>S.busca(q)&&S.busca(q).orden[0])]))""")
    r = subprocess.run(["node", str(prueba), str(s.CARPETA), str(tmp_path / "i.bin")], capture_output=True, text=True, check=True)
    assert json.loads(r.stdout) == [4, [1, 2, 3, None]]


def test_diccionario_coloquial_bien_escrito():
    from recolector.significado import CARPETA
    for l in (CARPETA / "coloquial.txt").read_text(encoding="utf-8").splitlines():
        if l and l[0] != "#":
            izq, der = l.split(" = ")
            assert der.strip() and all(k.strip("* ") for g in izq.split("|") for k in g.split("+")), l


# --- Temas ----------------------------------------------------------------------
def test_temas_palabras_completas():
    """«Guardia Nacional» no es un «día nacional» ni «administrativa» trae el IVA."""
    from recolector.temas import clasifica
    assert clasifica("Reforma la Ley de la Guardia Nacional", "") == ["seguridad"]
    assert "impuestos" not in clasifica("Reforma la Ley Orgánica del Tribunal Federal de Justicia Administrativa", "")
    assert clasifica("Declara el 2 de febrero de cada año como el Día Nacional de los Humedales", "")[0] == "homenajes"
    assert clasifica("Reforma el artículo 4o. de la Constitución Política", "") == []


@pytest.mark.parametrize("termino,si,no", [
    ("escolar*", "planta escolarizada", "preescolar"), ("vivienda", "las viviendas", "viviendero"),
    ("derecho .. al agua", "derecho de las personas al agua", "derecho al trabajo")])
def test_temas_terminos(termino, si, no):
    from recolector.temas import busca
    assert busca([termino]).search(si) and not busca([termino]).search(no)


def test_temas_aciertan_en_lo_clasificado_a_mano():
    from recolector import temas
    regs = {k: r for r in almacen.leer(Path("datos/iniciativas.jsonl")) for k in (r["clave"], *r["claves_previas"])}
    claves = {t["clave"] for t in temas.reglas()}
    casos = [json.loads(l) for l in (MUESTRAS / "temas_a_mano.jsonl").read_text(encoding="utf-8").splitlines()]
    assert all(set(c["temas"]) <= claves | {"otro"} for c in casos)
    dados = [(c, temas.clasifica(regs[c["clave"]]["titulo"], regs[c["clave"]]["sinopsis"])) for c in casos if c["clave"] in regs]
    # las tandas 5 a 8 son solo de las que las reglas principales dejaban sin tema: ahí se clasifican menos
    for grupo, minimo in (([d for d in dados if d[0]["tanda"] < 5], .9), ([d for d in dados if d[0]["tanda"] >= 5], .6)):
        con = [(c, t) for c, t in grupo if t]
        assert len(con) >= len(grupo) * minimo
        assert sum(t[0] in c["temas"] for c, t in con) >= len(con) * .95


def test_temas_de_respaldo():
    """Solo entra si no hay otro tema, y una sola frase en el resumen no basta."""
    from recolector.temas import clasifica
    assert clasifica("Reforma la Ley de la Industria Eléctrica", "") == ["energia"]
    assert clasifica("Reforma el artículo 4o. de la Constitución", "Impulsar la competitividad y atender los desastres.") == []
    assert clasifica("Reforma el artículo 4o. de la Constitución", "Permitir la eutanasia y la muerte digna.") == ["salud"]
    assert clasifica("Reforma la Ley General de Salud", "Regular el arraigo y la amnistía.") == ["salud"]


def test_programas_sociales_acompana_sin_desplazar():
    from recolector.temas import clasifica
    assert clasifica("Reforma la Ley General de Desarrollo Social", "") == ["social"]
    assert set(clasifica("Reforma la Ley de Asistencia Social, en materia de deporte", "")) == {"cultura", "social"}


# --- Señales: enlaces a otro documento y textos que se vuelven a presentar -------------
def _caso(datos, iniciativas, textos):
    almacen.guardar(datos / "iniciativas.jsonl", iniciativas)
    por_dia = {}
    for u, t in textos.items():
        por_dia.setdefault(gaceta_textos.partes(u)[2], {})[u] = t
    for dia, t in por_dia.items():
        gaceta_textos.guardar_dia(datos, dia, t)


AGUA = "Establecer la medición obligatoria de pozos, acuíferos y concesiones para riego agrícola."
VEJEZ = "Garantizar pensiones, geriatría y cuidados para personas adultas mayores en hospitales públicos."


def _reg(clave, titulo, resumen, autor, dia, ancla, fecha=None):
    return {"clave": clave, "titulo": titulo, "sinopsis": resumen, "autor": autor, "origen": "PAN", "fecha": fecha or f"{dia[:4]}-{dia[4:6]}-{dia[6:]}",
            "gaceta_fecha": "", "gaceta_url": f"https://gaceta.diputados.gob.mx/Gaceta/66/{dia[:4]}/x/{dia}-II-2.html#{ancla}"}


def test_detecta_el_enlace_que_abre_otra_iniciativa(tmp_path):
    t1, t2 = "Proyecto de decreto que reforma la Ley de Aguas Nacionales, en materia de pozos agrícolas", "Proyecto de decreto que reforma la Ley General de Salud, en materia de geriatría"
    doc = lambda t, quien, r: (t + ", a cargo de la diputada " + quien + ". " + (r + " ") * 30)
    l = [_reg("a", t1, AGUA, "Sol Paz Ana", "20260203", "Iniciativa1"),             # el suyo
         _reg("b", t2, VEJEZ, "Mar Ríos Eva", "20260203", "Iniciativa1")]           # abre el de «a»
    _caso(tmp_path, l, {"/Gaceta/66/2026/x/20260203-II-2.html#Iniciativa1": doc(t1, "Ana Sol Paz", AGUA)})
    assert enlaces.ajenas(tmp_path) == {"b"}
    limpias = {r["clave"]: r for r in enlaces.sin_ajenas(tmp_path, l)}
    assert limpias["a"]["gaceta_url"] and limpias["b"]["gaceta_url"] == "" and limpias["b"]["gaceta_fecha"] == "2026-02-03"
    # Una corrección a mano manda sobre lo detectado
    (tmp_path / "correcciones.json").write_text('{"b": {"gaceta_url": "https://gaceta.diputados.gob.mx/x"}}', encoding="utf-8")
    assert {r["clave"]: r["gaceta_url"] for r in enlaces.sin_ajenas(tmp_path, l)}["b"].endswith("/x")
    # Y si se deja vacía, el enlace del SITL se quita y se busca el correcto
    (tmp_path / "correcciones.json").write_text('{"a": {"gaceta_url": ""}}', encoding="utf-8")
    assert enlaces.ajenas(tmp_path) == {"a", "b"}
    quitada = enlaces.sin_ajenas(tmp_path, l)[0]
    assert quitada["gaceta_url"] == "" and quitada["gaceta_fecha"] == "2026-02-03" and quitada["mal_enlace"]


def test_un_resumen_de_una_linea_no_descarta_el_enlace(tmp_path):
    t = "Proyecto de decreto que deroga diversas disposiciones de la Ley de Protección al Ahorro Bancario, para eliminación del FOBAPROA y en materia de finanzas"
    l = [_reg("a", t, "Erigir la eliminación del Fobaproa.", "Grupo Parlamentario PRI", "20241210", "Iniciativa1")]
    _caso(tmp_path, l, {"/Gaceta/66/2024/x/20241210-II-2.html#Iniciativa1": "Se derogan los transitorios quinto y sexto de la Ley de Protección al Ahorro Bancario, para eliminar el Fobaproa. " * 30})
    assert not enlaces.ajenas(tmp_path)


def test_un_documento_ilegible_o_corto_no_se_juzga(tmp_path):
    l = [_reg("b", "Proyecto de decreto que reforma la Ley General de Salud, en materia de geriatría", VEJEZ, "Mar Ríos Eva", "20260203", "Iniciativa1")]
    u = "/Gaceta/66/2026/x/20260203-II-2.html#Iniciativa1"
    _caso(tmp_path, l, {u: "Otra cosa muy corta."})
    assert not enlaces.ajenas(tmp_path)
    gaceta_textos.guardar_dia(tmp_path, "20260203", {u: "xqtr wprlk zzgth " * 300})
    enlaces._ajenas.cache_clear()
    assert not enlaces.ajenas(tmp_path)


def test_presentada_otra_vez(tmp_path):
    t = "Proyecto de decreto que reforma la Ley de Aguas Nacionales, en materia de pozos agrícolas"
    texto = t + " " + " ".join(f"palabra{i} {AGUA}" for i in range(60))
    l = [_reg("a", t, AGUA, "Sol Paz Ana", "20250204", "Iniciativa1"), _reg("a2", t, AGUA, "Sol Paz Ana", "20250204", "Iniciativa2"),
         _reg("b", t, AGUA, "Sol Paz Ana", "20250909", "Iniciativa1"), _reg("c", t, AGUA, "Sol Paz Ana", "20260203", "Iniciativa1"),
         _reg("d", t, AGUA, "Mar Ríos Eva", "20260203", "Iniciativa2"), _reg("e", t, AGUA, "Sol Paz Ana", "20260301", "Iniciativa1")]
    dd = {"/Gaceta/66/%s/x/%s-II-2.html#%s" % (d[:4], d, a): texto for d, a in
          (("20250204", "Iniciativa1"), ("20250204", "Iniciativa2"), ("20250909", "Iniciativa1"), ("20260203", "Iniciativa1"), ("20260203", "Iniciativa2"))}
    dd["/Gaceta/66/2026/x/20260301-II-2.html#Iniciativa1"] = t + " " + " ".join(f"distinta{i} {VEJEZ}" for i in range(60))
    _caso(tmp_path, l, dd)
    m = repetidas.anteriores(tmp_path)
    assert m == {"b": "a2", "c": "b"}        # ni las del mismo día, ni las de otra persona, ni un texto distinto


# --- Páginas escaneadas -------------------------------------------------------------------
def _tsv(*parrafos, conf=95):
    filas = ["\t".join(["5", "1", str(b), "1", "1", str(i), "0", "0", "9", "9", str(conf), w]) for b, p in enumerate(parrafos, 1) for i, w in enumerate(p.split(), 1)]
    return "\n".join(["level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext", *filas])


def test_texto_de_una_imagen_por_parrafos_y_sin_guiones_de_corte():
    t = "Que reforma la Ley de Aguas Nacio- nales en materia de concesiones para uso agrícola y pecuario en zonas de veda"
    assert gaceta_textos.texto_tsv(_tsv(t, "Segundo párrafo")).split("\n\n") == [t.replace("Nacio- nales", "Nacionales"), "Segundo párrafo"]
    assert gaceta_textos.texto_tsv(_tsv(t, conf=40)) == ""            # firmas y sellos
    assert gaceta_textos.texto_tsv(_tsv("Rúbrica")) == "" and gaceta_textos.texto_tsv("") == ""


def test_pdf_escaneado_usa_lo_leido_y_lo_cuenta():
    largo = "Texto de la iniciativa que se repite para llenar la página completa. " * 3
    r = gaceta_textos.leer_pdf(["CONTENIDO", "", "", "B " + largo], ["page=2", "page=4"], {2: "A " + largo})
    assert r["page=2"]["texto"].startswith("A ") and (r["page=2"]["escaneadas"], r["page=2"]["sin_texto"]) == (1, 1)
    assert r["page=4"]["escaneadas"] == 0


def test_lo_escaneado_se_intenta_leer_una_sola_vez():
    ruta = "/PDF/66/2026/dic/20261208-II-1-5.pdf"
    dirs = {"a": "https://gaceta.diputados.gob.mx" + ruta + "#page=2"}
    ficha = {"ancla": "page=2", "letras": 0, "paginas": 9, "sin_texto": 9}
    assert gaceta_textos.pendientes(dirs, {ruta: {"textos": [ficha]}}) == {}
    assert gaceta_textos.pendientes(dirs, {ruta: {"textos": [ficha]}}, imagenes=True) == {"20261208": {ruta: {"page=2"}}}
    assert gaceta_textos.pendientes(dirs, {ruta: {"textos": [{**ficha, "escaneadas": 0}]}}, imagenes=True) == {}


def test_partir_conserva_lo_que_main_cambio_despues(tmp_path):
    def git(*a):
        return subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@x", *a], cwd=tmp_path, check=True, capture_output=True, text=True).stdout
    def pon(**f):
        for n, t in f.items():
            (tmp_path / "datos" / n).write_text(t)
        git("add", "-A"), git("commit", "-qm", "x")
    (tmp_path / "datos").mkdir()
    git("init", "-qb", "main")
    pon(a="1", b="1", c="1")
    git("checkout", "-qb", "diaria")
    pon(a="diaria", b="diaria", nuevo="diaria")
    git("checkout", "-q", "main")
    pon(b="main", c="main")
    subprocess.run(["bash", str(Path(publicar.__file__).parent / "partir.sh"), "diaria"], cwd=tmp_path, check=True)
    assert {p.name: p.read_text() for p in (tmp_path / "datos").iterdir()} == {"a": "diaria", "b": "main", "c": "main", "nuevo": "diaria"}


def test_presentada_otra_vez_aguanta_errores_de_lectura(tmp_path):
    t = "Proyecto de decreto que reforma la Ley de Aguas Nacionales, en materia de pozos agrícolas"
    palabras = (t + " " + " ".join(f"palabra{i}" for i in range(600))).split()
    malo = " ".join("xx" if i % 50 == 7 else w for i, w in enumerate(palabras))         # 2 % mal leídas
    l = [_reg("a", t, AGUA, "Sol Paz Ana", "20250204", "Iniciativa1"), _reg("b", t, AGUA, "Sol Paz Ana", "20250909", "Iniciativa1")]
    u = "/Gaceta/66/2025/x/20250909-II-2.html"
    _caso(tmp_path, l, {"/Gaceta/66/2025/x/20250204-II-2.html#Iniciativa1": " ".join(palabras), u + "#Iniciativa1": malo})
    assert repetidas.anteriores(tmp_path) == {}
    almacen.guardar(tmp_path / "textos.jsonl", [{"clave": u, "dia": "20250909", "textos": [{"ancla": "Iniciativa1", "letras": 9, "escaneadas": 3}]}])
    assert repetidas.anteriores(tmp_path) == {"b": "a"}


# --- Avisos en RSS ----------------------------------------------------------------------
def _fila(**x):
    return {"n": "1PO1/0001-1PO1-24.pdf", "td": "Reforma la Ley <A> & B", "a": "Paz Sol Ana Luz", "p": "PAN", "or": "", "c": "Salud", "s": "Pendiente", "sf": "", "f": "2026-01-10", "m": [], **x}


def test_aviso_de_una_iniciativa_nueva_y_resuelta():
    r = {"clave": "1PO1/0001-1PO1-24", "claves_previas": ["SP-1"]}
    uno = avisos.de_iniciativa(_fila(), r, {}, lambda n: "Ana Luz Paz Sol", "https://x/")
    assert [(a["id"], a["f"]) for a in uno] == [("SP-1#presentada", "2026-01-10")] and "por Ana Luz Paz Sol (PAN). Comisión: Salud." in uno[0]["d"]
    # El SITL lo registró tarde: llega con el día en que se vio y dice la fecha oficial
    dos = avisos.de_iniciativa(_fila(s="Aprobada", sf="2026-02-01"), r, {("1PO1/0001-1PO1-24", "Aprobada"): "2026-03-05"}, str, "https://x/")
    assert dos[0]["id"] == uno[0]["id"] and dos[1]["f"] == "2026-03-05" and dos[1]["d"].startswith("Aprobada el 01/02/2026")


def test_votos_del_dia_en_un_solo_aviso():
    votos = {k: {"f": f, "a": "Asunto " + k, "e": ""} for k, f in (("3", "2026-02-02"), ("2", "2026-02-01"), ("1", "2026-02-01"))}
    a = avisos.de_votos({"id": "7", "v": "FNN"}, ["3", "2", "1"], votos, "u")
    assert [x["t"] for x in a] == ["Votaciones del 02/02/2026: 1 a favor", "Votaciones del 01/02/2026: 2 ausencias"]
    assert avisos.de_votos({"id": "7", "v": "..."}, ["3", "2", "1"], votos, "u") == []


def test_rss_valido_y_sin_perder_un_dia_cargado():
    import xml.etree.ElementTree as ET
    l = [avisos._aviso(f"a{i}", "2026-03-01", "", "Nueva: <A> & B\x07", "x", "u") for i in range(90)] + [avisos._aviso("viejo", "2025-01-01", "", "t", "d", "u")]
    q = avisos.recientes(l)
    assert len(q) == 90 and len(avisos.recientes(l[-1:])) == 1
    x = ET.fromstring(avisos.rss("T & Z", "d", "p", "r", q).encode())
    assert x.find("channel/item/title").text == "Nueva: <A> & B" and x.find("channel/item/pubDate").text == "Sun, 01 Mar 2026 18:00:00 +0000"


# --- Cuándo la actualización diaria se fusiona sola -------------------------------------
def test_un_dia_raro_espera_revision():
    bien, r = [{"fuente": "iniciativas", "resultado": "ok"}], lambda i, **x: {"clave": str(i), "claves_previas": [], "titulo": "T", "estatus": "Pendiente", **x}
    base = [r(i) for i in range(1000)]
    m = lambda ahora, estado=bien, **v: propuesta.motivos(base, ahora, "2027-01-01", estado, **v)
    assert m(base) == [] and m(base + [r(i) for i in range(1000, 1500)]) == [] and m(base[5:]) == []
    assert "falló" in m(base, [{"fuente": "leyes", "resultado": "error"}])[0]
    assert "ya no aparecen" in m(base[6:])[0]
    assert "800 iniciativas nuevas" in m(base + [r(i) for i in range(1000, 1800)])[0]
    assert "resueltas de golpe" in m([r(i, estatus="Desechada") if i < 400 else x for i, x in enumerate(base)])[0]
    assert "«título»" in m([r(i, titulo="t") if i < 201 else x for i, x in enumerate(base)])[0]
    resueltas = [r(i, estatus="Aprobada") for i in range(1000)]
    assert "cambiaron de resultado" in propuesta.motivos(resueltas, [r(i) if i < 6 else x for i, x in enumerate(resueltas)], "2027-01-01", bien)[0]
    v = lambda *t: {"v": [{"id": str(i), "t": x} for i, x in enumerate(t)]}
    assert "perdieron 1" in m(base, votos=v([1]), votos_antes=v([1], [2]))[0]


def test_una_fuente_caida_se_explica_en_el_pull_request(tmp_path):
    datos, sitio = sitio_de_prueba(tmp_path, filas()[:-1])
    almacen.guardar(datos / "iniciativas.jsonl", filas())
    almacen.guardar(datos / "estado.jsonl", [{"fuente": "iniciativas", "resultado": "ok", "ultima_buena": HOY}, {"fuente": "leyes", "resultado": "error", "motivo": "x"}])
    _, cuerpo, alto = propuesta.preparar(datos, sitio, filas()[:-1])
    assert len(alto) == 1 and cuerpo.startswith("## Espera tu revisión") and "leyes" in cuerpo[:200]


def test_prueba_del_sitio_no_confunde_el_codigo_con_lo_que_se_lee():
    from recolector import prueba_sitio
    assert prueba_sitio.texto("<script>var a='Cómo ha votado'</script><p>Hola\n <b>a &amp; b</b></p>").split() == ["Hola", "a", "&", "b"]


# ---------- Estado de los datos ----------

def salud_de(tmp_path, estado, sesion="2026-04-29", voto="2026-12-10"):
    from recolector import salud
    almacen.guardar(tmp_path / "estado.jsonl", estado)
    almacen.guardar(tmp_path / "sesiones.jsonl", [{"clave": "1", "fecha": sesion}])
    almacen.guardar(tmp_path / "votaciones.jsonl", [{"clave": "9", "fecha": voto}, {"clave": "10", "fecha": "2031-01-01"}])
    v = {"v": [{"id": "9", "f": voto, "d": -1}]}
    x = salud.armar(tmp_path, [{"u": "", "ga": ""}, {"u": "x", "gm": 1}], v, {"v": []})
    return {g["k"]: g for g in x["g"]}, x["x"]


def test_salud_usa_la_consulta_buena_mas_vieja_y_dice_si_fallo(tmp_path):
    g, falta = salud_de(tmp_path, [{"fuente": "votaciones", "resultado": "ok", "ultima_buena": "2026-12-20T05:00:00-06:00"},
                                   {"fuente": "votos", "resultado": "error", "ultima_buena": "2026-12-18T05:00:00-06:00"}])
    assert (g["votaciones"]["c"], g["votaciones"]["r"], g["votaciones"]["d"]) == ("2026-12-18", "falla", "2026-12-10")      # la de 2031 no cuenta
    assert (g["iniciativas"]["c"], g["iniciativas"]["r"]) == ("", "falla")
    assert falta == [[1, 2, "documento"], [1, 2, "enlace"], [1, 1, "dictamen"], [1, 1, "voto"], [0, 0, "movimiento"]]


def test_salud_marca_atrasada_la_asistencia_solo_si_hay_votaciones_despues(tmp_path):
    e = [{"fuente": f, "resultado": "ok", "ultima_buena": "2026-12-20T05:00:00-06:00"} for f in ("sesiones", "asistencias")]
    assert salud_de(tmp_path, e)[0]["asistencia"]["a"] == 1
    assert "a" not in salud_de(tmp_path, e, sesion="2026-12-01")[0]["asistencia"]


def test_la_sola_fecha_de_consulta_no_cambia_el_sitio(tmp_path):
    from recolector.propuesta import cambiaria
    a, b, c = (json.dumps({"g": [{"k": "x", "c": f, "r": "ok", "d": d}]}, separators=(",", ":")) for f, d in (("1", "7"), ("2", "7"), ("1", "8")))
    (tmp_path / "salud.json").write_text(a)
    assert not cambiaria(tmp_path, {"salud.json": b}) and cambiaria(tmp_path, {"salud.json": c})


# ---------- Noticias ----------

def canal(*notas):
    items = "".join(f"<item><title>{t}</title><link>{u}</link><description>.</description><content:encoded>&lt;![CDATA[ &lt;p&gt;{x}&lt;/p&gt; ]]&gt;</content:encoded>"
                    f"<pubDate>{f}</pubDate></item>" for t, u, x, f in notas)
    return f'<?xml version="1.0" encoding="UTF-8"?><rss xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel>{items}</channel></rss>'


class ClienteDeCanales:
    def __init__(self, *textos):
        self.textos = list(textos)

    def pedir(self, *a, **k):
        from types import SimpleNamespace
        return SimpleNamespace(texto=self.textos.pop(0))


def test_noticias_suma_a_las_de_antes_y_no_guarda_el_texto():
    from recolector.fuentes import noticias_expansion as noti
    s, f = noti.SITIO, "Thu, 08 Oct 2026 01:04:41 GMT"      # en el centro de México todavía era 7
    congreso = canal(("Avalan &amp;quot;ley&amp;quot;", s + "congreso/a", "La aprobaron con &lt;b&gt;324&lt;/b&gt; votos a favor y 107 en contra", f))
    general = canal(("Otra", s + "mexico/b", "Sin cifras", f), ("Cita", s + "mexico/c", "con 324 votos", f), ("Ajena", "https://otro.mx/x", "con 324 votos", f))
    r = {n["clave"][len(s):]: n for n in noti.bajar(ClienteDeCanales(congreso, general), [{"clave": s + "congreso/vieja", "fecha": "2026-09-01"}])}
    assert set(r) == {"congreso/vieja", "congreso/a", "mexico/c"}
    a = r["congreso/a"]
    assert (a["titulo"], a["fecha"], a["favor"], a["numeros"], a["congreso"]) == ('Avalan "ley"', "2026-10-07", [324], [107, 324], True)
    assert set(a) == {"clave", "titulo", "medio", "fecha", "congreso", "favor", "numeros"}


@pytest.mark.parametrize("fecha, favor, numeros, liga", [
    ("2026-10-07", [324], [107, 324], True), ("2026-10-10", [324], [107, 324], True), ("2026-10-11", [324], [107, 324], False),
    ("2026-10-06", [324], [107, 324], False), ("2026-10-07", [324], [324], False), ("2026-10-07", [], [107, 324], False)])
def test_nota_ligada_solo_si_cita_los_dos_resultados_en_esos_dias(fecha, favor, numeros, liga):
    from recolector import noticias
    assert noticias.cita({"fecha": fecha, "favor": favor, "numeros": numeros}, {"f": "2026-10-07", "t": [324, 107, 1, 0, 68, 500]}) is liga


def test_si_fallan_las_noticias_lo_oficial_sigue(tmp_path, monkeypatch):
    from recolector import __main__ as m
    monkeypatch.setattr(m, "correr", lambda modulo, *a: {"fuente": modulo.NOMBRE, "resultado": "error", "motivo": "x"})
    assert m.main(["noticias", "--datos", str(tmp_path), "--cruda", str(tmp_path)]) == 0
    assert m.main(["leyes", "--datos", str(tmp_path), "--cruda", str(tmp_path)]) == 1
    assert propuesta.motivos([], [], "2026-10-07", [{"fuente": "noticias", "resultado": "error"}]) == []
    assert len(propuesta.motivos([], [], "2026-10-07", [{"fuente": "leyes", "resultado": "error"}])) == 1


# --- Qué cambió entre dos versiones ------------------------------------------------------------
BASE = ["Único. Se reforma el artículo 4o. de la Ley X, para quedar como sigue:", "Artículo 4o. ...", "I. a VI. ...",
        "Se impondrá una pena de quince a treinta años de prisión a quien cometa el delito.", "La autoridad podrá intervenir cuando lo solicite la víctima."]


def test_comparar_deja_fuera_motivos_transitorios_y_notas():
    t = "\n".join(["Exposición de Motivos", "Primero. La ley necesita cambios.", "Decreto por el que se reforma la Ley X", *BASE, "Transitorios",
                   "Único. El presente decreto entrará en vigor mañana.", "Notas", "1 https://ejemplo.mx"])
    assert comparar.propuesto(t) == BASE
    assert comparar.propuesto("Un texto cualquiera\nque no propone nada") is None


def test_comparar_ignora_la_forma():
    otra = ["Artículo Único.- Se reforma el artículo 4 de la ley X para quedar como sigue:", "Artículo 4. …", "I. al VI. ...", *BASE[3:]]
    assert comparar.comparar(BASE, otra)[0] == 0
    assert comparar.comparar(["I. Recibir información;", "II. Acceder a la salud;"], ["1. Recibir información;", "b) Acceder a la salud;"])[0] == 0


def test_comparar_marca_lo_que_cambia():
    n, filas = comparar.comparar(BASE, [*BASE[:4], "La autoridad deberá intervenir cuando lo solicite la víctima."])
    assert n == 2 and filas == [2, [["La autoridad", "podrá", "intervenir cuando lo solicite la víctima."], ["La autoridad", "deberá", "intervenir cuando lo solicite la víctima."]]]
    assert comparar.comparar(BASE, BASE[:4])[1][-1][1] == 0          # ya no está


def test_comparar_no_llama_quitado_a_lo_que_sigue_en_el_texto():
    """Pasó con una pena de prisión: venía dos veces, quitaron la repetida y parecía que la eliminaban."""
    assert comparar.comparar([*BASE, BASE[3]], BASE)[0] == 0
    # un párrafo partido en dos tampoco cambió
    assert comparar.comparar([*BASE[:3], BASE[3] + " " + BASE[4]], BASE)[0] == 0


# --- Reporte semanal ---------------------------------------------------------------------------
def sitio_reporte(ruta):
    """Lo mínimo que lee el reporte: tres iniciativas de salud (dos en la semana), una votación y una comisión."""
    def f(k, fecha, p, s="Pendiente", sf="", a="Pérez Luna Ana"):
        return {"k": k, "n": "", "td": "Reforma la Ley General de Salud, en materia de cáncer", "t": "Reforma la Ley General de Salud", "a": a, "p": p, "or": "",
                "c": "Salud", "s": s, "sf": sf, "f": fecha, "m": ["salud"], "ga": ""}
    filas = [f("A", "2026-12-08", "PT"), f("B", "2026-12-13", "PAN", a="Vargas del Villar Enrique"), f("C", "2026-12-01", "PRI", "Aprobada", "2026-12-10"), f("D", "2026-12-14", "PT")]
    v = {"id": "9", "f": "2026-12-10", "a": "Ley General de Salud", "e": "En lo general y en lo particular", "d": -1, "t": [3, 2, 0, 0, 1, 6],
         "g": {"PT": [3, 0, 0, 0, 0, 3], "PAN": [0, 2, 0, 0, 1, 3]}}
    (ruta / "datos.js").write_text('window.DATOS_INFO={"corte":"2026-12-25"};\nwindow.NOMBRES={};\nwindow.DATOS=' + json.dumps(filas) + ";", encoding="utf-8")
    (ruta / "votaciones.js").write_text("window.VOTACIONES=" + json.dumps({"v": [v], "d": []}) + ";", encoding="utf-8")
    (ruta / "minutas.json").write_text("[]", encoding="utf-8")
    (ruta / "diputados.json").write_text(json.dumps({"c": [{"n": "Salud"}], "p": [{"n": "Ruiz Mora Luz", "g": "PT", "k": [[0, "P"]]}]}), encoding="utf-8")
    e = {"tema": "salud", "semana": "2026-12-07", "titular": "Titular", "entrada": "Entrada.", "votacion": "9", "recorrido": [], "claves": [{"titulo": "Uno", "texto": "Dos."}],
         "sectores": ["Hospitales"], "asuntos": [{"nombre": "Cáncer", "palabras": ["cáncer"]}], "destacadas": [{"clave": "B", "titulo": "Cáncer <b>", "propone": "Algo.", "toca": [0]}],
         "vigilar": [{"cuando": "Pronto", "que": "Algo", "texto": "Más."}], "fuentes": []}
    return reporte.Datos(ruta, "salud", "2026-12-07"), e


def test_reporte_cuenta_solo_la_semana(tmp_path):
    d, e = sitio_reporte(tmp_path)
    assert [f["k"] for f in d.nuevas] == ["A", "B"] and [f["k"] for f in d.resueltas] == ["C"]
    assert d.semanas[-2:] == [("2026-11-30", 1), ("2026-12-07", 2)]         # la siguiente semana no se cuela
    assert [v["id"] for v in d.votadas] == ["9"] and reporte.cuenta_asuntos(d, e) == [("Cáncer", 2)]
    with pytest.raises(SystemExit, match="2026-12-07"):
        reporte.Datos(tmp_path, "salud", "2026-12-09")


def test_reporte_no_se_imprime_a_medias(tmp_path):
    d, e = sitio_reporte(tmp_path)
    assert reporte.revisa(e, d) == []
    assert "sin escribir" in reporte.revisa(reporte.borrador(d) | {"destacadas": e["destacadas"]}, d)[0]
    assert "no es una iniciativa nueva" in reporte.revisa(e | {"destacadas": [{**e["destacadas"][0], "clave": "D"}]}, d)[0]
    assert "sector" in reporte.revisa(e | {"destacadas": [{**e["destacadas"][0], "toca": [1]}]}, d)[0]


def test_reporte_dibuja_cada_dato(tmp_path):
    d, e = sitio_reporte(tmp_path)
    for n in (1, 6, 128, 500):
        assert len(reporte.asientos(n)) == n
    h = reporte.hemiciclo(d.votos["9"])
    assert (h.count('r="6.4"'), h.count('r="5.2"'), h.count('r="2.3"')) == (3, 2, 1)
    (tmp_path / "fuentes").mkdir()
    x = reporte.html(e, d)
    assert "Cáncer &lt;b&gt;" in x and "Vargas del Villar Enrique" in x and "Preside Luz Ruiz Mora" in x and "se resolvió una del tema: 1 aprobada" in x
    assert 'class="cal"' not in x
    cal = reporte.html(e | {"calendario": {"titulo": "Horas", "texto": "Por año", "partes": ["Normal", "Extra"], "filas": [["2027", 46, 9], ["2030", 40, 12]]}}, d)
    assert "width:83.64%" in cal and ">12</i>" in cal and cal.count("<li><span>20") == 2
    sin = reporte.html(e | {"votacion": None, "icono": "camion"}, d)
    assert 'class="picto"' in sin and 'class="picto"' not in x
    p = reporte.pictograma(27, 9, "camion")
    assert (p.count("<g transform"), p.count('fill="#fff"') // 2) == (27, 9)
    g = reporte.guion(e, d)
    assert "3 votos a favor y 2 en contra. A favor votó la mayoría del Partido del Trabajo. En contra, la del PAN." in g
    d.por_clave["B"].update(p="", **{"or": "Senadores"})
    assert "Vargas del Villar, del Senado." in reporte.guion(e, d).replace("Vargas del Villar Enrique", "Vargas del Villar")


def test_reporte_dice_si_salio_antes_en_la_gaceta(tmp_path):
    d, e = sitio_reporte(tmp_path)
    (tmp_path / "fuentes").mkdir()
    assert d.antes() == (0, "") and "Gaceta: " not in reporte.html(e, d) and "salido antes" not in reporte.guion(e, d)
    d.por_clave["B"]["ga"] = "https://gaceta.diputados.gob.mx/PDF/66/2026/sep/20260922-II-1-3.pdf#page=2"
    d.por_clave["A"]["ga"] = "https://gaceta.diputados.gob.mx/Gaceta/66/2026/dic/20261208-II-1.html#Iniciativa7"
    x = reporte.html(e, d)
    assert d.antes() == (1, "2026-09-22") and "Gaceta: 22 sep 2026" in x and "Una ya había salido en la Gaceta, el 22 de septiembre." in x
    assert "la Cámara registró 2 iniciativas de salud. Una ya había salido antes en la Gaceta." in reporte.guion(e, d)


def test_voz_dice_las_cifras():
    for t, r in {"hubo 318 votos a favor y 21 en contra": "hubo trescientos dieciocho votos a favor y veintiuno en contra", "201 iniciativas": "doscientas una iniciativas",
                 "de 250 a 5,000 UMA": "de doscientas cincuenta umas, hasta cinco mil umas", "$1.38 por litro": "un peso con treinta y ocho centavos por litro",
                 "de 0% a 100%": "de cero por ciento a cien por ciento", "31 días de 2026": "treinta y un días de dos mil veintiséis", "el 1 de enero": "el primero de enero", "en Rastro eme equis punto com": "en Rastro emeequis punto com"}.items():
        assert voz.hablado(t) == r
    assert all(v.exists() for v in voz.VOCES)


def test_reporte_fechas():
    assert reporte.rango("2026-12-07", "2026-12-13") == "7 al 13 de diciembre de 2026"
    assert reporte.rango("2026-12-28", "2027-01-03") == "28 de diciembre de 2026 al 3 de enero de 2027"


# --- Avisos para clientes -------------------------------------------------------------
def sitio_clientes(ruta, corte="2026-12-11", b="Pendiente", dof="", kp=None):
    def f(k, s, sf, m):
        return {"k": k, "n": "", "td": f"Reforma <{k}>", "t": "Reforma la Ley General de Salud", "a": "Pérez Luna Ana", "p": "PT", "or": "", "c": "", "s": s, "sf": sf, "f": "2026-10-01", "m": m, "ga": ""}
    filas = [f("A", "Aprobada", "2026-12-10", ["salud"]), {**f("NUEVA" if kp else "B", b, "2026-12-11" if b != "Pendiente" else "", ["salud"]), **({"kp": kp} if kp else {})}, f("C", "Desechada", "2025-02-01", ["agua"])]
    v = [{"id": i, "f": "2026-12-10", "a": "Decreto de cáncer", "e": e, "d": 0, "t": [3, 2, 1, 0, 1, 7], "g": {}} for i, e in (("9", "En lo general"), ("10", "En lo particular"))]
    escribe = lambda n, t: (ruta / n).write_text(t, encoding="utf-8")
    escribe("datos.js", f'window.DATOS_INFO={{"corte":"{corte}"}};\nwindow.NOMBRES={{}};\nwindow.DATOS=' + json.dumps(filas) + ";")
    escribe("votaciones.js", "window.VOTACIONES=" + json.dumps({"v": v, "d": [{"t": "Decreto de cáncer", "s": "Aprobado", "f": "2026-12-10", "sf": "", "df": dof, "du": "https://dof", "g": "g1", "i": ["A"]}]}) + ";")
    escribe("minutas.json", "[]")
    escribe("leyes.json", json.dumps([{"k": "lgs", "n": "Ley General de Salud", "p": "1984-02-07", "i": ["A"]}]))
    return clientes.Datos(ruta)


def lista_cliente(ruta, **c):
    (ruta / "clientes").mkdir(exist_ok=True)
    (ruta / "clientes" / "x.json").write_text(json.dumps({"cliente": "Equis", "temas": [], "leyes": [], "iniciativas": [], **c}), encoding="utf-8")
    return ruta / "clientes"


def mensajes(c):
    return sorted(r.name for r in (c / "mensajes").glob("*.txt")) if (c / "mensajes").exists() else []


def test_clientes_avisa_una_vez_y_solo_lo_nuevo(tmp_path):
    c = lista_cliente(tmp_path, temas=["salud"])
    d = sitio_clientes(tmp_path)
    assert "primera revisión" in clientes.revisar(d, c)[0][0] and mensajes(c) == []           # lo que ya había no se avisa
    assert clientes.revisar(d, c) == (["x: sin novedades."], 0)
    d = sitio_clientes(tmp_path, "2026-12-12", "Desechada", "2026-12-12")
    assert clientes.revisar(d, c)[0][0].startswith("x: 1 publicación en el Diario Oficial y 1 iniciativa desechada de su lista.")
    t = (c / "mensajes" / "x_2026-12-12.txt").read_text(encoding="utf-8")
    assert "Reforma <B>" in t and "Ana Pérez Luna" not in t.split("DESECHADAS")[0] and "<A>" not in t
    assert clientes.revisar(d, c)[0] == ["x: sin novedades."] and len(mensajes(c)) == 1
    # recibió expediente y cambió de clave: es el mismo aviso
    assert clientes.revisar(sitio_clientes(tmp_path, "2026-12-13", "Desechada", "2026-12-12", kp=["B"]), c)[0] == ["x: sin novedades."]


def test_clientes_agregar_a_la_lista_no_trae_lo_viejo(tmp_path):
    c = lista_cliente(tmp_path, iniciativas=["B"])
    clientes.revisar(sitio_clientes(tmp_path), c)
    lista_cliente(tmp_path, iniciativas=["B"], temas=["agua", "salud"])
    dicho, mal = clientes.revisar(sitio_clientes(tmp_path, b="Retirada"), c)
    assert "se agregaron 2" in dicho[0] and "1 iniciativa retirada de su lista" in dicho[1] and not mal


def test_clientes_junta_las_votaciones_del_mismo_asunto(tmp_path):
    c = lista_cliente(tmp_path, leyes=["lgs"])
    d = sitio_clientes(tmp_path)
    assert "1 asunto votado y 1 iniciativa aprobada" in clientes.revisar(d, c, "2026-12-01")[0][0]
    clientes.revisar(d, c, "2026-12-01")
    assert mensajes(c) == ["x_ensayo_2026-12-11-2.txt", "x_ensayo_2026-12-11.txt"] and not (c / "x.vistos.json").exists()      # un ensayo no toca la memoria
    h = (c / "mensajes" / "x_ensayo_2026-12-11.html").read_text(encoding="utf-8")
    assert h.count("3 a favor, 2 en contra, 1 abstención y 1 sin votar") == 2 and h.count("Decreto de cáncer") == 1
    assert "Con este dictamen se resolvió una iniciativa" in h and "Reforma &lt;A&gt;" in h and "<A>" not in h


def test_clientes_un_error_no_pasa_en_silencio(tmp_path):
    c = lista_cliente(tmp_path, leyes=["lgz"])
    (c / "b.json").write_text(json.dumps({"cliente": "B", "temas": ["salud"]}), encoding="utf-8")
    dicho, mal = clientes.revisar(sitio_clientes(tmp_path), c)
    assert mal == 1 and "b: primera revisión" in dicho[0] and "NO SE REVISÓ: no existe «lgz» en leyes; ¿lgs?" in dicho[1]
    (c / "b.vistos.json").write_text("{", encoding="utf-8")
    assert "b: NO SE REVISÓ" in clientes.revisar(sitio_clientes(tmp_path), c)[0][0] and mensajes(c) == []
    assert "clientes/" in Path(".gitignore").read_text(encoding="utf-8").splitlines()         # las listas nunca van al repositorio


# ---- Qué pasó con cada dictamen después de votarse ----
from recolector import destino
from recolector.fuentes import decretos as dec


def _dic(proceso, **mas):
    return {"titulo": "Decreto por el que se reforma la Ley de Aguas", "estado": "Aprobado", "fecha": "2026-03-04", "senado_fecha": None,
            "dof_fecha": None, "dof_url": "", "proceso": proceso, **mas}


@pytest.mark.parametrize("texto, k, f, c", [
    ("4. Pasa a la Cámara de Senadores para sus efectos. 5. Miniuta recibida en la Cámara de Senadores el 10 de marzo de 2026, se turnó a las Comisiones Unidas de de Salud y de Estudios Legislativos, Segunda.", "senado", "2026-03-10", "Comisiones Unidas de Salud y de Estudios Legislativos, Segunda"),
    ("5. Minuta recibida en la Cámara de Senadores el 18 de marzo de 2026. 6. Se turnó a las comisiones unidas de Para la Igualdad de Género y de Justicia.", "senado", "2026-03-18", "Comisiones unidas Para la Igualdad de Género y de Justicia"),
    ("4. Pasa a la Cámara de Senadores para sus efectos constitucionales.", "camino", "", ""),
    ("8. Pasa al Ejecutivo Federal para sus efectos constitucionales.", "ejecutivo", "", ""),
    ("5. Minuta recibida en la Cámara de Senadores el 10 de marzo de 2026. 8. Se devuelve a la Cámara de Diputados para los efectos de la fracción E).", "vuelve", "", ""),
    ("8. Pasa al Ejecutivo Federal. 9. Publicación en el Diario Oficial de la Fedración, 13 de noviembre de 2026", "dof", "2026-11-13", ""),
    ("Algo que no conocemos.", "", "", ""),
])
def test_ultimo_paso(texto, k, f, c):
    assert destino.ultimo_paso(_dic(texto)) == {"k": k, "f": f, "c": c}


def test_destino_completa_la_fecha_del_dof():
    ej, q = "8. Pasa al Ejecutivo Federal.", lambda clave, t, f: {"clave": clave, "titulo": t, "fecha": f, "proceso_url": "https://x/" + clave}
    uno = lambda d, *l: destino.armar([d], l)[0]
    igual = q("1", "DECRETO por el que se reforma la Ley de Aguas.", "2026-04-01")
    x = uno(_dic(ej), igual)
    assert (x["k"], x["df"], x["dp"]) == ("dof", "2026-04-01", "https://x/1")
    # Otro título, antes de la votación, demasiado después o dos candidatos: no se supone nada
    for l in ([q("2", "Decreto por el que se reforma la Ley de Aguas, en materia de pozos", "2026-04-01")], [q("3", igual["titulo"], "2026-02-01")],
              [q("4", igual["titulo"], "2027-04-01")], [igual, q("5", igual["titulo"], "2026-05-01")]):
        assert (uno(_dic(ej), *l)["k"], uno(_dic(ej), *l)["df"]) == ("ejecutivo", "")
    # Sigue en el Senado: un decreto con el mismo título es de otra reforma
    assert uno(_dic("Minuta recibida en la Cámara de Senadores el 10 de marzo de 2026."), igual)["df"] == ""
    # La fecha del SITL manda; si es anterior a la votación es errata y vale la del texto
    assert uno(_dic(ej, dof_fecha="2026-03-20", dof_url="u"), igual)["df"] == "2026-03-20"
    mal = uno(_dic(ej + " 9. Publicación en el Diario Oficial de la Federación el 16 de abril de 2026.", dof_fecha="2025-04-16", dof_url="u"))
    assert (mal["df"], mal["du"]) == ("2026-04-16", "")


def test_destino_enlaza_la_segunda_votacion():
    a = _dic("8. Se devuelve a la Cámara de Diputados.")
    b = _dic("9. Pasa al Ejecutivo Federal.", fecha="2026-04-22")
    assert [x["z"] for x in destino.armar([a, b])] == [1, None]
    assert [x["z"] for x in destino.armar([a, b, {**b, "fecha": "2026-05-02"}])] == [None, None, None]


def test_lee_decretos():
    fila = "<tr>\n<td>{}</td>\n<td>DECRETO por el que se reforma la Ley {}. <p>Fecha de Publicación: </p><p>DOF 02-06-2026</p></td>\n<td><a href='{}'>Proceso Legislativo</a></td></tr>"
    r = dec.leer_pagina("<table><tr><td>Inicio</td></tr>" + fila.format("104", "A", "Prog_leg_LXVI/104.pdf") + "</table>")
    assert r == [{"clave": "104", "titulo": "DECRETO por el que se reforma la Ley A.", "fecha": "2026-06-02",
                  "proceso_url": "https://www.diputados.gob.mx/sedia/biblio/prog_leg/Prog_leg_LXVI/104.pdf"}]


# ---- Votaciones del Senado ----
from recolector import pdf_remoto, senado
from recolector.fuentes import senado_votos

SITL_SEN = ("3. Dictamen a discusión presentado en la Cámara de Diputados el 17 de septiembre de 2025. Proyecto de decreto aprobado en lo general por 438 votos a favor. "
            "7. Dictamen a discusión en la Cámara de Senadores en sesión ordinaria del 05 de noviembre de 2025. Proyecto de decreto aprobado en lo general y en lo particular por {}. 8. Pasa al Ejecutivo.")
PORTADA = ("17-09-2025 CÁMARA DE DIPUTADOS APROBACIÓN en lo general, por 438 votos en pro, 0 en contra y 0 abstención. "
           "05-11-2025 (Sesión 30) CÁMARA DE SENADORES APROBACIÓN en lo general y en lo particular, por {} y 0 abstención")
ACTA = "Se informa que se emitieron {}. PRESIDE LA SENADORA X La Presidenta Senadora X: Queda aprobado {}"


@pytest.mark.parametrize("dice, cuentas", [
    ("94 votos a favor", [94, None, None]), ("66 votos a favor, 37en contra y 1 abstención", [66, 37, 1]), ("79 a favor y 34 en contra", [79, 34, None]),
])
def test_senado_lee_el_sitl(dice, cuentas):
    assert senado.del_sitl(SITL_SEN.format(dice)) == [("2025-11-05", cuentas)]


def test_senado_no_se_fia_del_nombre_de_la_camara():
    # El SITL a veces pone una cámara por otra: 346 votos no caben en el Senado y 104 no son de Diputados
    assert senado.del_sitl("3. Dictamen en la Cámara de Senadores del 13 de diciembre de 2024. Aprobado por 346 votos a favor y 90 en contra.") == []
    assert senado.del_sitl("7. Dictamen en la Cámara de Diputados el 04 de diciembre 2024. Aprobado por 104 votos a favor.") == [("2024-12-04", [104, None, None])]
    assert senado.del_sitl("") == []


def _res(sitl, portada, *acta, fecha=""):
    p = senado.de_portada(PORTADA.format(portada)) if portada else []
    return senado.resultado(SITL_SEN.format(sitl) if sitl else "", {"portada": p, "acta": [list(x) for t in acta for x in senado.de_acta(t)] or None}, fecha)


def test_senado_combina_las_fuentes():
    f = "2025-11-05"
    assert _res("82 votos a favor y 34 en contra", "82 votos en pro, 34 en contra") == {"f": f, "e": "dos", "v": [[82, 34, 0]]}
    assert _res("94 votos a favor", "") == {"f": f, "e": "sitl", "v": [[94, None, None]]}          # no dice cuántos en contra: no se supone cero
    assert _res("", "82 votos en pro, 34 en contra") == {"f": f, "e": "biblioteca", "v": [[82, 34, 0]]}
    assert _res("82 votos a favor", "82 votos en pro, 34 en contra")["e"] == "biblioteca"          # solo una fuente dice los votos en contra
    assert _res("94 votos a favor", "82 votos en pro, 34 en contra") == {"f": f, "e": "difieren", "v": [[94, None, None]], "b": [[82, 34, 0]]}
    assert _res("", "") is None


def test_senado_el_acta_desempata():
    general, reservado = "en lo general y en lo particular el Decreto", "el Artículo Tercero Transitorio"
    a = ("94 votos a favor", "82 votos en pro, 34 en contra")
    assert _res(*a, ACTA.format("94 votos a favor, cero en contra y cero abstenciones", general)) == {"f": "2025-11-05", "e": "acta", "v": [[94, 0, 0]]}
    assert _res(*a, ACTA.format("116 votos, con 82 votos a favor, 34 en contra y cero abstenciones", general))["v"] == [[82, 34, 0]]
    # Votación de reservas, sumas que no cuadran o votos que se agregan después: no desempatan
    for t in (ACTA.format("94 votos a favor, cero en contra y cero abstenciones", reservado), ACTA.format("99 votos, de los cuales 94 son a favor y cero en contra", general),
              ACTA.format("93 votos, 94 votos a favor con el del Senador Y, que acaba de incorporarse", general)):
        assert _res(*a, t)["e"] == "difieren"
    # El segundo anuncio es de los reservados aunque termine diciendo «en lo general»
    assert senado.de_acta("se emitieron un total de 97 votos de los cuales 66 son a favor, 31 en contra y ninguna abstención. El Presidente: En consecuencia, quedan aprobados "
                          "los artículos 1, 2 y 3 en los términos del dictamen. Queda aprobado en lo general y en lo particular el Decreto.") == [([66, 31, 0], False)]
    assert senado.de_acta("Son 100 votos a favor, cero en contra y cero abstenciones. La Presidenta: Está aprobado en lo general y en lo particular") == [([100, 0, 0], True)]
    assert senado.de_acta("Se emitieron 118 votos; a favor 81, en contra 37, abstenciones cero.") == [([81, 37, 0], False)]


def test_senado_fechas_distintas():
    s, p = SITL_SEN.format("82 votos a favor y 34 en contra"), {"portada": [["2025-12-05", [82, 34, 0]]]}
    assert senado.resultado(s, p) == {"f": "", "e": "dos", "v": [[82, 34, 0]]}
    assert senado.resultado(s, p, "2025-11-05")["f"] == "2025-11-05"


class ClientePedazos:
    """Sirve un PDF armado aquí mismo, por pedazos, y cuenta cuánto entregó."""
    def __init__(self, contenido):
        self.b, self.entregado = contenido, 0

    def pedir_tramo(self, url, desde, hasta):
        d = self.b[desde:hasta + 1]
        self.entregado += len(d)
        return d, len(self.b)


def pdf_de(textos, relleno):
    """Un PDF mínimo, con hojas de texto y una carga pesada en medio, como los expedientes escaneados."""
    n = len(textos)
    obj = ["<</Type/Catalog/Pages 2 0 R>>", f"<</Type/Pages/Count {n}/Resources<</Font<</F 3 0 R>>>>/MediaBox[0 0 600 800]/Kids[{' '.join(f'{4 + 2 * i} 0 R' for i in range(n))}]>>",
           "<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>"]
    for i, t in enumerate(textos):
        s = f"BT /F 10 Tf 10 700 Td ({t}) Tj ET"
        obj += [f"<</Type/Page/Parent 2 0 R/Contents {5 + 2 * i} 0 R>>", f"<</Length {len(s.encode('cp1252'))}>>stream\n{s}\nendstream"]
    obj.append(f"<</Length {relleno}>>stream\n" + "x" * relleno + "\nendstream")
    b, lugares = b"%PDF-1.4\n", []
    for i, o in enumerate(obj, 1):
        lugares.append(len(b))
        b += f"{i} 0 obj\n{o}\nendobj\n".encode("cp1252")
    x = len(b)
    return b + (f"xref\n0 {len(obj) + 1}\n0000000000 65535 f \n" + "".join(f"{l:010} 00000 n \n" for l in lugares) + f"trailer<</Size {len(obj) + 1}/Root 1 0 R>>\nstartxref\n{x}\n%%EOF").encode()


def test_pide_un_pedazo_y_nota_si_llega_cortado():
    class Pedazos(Sesion):
        def get(self, url, timeout, headers=None):
            x = super().get(url, timeout)
            x.headers["Content-Range"] = "bytes 10-13/900"
            return x
    c = Cliente(sesion=Pedazos((206, b"ab"), (206, b"abcd")), dormir=lambda s: None)
    assert c.pedir_tramo("https://x.mx/a.pdf", 10, 13) == (b"abcd", 900) and c.sesion.llamadas == 2
    # Si el sitio deja de entregar pedazos y manda todo, no se acepta
    with pytest.raises(ErrorDescarga):
        Cliente(sesion=Pedazos((200, b"todo")), dormir=lambda s: None).pedir_tramo("https://x.mx/a.pdf", 10, 13)


def test_pdf_remoto_no_baja_todo():
    c = ClientePedazos(pdf_de(["PROCESO uno", "PROCESO dos", "tres"], 3_000_000))
    assert next(pdf_remoto.hojas(c, "u")) == "PROCESO uno"
    assert next(pdf_remoto.hojas(c, "u", del_final=True)) == "tres"
    assert c.entregado < 600_000


def test_fuente_senado(tmp_path):
    url = "https://x/1.pdf"
    (tmp_path / "decretos.jsonl").write_text(json.dumps({"clave": "001", "titulo": "Decreto por el que se reforma la Ley de Aguas", "fecha": "2025-12-01", "proceso_url": url}) + "\n", encoding="utf-8")
    d = _dic(SITL_SEN.format("94 votos a favor"), fecha="2025-09-17", senado_fecha="2025-11-05", clave="D-1")
    (tmp_path / "dictamenes.jsonl").write_text(json.dumps(d) + "\n", encoding="utf-8")
    acta = ACTA.format("94 votos a favor, cero en contra y cero abstenciones", "en lo general y en lo particular el Decreto")
    c = ClientePedazos(pdf_de(["PROCESO " + PORTADA.format("82 votos en pro, 34 en contra").replace("(", "").replace(")", ""), "iniciativa", acta, "DECRETO"], 10))
    r = senado_votos.bajar(c, datos=tmp_path)
    assert r == [{"clave": "001", "proceso_url": url, "portada": [["2025-11-05", [82, 34, 0]]], "acta": [[[94, 0, 0], True]]}]
    assert senado.resultado(d["proceso"], r[0])["v"] == [[94, 0, 0]]
    c.entregado = 0
    assert senado_votos.bajar(c, anteriores=r, datos=tmp_path) == r and c.entregado == 0          # ya leído: no se vuelve a pedir

    class Caido:
        def pedir_tramo(self, *a):
            raise ErrorDescarga("sin red")
    assert senado_votos.bajar(Caido(), datos=tmp_path) == []          # se intenta otro día


def test_ensayo_cuenta_las_fuentes_accesorias(tmp_path, monkeypatch):
    from recolector import __main__ as principal
    from recolector.fuentes import decretos

    def rota(*a, **k):
        raise ValueError("cambió la página")
    monkeypatch.setattr(decretos, "bajar", rota)
    args = ["decretos", "--datos", str(tmp_path), "--cruda", str(tmp_path / "cruda")]
    assert principal.main(args) == 0                    # en la corrida diaria no detiene lo demás
    assert principal.main(["--ensayo", *args]) == 1


def test_ensayo_relee_expedientes_del_senado(monkeypatch):
    from recolector.fuentes import senado_votos as s
    a = {"clave": "001", "proceso_url": "a", "portada": [["2025-01-01", [100, 0, 0]]], "acta": [[[90, 10, 0], True]]}
    b = {"clave": "002", "proceso_url": "b", "portada": [["2025-02-01", [80, 20, 0]]], "acta": None}
    monkeypatch.setattr(s, "leer_portada", lambda c, u: {"a": a, "b": b}[u]["portada"])
    monkeypatch.setattr(s, "leer_acta", lambda c, u, n: [[n[0], True]])
    assert s.releer(None, [a, b]) == []
    monkeypatch.setattr(s, "leer_portada", lambda c, u: [])
    monkeypatch.setattr(s, "leer_acta", lambda c, u, n: [])
    assert [m.split(" expediente ")[1][:3] for m in s.releer(None, [a, b])] == ["001", "002", "001"]
    assert s.releer(None, []) == ["no hay expedientes guardados para probar la lectura"]


def test_tarjetas_dicen_solo_lo_que_consta():
    from recolector import inserta
    f = {"a": "Uno", "p": "PAN", "or": "", "td": "Reforma", "c": "Salud", "s": "Aprobada", "sf": "2026-03-01", "f": "2026-01-02", "n": "1PO1/1.pdf"}
    d = {"f": "2026-03-01", "sf": "", "df": "", "x": "senado", "xf": "2026-03-04", "xc": "Comisiones unidas de Salud", "i": ["a"]}
    forma = lambda f, d, dd=(): ([(e[0], e[2]) for e in inserta.pasos(f, d, dd)[0]], inserta.pasos(f, d, dd)[1])
    assert forma(f | {"s": "Pendiente"}, None)[0][1] == ("Comisión", "aqui")
    assert forma(f | {"s": "Desechada"}, None)[0][-1] == ("Desechada", "alto")
    assert forma(f, None)[0][-1] == ("Aprobada", "aqui")                      # sin dictamen no se dibuja lo que sigue
    e, dice = forma(f, d)
    assert e[-2:] == [("Senado", "aqui"), ("Diario Oficial", "no")] and dice == "En el Senado desde el 4 mar 2026, en comisiones unidas de Salud."
    assert forma(f, d | {"x": "camino"})[0][2:] == [("Pleno", "aqui"), ("Senado", "no"), ("Diario Oficial", "no")]
    e, _ = forma(f, d | {"x": "dof", "df": "2026-04-01"})
    assert e[2:] == [("Pleno", ""), ("Diario Oficial", "fin")]                # el Senado no consta: no se dibuja
    otro = {"f": "2026-05-01", "sf": "2026-05-09", "df": "2026-06-01", "x": "dof"}
    assert [n for n, _ in forma(f, d | {"x": "vuelve", "sf": "2026-04-01", "z": 0}, [otro])[0]] == ["Presentada", "Pleno", "Senado", "Pleno", "Diario Oficial"]
    v = {"id": "7", "f": "2026-01-02", "e": "En lo general", "a": "Decreto", "t": [1, 0, 0, 0, 0, 1], "g": {}}
    t = inserta.armar([f | {"k": "a", "kp": ["b"]}], {"d": [d], "v": [v]}, lambda f: f["k"], str)
    assert set(t) == {"a", "b", "v:7"} and t["b"]["k"] == "a" and "k" not in t["a"]


def test_tarjetas_usan_los_colores_y_archivos_del_sitio():
    raiz = Path(__file__).parents[1]
    sitio, tarjeta = ((raiz / n).read_text(encoding="utf-8") for n in ("index.html", "inserta.html"))
    for g in ("MORENA", "PAN", "PRI", "PVEM", "PT", "MC"):
        c, t = re.search(rf"{g}:{{c:'(#\w+)',t:'(#\w+)'", sitio).groups()
        assert f"{g}:['{c}','{t}'" in tarjeta
    assert f"%65521; return h%{publicar.GRUPOS}" in tarjeta


def test_archivo_no_se_guarda_si_no_suma():
    from recolector import archivo
    # La misma forma de página, como la publica la legislatura anterior
    vieja = HTML.replace("LXVI_leg", "LXV_leg").replace("lxvi", "lxv")
    for a, b in (("2024", "2021"), ("2025", "2022"), ("2026", "2023")):
        vieja = vieja.replace(a, b)
    n = len(ini.leer_pagina(vieja, archivo.BASE))
    filas = archivo.armar([vieja], n)
    assert len({f["clave"] for f in filas}) == n and all(set(f) == set(archivo.CAMPOS) for f in filas)
    assert not any("LXVI_leg" in f["pdf_url"] for f in filas)
    with pytest.raises(ini.PaginaRara):
        archivo.armar([vieja], n + 1)
    with pytest.raises(ini.PaginaRara):
        archivo.armar([HTML], len(ini.leer_pagina(HTML)))      # fechas de otra legislatura


def test_antecedentes_piden_misma_ley_y_mismo_asunto():
    from recolector import antecedentes
    leyes = [{"clave": k, "nombre": n, "publicada": "2000-01-01"} for k, n in (("cpeum", "Constitución Política de los Estados Unidos Mexicanos"), ("lss", "Ley del Seguro Social"))]
    def r(clave, fecha, ley, sinopsis, titulo="Proyecto de decreto que reforma el artículo 73 de la "):
        return {"clave": clave, "fecha": fecha, "titulo": titulo + ley, "sinopsis": sinopsis}
    C, S = "Constitución Política de los Estados Unidos Mexicanos.", "Ley del Seguro Social."
    formula = "Facultar al Congreso de la Unión para expedir la ley general en materia de "
    viejas = [r("humanidades", "2022-01-01", C, formula + "humanidades"), r("humanidades2", "2022-02-01", C, formula + "humanidades y artes"),
              r("extorsion", "2022-03-01", S, formula + "extorsión"), r("extorsion2", "2022-04-01", S, formula + "extorsión y secuestro"),
              r("guarderias", "2021-10-01", S, "Extender el servicio de guarderías a los hijos de padres trabajadores"),
              r("corta", "2021-10-01", S, "Cambiar guarderías")]
    viejas += [r(f"otra{i}", "2023-01-01", S, f"Regular el asunto{i} con reglas{i} propias{i} para cada{i} caso{i} previsto{i}") for i in range(30)]
    busca = lambda *a: antecedentes.buscar([r("x", *a)], viejas, leyes).get("x", ("",))[0]
    assert busca("2025-01-01", S, "Ampliar el servicio de guarderías a los hijos de los padres trabajadores") == "guarderias"
    assert busca("2025-01-01", C, "Ampliar el servicio de guarderías a los hijos de los padres trabajadores") == ""      # otra ley
    assert busca("2025-01-01", C, formula + "extorsión") == ""            # misma fórmula, otro asunto
    assert busca("2025-01-01", C, formula + "humanidades") == "humanidades"
    assert busca("2025-01-01", S, "") == "" and busca("2025-01-01", S, "Cambiar guarderías") == ""       # sin resumen que comparar
    assert busca("2021-09-15", S, "Ampliar el servicio de guarderías a los hijos de los padres trabajadores") == ""      # no era anterior
    dia = "Declarar el 3 de mayo de cada año como Día Nacional de "
    viejas.append(r("dia", "2022-01-01", S, dia + "la Seguridad Social", "Proyecto de decreto que declara el 3 de mayo Día Nacional, y reforma la "))
    assert antecedentes.buscar([r("x", "2025-01-01", S, dia + "la Seguridad Social", "Proyecto de decreto que declara el 3 de mayo Día Nacional, y reforma la ")], viejas, leyes) == {}


def test_buscador_de_la_legislatura_anterior(tmp_path):
    from recolector import almacen, anterior, archivo
    r = {"clave": "1PO1/0001-1PO1-21", "titulo": "que reforma el artículo 87 de la Ley Federal del Trabajo", "autor": "Congreso del Estado de Chihuahua",
         "origen": "Congresos Locales", "fecha": "2021-09-01", "comisiones": ["Trabajo", "Justicia"], "estatus": "Desechada", "sinopsis": None,
         "gaceta_url": anterior.GACETA + "Gaceta/a.html#Iniciativa1", "pdf_url": None}
    almacen._escribir(archivo.ruta(tmp_path), gzip.compress("".join(json.dumps(x) + "\n" for x in (r, {**r, "clave": "1PO1/0002-1PO1-21"})).encode()))
    d = anterior.armar(tmp_path, str, str)
    assert [x["k"] for x in d["i"]] == ["0002-1PO1-21", "0001-1PO1-21"]      # las más recientes primero
    x = d["i"][0]
    assert [d["com"][c] for c in x["c"]] == ["Trabajo", "Justicia"] and (x["o"], x["r"], x["g"], x["u"]) == ("Congreso Local", "", "~Gaceta/a.html#Iniciativa1", "")
    hoy = [{"clave": c, "fecha": f, "estatus": "Pendiente"} for c, f in (("b", "2026-01-01"), ("a", "2025-01-01"), ("c", "2025-01-01"))]
    previas = {"a": {"k": r["clave"], "m": 1}, "b": {"k": r["clave"]}}
    assert anterior.en_la_actual(previas, hoy, lambda r: r["clave"]) == {"0001-1PO1-21": [["a", "2025-01-01", "Pendiente", 1], ["b", "2026-01-01", "Pendiente", 0]]}


def test_los_dos_buscadores_buscan_igual():
    uno, otro = ((Path(__file__).parent.parent / f).read_text(encoding="utf-8") for f in ("index.html", "anterior.html"))
    for desde, hasta in (("var SIGLAS={", "DATOS.forEach(function(r){ r._td"), ("function singular(t){", "function coincide("), ("function norm(s)", "\n")):
        i = uno.index(desde)
        assert uno[i:uno.index(hasta, i)].strip() in otro


def test_los_titulos_en_mayusculas_se_escriben_normal():
    from recolector.texto import aprende_mayusculas, sin_mayusculas
    leyes = ["Ley General de Salud", "Ley Federal del Trabajo"]
    sabe = aprende_mayusculas(["Un decreto por el que se reforma el artículo de la Ley General de Salud, en materia de salud mental"] * 2, leyes)
    t = "DECRETO POR EL QUE SE REFORMA EL ARTÍCULO 2 A, FRACCIÓN IX, DE LA LEY GENERAL DE SALUD, EN MATERIA DE SALUD MENTAL"
    assert sin_mayusculas(t, leyes, sabe) == t                                     # no conoce «fracción»: se queda igual
    assert sin_mayusculas(t, leyes, {**sabe, "fraccion": False}) == \
        "Decreto por el que se reforma el artículo 2 A, fracción IX, de la Ley General de Salud, en materia de salud mental"
    persona = "DECRETO POR EL QUE SE REFORMA LA SALUD MENTAL DEL CIUDADANO MENTAL"
    assert sin_mayusculas(persona, leyes, {**sabe, "ciudadano": False, "del": False}) == persona
    normal = "Reforma el artículo 2 de la Ley General de Salud."
    assert sin_mayusculas(normal, leyes, sabe) == normal


def test_boletin_semanal_cuenta_lo_mismo_que_los_datos(monkeypatch):
    from pathlib import Path
    from recolector import almacen, boletin
    monkeypatch.setattr(boletin, "imagen", lambda *a: "data:,")
    raiz = Path(__file__).resolve().parent.parent
    e = boletin.Semana(raiz, "2026-12-07")
    dentro = lambda f: "2026-12-07" <= f <= "2026-12-13"
    assert len(e.nuevas) == sum(dentro(r["fecha"]) for r in almacen.leer(raiz / "datos/iniciativas.jsonl")) == sum(n for _, n in e.partidos) + e.fuera
    assert e.votaciones == sum(dentro(v["fecha"]) for v in almacen.leer(raiz / "datos/votaciones.jsonl"))
    t = boletin.html(e)
    assert "La votación más dividida" in t and "<svg" not in t and len(re.sub(r"base64,[^)]+", "", t)) < 100_000
    sin = boletin.html(boletin.Semana(raiz, "2026-12-14"))              # una semana sin votaciones
    assert "votación más" not in sin and "También se votó" not in sin and "iniciativas registradas" in sin


def test_el_titulo_corto_nunca_borra_el_oficial():
    from recolector.publicar import pon_cortos
    t = lambda i, f, a: {"id": i, "f": f, "a": a}
    salud, otra = "Decreto por el que se reforma el artículo 1 de la Ley General de Salud", "Decreto por el que se adiciona el artículo 2 de la Ley General de Salud"
    v = [t("1", "2026-01-02", salud), t("2", "2026-01-02", salud), t("3", "2026-01-03", salud), t("4", "2026-01-03", otra), t("5", "2026-01-04", "Ley A"),
         t("6", "2026-01-05", "Decreto por el que se reforman disposiciones del decreto " + "por el que se cambia algo " * 10)]
    antes = [x["a"] for x in v]
    pon_cortos(v, ["Ley General de Salud"])
    assert [x["a"] for x in v] == antes
    # 3 y 4 son asuntos distintos del mismo día que quedarían iguales; 5 ya es corto y 6 solo se podría recortar
    assert [x.get("b") for x in v] == ["Cambios a la Ley General de Salud"] * 2 + [None] * 4


def test_titulos_cortos_no_dicen_otra_cosa():
    from recolector.semanas import breve
    leyes = ["Constitución Política de los Estados Unidos Mexicanos", "Ley Federal de Protección al Consumidor", "Código Fiscal de la Federación",
             "Ley General de Salud", "Ley General de Educación", "Ley Aduanera"]
    b = lambda t: breve(t, sorted(leyes, key=len, reverse=True))
    assert b("Decreto que adiciona la Ley Federal de Protección al Consumidor, en materia de precios en plataformas.") == "Precios en plataformas"
    assert b("Decreto por el que se reforma el Código Fiscal de la Federación") == "Cambios al Código Fiscal de la Federación"
    assert b("Decreto por el que se reforman la Ley General de Salud, la Ley Aduanera y la Ley General de Educación") == "Cambios a la Ley General de Salud y 2 leyes más"
    assert b("Decreto por el que se reforman la Constitución Política de los Estados Unidos Mexicanos, en materia electoral") == "Materia electoral"
    # el nombre de la ley nueva no se corta en la primera coma
    assert b("Decreto por el que se expide la Ley General para Prevenir, Investigar y Sancionar la Extorsión, y se reforma la Ley Aduanera") == "Se expide la Ley General para Prevenir, Investigar y Sancionar la Extorsión"
    assert b("Decreto por el que se expide la Ley A; la Ley B; y se reforma la Ley C") == "Se expide la Ley A y otras leyes"
    assert b('Decreto por el que se declara al año 2027 como: "2027, Año de X"') == 'Se declara el año 2027 como "2027, Año de X"'
    # con una ley que no reconoce, o si cambia un decreto anterior, va el oficial
    for t in ("Decreto por el que se reforman la Ley Aduanera y la Ley de Marte", "Decreto por el que se reforman disposiciones del decreto por el que se expide el Código Fiscal de la Federación"):
        assert b(t) == t


def test_semanas_cuentan_lo_mismo_que_los_datos():
    from datetime import date, timedelta
    from recolector import boletin, semanas
    raiz = Path(__file__).resolve().parent.parent
    d = boletin.carga(lambda n: (raiz / n).read_text(encoding="utf-8"))
    votos, inis = almacen.leer(raiz / "datos/votaciones.jsonl"), almacen.leer(raiz / "datos/iniciativas.jsonl")
    ss = semanas.ediciones(d)
    con = {str(date.fromisoformat(v["fecha"]) - timedelta(date.fromisoformat(v["fecha"]).weekday())) for v in votos if v["fecha"] >= semanas.DESDE}
    assert {s.ini for s in ss} == {l for l in con if str(date.fromisoformat(l) + timedelta(6)) < d["corte"]} == {f.stem for f in (raiz / "semana").glob("*.html")}
    for s in ss:
        assert len(s.nuevas) == sum(s.ini <= r["fecha"] <= s.fin for r in inis if r["fecha"]) == sum(n for _, n in s.partidos) + s.fuera
        assert s.votaciones == sum(s.ini <= v["fecha"] <= s.fin for v in votos)
        assert (raiz / f"semana/{s.ini}.png").exists() and f"{d['corte']}" not in (raiz / f"semana/{s.ini}.html").read_text()
    # la semana sale hasta que termina, no el domingo
    ultima = ss[0]
    assert ultima.ini not in {s.ini for s in semanas.ediciones({**d, "corte": ultima.fin})}


def test_el_sitio_no_repite_nombres():
    """Dos `var` con el mismo nombre se pisan sin avisar: así se rompió «En qué terminaron» del Balance."""
    for f in ("index.html", "anterior.html", "inserta.html"):
        t = (Path(__file__).parent.parent / f).read_text("utf-8")
        nombres = [n for l in re.findall(r"^var (.*)", t, re.M) for n in re.findall(r"(?:^|, )([A-Z][A-Z_]+)=", l)]
        assert len(nombres) == len(set(nombres)), sorted(n for n in set(nombres) if nombres.count(n) > 1)


# --- Quiénes firman, según la Gaceta -------------------------------------------

GENTE = ["Rodríguez Pérez Luz María", "De La Mora Torreblanca Marco Antonio", "Bolaños-Cacho Cué Raúl", "Díaz Luis Armando",
         "Blanco Bravo Cuauhtémoc", "Ruiz Mora Ana", "Muñiz Cabrera Kenia Gisell"]


def test_quienes_firman():
    f = firmas.buscador(GENTE)
    assert f("Que reforma la ley, suscrita por los diputados Luz María Rodríguez Pérez, Candelaria, Haces Barba y Salim Alle") == {GENTE[0]}
    assert f("Que reforma la ley, a car go de la dipu tada Kenia G isell Muñiz Cabrera") == {GENTE[6]}      # palabras partidas
    assert f("Que reforma, suscrita por el diputado Raúl Bolaños Cacho Cué y la diputada Ana Ruiz Mora") == {GENTE[2], GENTE[5]}
    assert f("Que reforma, a cargo de la diputada María de la Luz Pérez, del Grupo Parlamentario de Morena") == set()
    assert f("Que reforma, suscrita por diputados de la Mora y otros del Grupo Parlamentario de Morena") == set()
    assert f("Que inscribe el nombre de Cuauhtémoc Blanco Bravo, a cargo de la diputada Ana Ruiz Mora") == {GENTE[5]}      # en el título no firma
    assert f("Que inscribe el nombre de Ana Ruiz Mora") == set()
    # Si dos personas pueden llamarse así, no se adivina
    assert firmas.buscador(["Ruiz Mora Ana Sol", "Ruiz Mora Ana Luz"])("Que reforma, a cargo de la diputada Ana Ruiz Mora") == set()


def test_firmas_conjuntas():
    g = "https://gaceta.diputados.gob.mx/Gaceta/66/2026/nov/A.html#"
    fila = lambda a, n, p="MORENA", o="": {"a": a, "p": p, "or": o, "ga": g + n if n else ""}
    renglones = [["#1", "Que reforma, suscrita por las diputadas Ana Ruiz Mora y Luz María Rodríguez Pérez"],
                 ["#2", "Que reforma, suscrita por las diputadas Ana Ruiz Mora y Luz María Rodríguez Pérez"],
                 ["#3", "Que reforma, a cargo de la diputada Ana Ruiz Mora"]]
    filas = [fila(GENTE[5], "1"),                                  # la tiene Ana: Luz María la firmó
             fila("Grupos Parlamentarios", "2", "", "Diversos Grupos"),      # de varios grupos: valen las dos
             fila(GENTE[3], "3"),                                  # la Gaceta nombra a otra: puede ser otro documento
             fila(GENTE[0], "3"), fila(GENTE[5], ""), fila("Congreso de Jalisco", "1", "", "Congresos locales")]
    r = firmas.conjuntas(GENTE, filas, [{"clave": "/Gaceta/66/2026/nov/A.html", "iniciativas": renglones}])
    assert r == {GENTE[0]: [0, 1], GENTE[5]: [1]}


def test_las_firmas_no_cambian_los_conteos():
    raiz = Path(__file__).parents[1]
    s = (raiz / "datos.js").read_text(encoding="utf-8")
    filas = json.JSONDecoder().raw_decode(s[s.index("window.DATOS=") + 13:])[0]
    autor = {f.get("k") or f["n"].split("/")[-1][:-4]: f["a"] for f in filas}
    con = [p for p in json.loads((raiz / "diputados.json").read_text(encoding="utf-8"))["p"] if "fc" in p]
    assert len(con) > 80
    for p in con:
        assert len(set(p["fc"])) == len(p["fc"]) and all(autor[k] != p["n"] for k in p["fc"])


def test_fotos_solo_de_quien_tiene(tmp_path):
    datos, sitio = sitio_de_prueba(tmp_path, filas())
    almacen.guardar(datos / "diputados.jsonl", [{"clave": k, "nombre": n, "grupo": "PT", "entidad": "Colima", "eleccion": "mayoría relativa",
                    "distrito_o_circunscripcion": 1, "correo": "", "suplente": ""} for k, n in (("7", "Paz Sol Ana"), ("8", "Sol Ruiz Luz"))])
    gente = lambda: {p["id"]: p.get("ft") for p in json.loads(publicar.archivos(datos, publicar.con_foto(sitio))[0]["diputados.json"])["p"]}
    assert gente() == {"7": None, "8": None}
    (sitio / "fotos").mkdir()
    (sitio / "fotos" / "7.jpg").write_bytes(b"x")
    assert gente() == {"7": 1, "8": None}


def test_la_medicion_no_lleva_lo_que_se_busca():
    raiz = Path(publicar.__file__).parents[1]
    cuenta = re.search(r"function cuentaVista\(\)\{.*?\n\}", (raiz / "index.html").read_text(encoding="utf-8"), re.S)[0]
    for privado in ("CAMPOS", "location", "direccion", "DF.", "bSeccion", "TARE", "value"):
        assert privado not in cuenta
    assert "medir.js" not in (raiz / "inserta.html").read_text(encoding="utf-8")      # no se cuenta a lectores de otros sitios


def test_el_ensayo_completo_solo_cuando_cambia_la_recoleccion():
    guion = Path(publicar.__file__).with_name("toca_datos.sh")
    toca = lambda *a: subprocess.run(["bash", str(guion)], input="\n".join(a) + "\n", text=True).returncode == 0
    for si in ("recolector/sitl.py", "recolector/toca_datos.sh", "temas/reglas.json", "requirements.txt", "CNAME", ".github/workflows/recolectar.yml"):
        assert toca("index.html", si), si
    assert not toca("index.html", "medir.js", "metodologia.html", "recolector/prueba_sitio.py", "recolector/LEEME.md", "pruebas/test_recolector.py")
    assert not toca("")


def pagina_reeleccion(filas, act="23 de diciembre del 2026"):
    celdas = lambda f: "".join(f"<td><!----> {c} </td>" for c in f)
    return (f"<p>Actualizado el {act}</p><table><tr><th>N°</th></tr>" + "".join(
        f"<tr>{celdas(f + ('Descargar',))}</tr>" for f in filas) + "</table>")


CARTAS = [("1", "Paz Sol Ana", "PT", "Colima", "1", "Mayoría relativa", "09 de diciembre del 2026", "En funciones"),
          ("2", "Sol Ruiz Luz", "PRI", "Colima", "5a", "Representación proporcional", "21 de diciembre del 2026", "Licencia")]


def test_reeleccion_lee_la_lista_completa_o_nada():
    r = reeleccion.leer(pagina_reeleccion(CARTAS))
    assert [(c["nombre"], c["distrito_o_circunscripcion"], c["fecha"], c["situacion"], c["lista"]) for c in r] == [
        ("Paz Sol Ana", 1, "2026-12-09", "En funciones", "2026-12-23"), ("Sol Ruiz Luz", 5, "2026-12-21", "Licencia", "2026-12-23")]
    for mala in (pagina_reeleccion(CARTAS[1:]), pagina_reeleccion([]), pagina_reeleccion(CARTAS).replace("Actualizado", ""),
                 pagina_reeleccion([CARTAS[0], ("2",) + CARTAS[0][1:]])):
        with pytest.raises(ValueError):
            reeleccion.leer(mala)


def test_reeleccion_no_retrocede_ni_adivina(tmp_path):
    nueva, vieja = tmp_path / "a.html", tmp_path / "b.html"
    nueva.write_text(pagina_reeleccion(CARTAS), encoding="utf-8")
    vieja.write_text(pagina_reeleccion(CARTAS, "20 de diciembre del 2026"), encoding="utf-8")
    reeleccion.main([str(nueva), "--datos", str(tmp_path)])
    with pytest.raises(SystemExit):
        reeleccion.main([str(vieja), "--datos", str(tmp_path)])
    cartas = almacen.leer(tmp_path / "reeleccion.jsonl")
    assert cartas[0]["lista"] == "2026-12-23"
    unidas = reeleccion.por_persona(cartas, [{"id": "7", "n": "Ana Paz Sol"}, {"id": "8", "n": "Sol Ruiz Luz"}, {"id": "9", "n": "Sol Ruiz Luz"}])
    assert list(unidas) == ["7"]      # el orden no importa; dos personas iguales, ninguna


def test_reeleccion_llega_a_las_fichas():
    raiz = Path(publicar.__file__).parents[1]
    d, cartas = json.loads((raiz / "diputados.json").read_text(encoding="utf-8")), almacen.leer(raiz / "datos" / "reeleccion.jsonl")
    assert d["re"] == {"f": cartas[0]["lista"], "n": len(cartas)}
    con = [p for p in d["p"] if "re" in p]
    activas = sum(c["situacion"] == "En funciones" for c in cartas)
    assert len(con) >= activas and abs(sum("e" in p for p in con) - activas) <= 5      # las altas y licencias tardan en verse
