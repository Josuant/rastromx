"""salud.json: qué tan al día está cada fuente y qué falta. Lo muestra estado.html.

Si una consulta quedó vieja lo decide la página al abrirse: así se nota aunque la actualización diaria se haya detenido.
"""
from datetime import date

from . import almacen

SITL = "https://sitl.diputados.gob.mx/LXVI_leg/"
# clave, nombre, qué es la fecha más reciente, fuentes que la forman, institución, enlace oficial
GRUPOS = (
    ("iniciativas", "Iniciativas", "última presentada o con cambio de estatus", ("iniciativas",), "SITL, Cámara de Diputados", SITL + "iniciativas_con_cclxvi.php?filit=&pert=0&edot=T&comt=0"),
    ("votaciones", "Votaciones del Pleno", "última votación", ("votaciones", "votos"), "SITL, Cámara de Diputados", SITL + "votaciones_por_periodonplxvi.php"),
    ("asistencia", "Asistencia a sesiones", "última lista publicada", ("sesiones", "asistencias"), "SITL, Cámara de Diputados", SITL + "asistencias_diputados_todosnplxvi.php"),
    ("dictamenes", "Dictámenes y publicación en el DOF", "último movimiento", ("dictamenes",), "SITL, Cámara de Diputados", SITL + "dictameneslxvi_ld.php?tipot=&pert=0"),
    ("decretos", "Decretos publicados y su proceso legislativo", "último decreto", ("decretos", "senado"), "Biblioteca de la Cámara de Diputados", "https://www.diputados.gob.mx/sedia/biblio/prog_leg/prog_leg_LXVI.htm"),
    ("minutas", "Minutas del Senado", "última recibida o con cambio de estatus", ("minutas",), "SITL, Cámara de Diputados", SITL + "cuadro_minutas_origen_statuslxvi.php"),
    ("exhortos", "Exhortos", "último presentado o con cambio de estatus", ("proposiciones",), "SITL, Cámara de Diputados", SITL + "cuadro_proposiciones_origen_status_con_ligaslxvi.php"),
    ("diputaciones", "Diputaciones, comisiones y licencias", "último movimiento", ("diputados", "comisiones", "movimientos"), "SITL, Cámara de Diputados", SITL + "listado_diputados_gpnp.php?tipot=TOTAL"),
    ("gaceta", "Documentos de la Gaceta", "última edición con iniciativas", ("gaceta", "textos"), "Gaceta Parlamentaria", "https://gaceta.diputados.gob.mx/"),
    ("leyes", "Leyes federales vigentes", "última reforma", ("leyes",), "Cámara de Diputados", "https://www.diputados.gob.mx/LeyesBiblio/index.htm"),
    ("secciones", "Secciones y distritos electorales", "", ("secciones",), "INE", "https://cartografia.ine.mx/"),
    ("noticias", "Noticias del Congreso", "última nota", ("noticias",), "Expansión Política", "https://expansion.mx/canales-rss"),
)
CAMPOS = {"iniciativas": ("fecha", "estatus_fecha"), "votaciones": ("fecha",), "sesiones": ("fecha",), "dictamenes": ("fecha", "senado_fecha", "dof_fecha"),
          "minutas": ("fecha", "estatus_fecha"), "proposiciones": ("fecha", "estatus_fecha"), "movimientos": ("fecha",), "leyes": ("publicada", "ultima_reforma"), "decretos": ("fecha",), "noticias": ("fecha",)}
SIN_VIGENCIA = ("secciones",)      # no se consulta a diario: el INE la cambia pocas veces al año
ATRASO = 30      # días entre la última votación y la última lista de asistencia para decir que va atrasada


def reciente(datos, fuente, tope):
    """La fecha más nueva que trae la fuente. Una posterior a la consulta es un error de captura y no cuenta."""
    if fuente == "gaceta":
        fechas = [r["fecha"] for r in almacen.leer(datos / "gaceta.jsonl") if r["iniciativas"]]
    else:
        fechas = [r.get(c) for r in almacen.leer(datos / f"{fuente}.jsonl") for c in CAMPOS.get(fuente, ())]
    return max((f for f in fechas if f and f <= tope), default="")


def faltantes(datos, filas, votaciones, gente):
    """[(cuántos, de cuántos, clave)]: lo que se sabe que falta o no se pudo comprobar."""
    mov = almacen.leer(datos / "movimientos.jsonl")
    con_nombre = set(gente["v"])
    return [[sum(not f.get("u") and not f.get("ga") for f in filas), len(filas), "documento"],
            [sum(bool(f.get("gm")) for f in filas), len(filas), "enlace"],
            [sum(v["d"] < 0 for v in votaciones["v"]), len(votaciones["v"]), "dictamen"],
            [sum(v["id"] not in con_nombre for v in votaciones["v"]), len(votaciones["v"]), "voto"],
            [sum(not m["fecha"] for m in mov), len(mov), "movimiento"]]


def armar(datos, filas, votaciones, gente):
    estado = {e["fuente"]: e for e in almacen.leer(datos / "estado.jsonl")}
    ultimo_voto = max((v["f"] for v in votaciones["v"]), default="")
    salida = []
    for clave, nombre, que, fuentes, quien, enlace in GRUPOS:
        # Si una de sus partes aún no tiene registro de consulta, vale la fecha de las otras; si la tiene, la más vieja de todas
        e = [estado[f] for f in fuentes if f in estado]
        buenas = [(x.get("ultima_buena") or "")[:10] for x in e]
        consulta = min(buenas, default="")
        dato = max((reciente(datos, f, consulta or "9999") for f in fuentes), default="")
        g = {"k": clave, "n": nombre, "c": consulta, "r": "ok" if e and all(x["resultado"] == "ok" for x in e) else "falla",
             "d": dato, "q": que, "t": len(almacen.leer(datos / f"{fuentes[0]}.jsonl")), "o": quien, "u": enlace}
        if clave in SIN_VIGENCIA:
            filas_ine = almacen.leer(datos / "secciones.jsonl")
            g.update(f=1, d2=next((r["corte"] for r in filas_ine), ""), t=sum(r["total"] for r in filas_ine))
        if clave == "asistencia" and dato and (date.fromisoformat(ultimo_voto or dato) - date.fromisoformat(dato)).days > ATRASO:
            g["a"] = len({v["f"] for v in votaciones["v"] if v["f"] > dato})      # días con votaciones y sin lista
        salida.append(g)
    return {"g": salida, "x": faltantes(datos, filas, votaciones, gente)}
