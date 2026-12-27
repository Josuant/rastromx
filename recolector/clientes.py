"""Avisos para clientes: qué se votó, aprobó o desechó de su lista, en un mensaje listo para que una persona lo mande.

  python -m recolector.clientes nuevo farma --nombre "Farmacéutica X" --temas salud --leyes lgs --iniciativas 0399-1PO3-26
  python -m recolector.clientes buscar "ley general de salud"
  python -m recolector.clientes revisar

Aquí no se manda nada. `clientes/` no se sube al repositorio, que es público: ahí viven las listas, los mensajes y la
memoria de lo ya avisado (`farma.vistos.json`). Si esa memoria se borra, la revisión siguiente vuelve a empezar.
"""
import argparse
import difflib
import json
import os
import re
from collections import Counter
from datetime import date, timedelta
from html import escape
from pathlib import Path

from . import cruces, temas
from .propuesta import leer_js
from .publicar import nombre_natural
from .reporte import RASTRO, clave, dia, lista, origen
from .texto import llano

TOPE, VIEJO, ATRASO = 20, 30, 3        # cosas por lista; días para llamarle «fecha anterior»; días sin datos nuevos para advertir
QUE = {"dof": ("publicación en el Diario Oficial", "publicaciones en el Diario Oficial"), "voto": ("asunto votado", "asuntos votados")}
TITULO = {"voto": "Se votó", "Aprobada": "Aprobadas por la Cámara de Diputados", "Desechada": "Desechadas", "Retirada": "Retiradas", "dof": "Publicado en el Diario Oficial"}
MINUTA = "Minuta del Senado"
SECCIONES = ["dof", "voto", "Aprobada", "Desechada", "Retirada"]


def claves(f, propia):
    return [propia, *f.get("kp", [])]


class Datos:
    """Lo publicado en el sitio, con lo que hace falta para saber qué toca a quién."""
    def __init__(self, sitio):
        sitio = Path(sitio)
        self.corte = leer_js(sitio / "datos.js", "DATOS_INFO")["corte"]
        self.propios = leer_js(sitio / "datos.js", "NOMBRES")
        self.filas = leer_js(sitio / "datos.js", "DATOS")
        v = leer_js(sitio / "votaciones.js", "VOTACIONES")
        self.votos, self.dictamenes = v["v"], v["d"]
        self.minutas = json.loads((sitio / "minutas.json").read_text(encoding="utf-8"))
        leyes = json.loads((sitio / "leyes.json").read_text(encoding="utf-8"))
        self.temas, self.leyes = {t["clave"]: t["nombre"] for t in temas.reglas()}, {l["k"]: l["n"] for l in leyes}
        self.nombra = cruces.leyes_en_titulo([{"nombre": l["n"], "clave": l["k"], "publicada": l["p"], "antes": ""} for l in leyes])
        self.por_clave = {c: f for f in self.filas for c in claves(f, clave(f))}
        self.minuta = {c: m for m in self.minutas for c in claves(m, m["k"])}
        self.de_ley = {l["k"]: set(l["i"]) for l in leyes}
        self.eventos = self._eventos()

    def _toca(self, titulo):
        return {"tema:" + t for t in temas.clasifica(titulo, "")} | {"ley:" + l for l in self.nombra(titulo)}

    def _eventos(self):
        """[{id, que, f: fecha oficial, t: título, u: enlace, toca: {lo que lo pone en una lista}}]"""
        salida, toca = [], {}
        leyes_de = {}
        for l, ks in self.de_ley.items():
            for k in ks:
                leyes_de.setdefault(k, set()).add("ley:" + l)
        for f in self.filas:
            k = clave(f)
            toca[k] = {"tema:" + t for t in f["m"]} | leyes_de.get(k, set()) | {"ini:" + c for c in claves(f, k)}
            if f["s"] != "Pendiente":
                # la primera clave no cambia aunque la iniciativa reciba expediente: así no se avisa dos veces
                salida.append({"id": f"{(f.get('kp') or [k])[0]}#{f['s']}", "que": f["s"], "f": f["sf"], "t": f["td"], "k": k, "toca": toca[k],
                               "u": f"{RASTRO}i/{k.replace('/', '_')}.html", "quien": self.quien(f)})
        for m in self.minutas:
            if m["s"] != "Pendiente":
                salida.append({"id": f"{(m.get('kp') or [m['k']])[0]}#{m['s']}", "que": m["s"], "f": m["sf"], "t": m["t"], "k": m["k"], "quien": MINUTA,
                               "toca": self._toca(m["t"]) | {"ini:" + c for c in claves(m, m["k"])}, "u": f"{RASTRO}m/{m['k'].replace('/', '_')}.html"})
        for v in self.votos:
            d = self.dictamenes[v["d"]] if v["d"] >= 0 else None
            salida.append({"id": "voto-" + v["id"], "que": "voto", "f": v["f"], "t": v["a"], "u": f"{RASTRO}v/{v['id']}.html", "voto": v, "de": d["i"] if d else [],
                           "toca": self._toca(v["a"]).union(*(toca.get(k, set()) for k in (d["i"] if d else [])))})
        for d in self.dictamenes:
            if d["df"]:
                salida.append({"id": "dof-" + (d["g"] or llano(d["t"])), "que": "dof", "f": d["df"], "t": d["t"], "u": d["du"] or d.get("dp", ""), "de": d["i"],
                               "toca": self._toca(d["t"]).union(*(toca.get(k, set()) for k in d["i"]))})
        return salida

    def quien(self, f):
        g = origen(f)
        n = nombre_natural(f["a"], self.propios)
        return n + (f" ({g})" if g and llano(g) not in llano(n) else "")

    def nombre(self, x):
        tipo, k = x.split(":", 1)
        if tipo == "tema":
            return "tema " + self.temas[k]
        return self.leyes[k] if tipo == "ley" else "iniciativa que pidió seguir"


# ---------------------------------------------------------------- la lista de cada quien

def sigue(c, d):
    """{«tema:salud», «ley:lgs», «ini:0399-1PO3-26»}. Se detiene si algo no existe: un error de dedo sería un aviso que nunca llega."""
    salida, mal = set(), []
    for campo, tipo, hay in (("temas", "tema", d.temas), ("leyes", "ley", d.leyes), ("iniciativas", "ini", {**d.por_clave, **d.minuta})):
        for k in c.get(campo, []):
            if k in hay:
                salida.add(f"{tipo}:{k}")
            else:
                cerca = difflib.get_close_matches(k, hay, 3)
                mal.append(f"no existe «{k}» en {campo}" + (f"; ¿{' o '.join(cerca)}?" if cerca else ""))
    if not salida and not mal:
        mal.append("la lista está vacía")
    if len(salida) > TOPE:
        mal.append(f"lleva {len(salida)} cosas y el tope es {TOPE}")
    if mal:
        raise ValueError("; ".join(mal))
    return salida


def novedades(d, lista_, memoria):
    """(avisos nuevos, memoria al día). Lo que ya había al agregar algo a la lista no se avisa."""
    antes, vistos = set(memoria.get("sigue", [])), set(memoria.get("vistos", []))
    suyos = [{**e, "por": e["toca"] & lista_} for e in d.eventos if e["toca"] & lista_]
    nuevos = [e for e in suyos if e["id"] not in vistos and e["toca"] & lista_ & antes]
    # lo visto no se borra nunca: si algo sale de la lista y vuelve, no se repite
    return nuevos, {"corte": d.corte, "sigue": sorted(lista_), "vistos": sorted(vistos | {e["id"] for e in suyos})}


# ---------------------------------------------------------------- el mensaje

def junta(nuevos):
    """Un asunto votado dos veces (general y reservas) va una vez, y sus iniciativas resueltas van debajo de él."""
    asuntos, sueltos, cubiertas = {}, [], set()
    for e in sorted(nuevos, key=lambda e: (e["f"], e["id"])):
        if e["que"] == "voto":
            v = e["voto"]
            a = asuntos.setdefault((v["d"] if v["d"] >= 0 else llano(v["a"]), v["f"]), {**e, "votos": [], "suyas": [], "por": set()})
            a["votos"].append(v)
            a["por"] |= e["por"]
    for e in nuevos:
        if e["que"] in ("voto", "dof"):
            continue
        a = next((a for a in asuntos.values() if e["k"] in a["de"]), None)
        if a:
            a["suyas"].append(e)
            cubiertas.add(e["id"])
    sueltos = [e for e in nuevos if e["que"] != "voto" and e["id"] not in cubiertas]
    return sorted([*asuntos.values(), *sueltos], key=lambda e: (SECCIONES.index(e["que"]), [-int(x) for x in (e["f"] or "0-0-0").split("-")], e["id"]))


def punto(s):
    return s if s.endswith((".", "?", "!")) else s + "."


def asunto(cosas):
    n = Counter()
    for e in cosas:
        for z in [e, *e.get("suyas", [])]:
            n[z["que"], z.get("quien") == MINUTA] += 1
    partes = []
    for q in SECCIONES:
        for m in (False, True):
            if k := n[q, m]:
                partes.append(f"{k} " + (QUE[q][k > 1] if q in QUE else f"{'minuta' if m else 'iniciativa'} {q.lower()}" if k == 1 else f"{'minutas' if m else 'iniciativas'} {q.lower()}s"))
    return "RastroMX: " + lista(partes) + " de su lista"


def totales(v):
    a, c, ab, solo, falta, _ = v["t"]
    return f"{a} a favor, {c} en contra, {ab} {'abstención' if ab == 1 else 'abstenciones'} y {solo + falta} sin votar"


def mensaje(c, d, nuevos):
    """(asunto, html para pegar en el correo, texto simple). Todo sale de los datos; nada se redacta sobre el contenido."""
    cosas = junta(nuevos)
    x, hoy = lambda s: escape(s, quote=True), date.fromisoformat(d.corte)
    limite = str(hoy - timedelta(VIEJO))
    h, t = [], []

    def p(s, plano=None, estilo=""):
        h.append(f'<p style="margin:0 0 10px;{estilo}">{s}</p>')
        t.append((plano if plano is not None else re.sub(r"<[^>]+>", "", s)) + "\n")

    p(x(c.get("saludo") or "Buen día:"), c.get("saludo") or "Buen día:")
    p("Esto es lo que se movió de su lista en la Cámara de Diputados.")
    for viejas in (False, True):
        grupo = [e for e in cosas if ((e["f"] or "0") < limite) == viejas]
        if viejas and grupo:
            p(f"<b>Visto apenas ahora, con fecha de hace más de {VIEJO} días</b>", f"VISTO APENAS AHORA, CON FECHA DE HACE MÁS DE {VIEJO} DÍAS",
              "margin-top:24px")
        for q in SECCIONES:
            de = [e for e in grupo if e["que"] == q]
            if de:
                h.append(f'<h3 style="margin:22px 0 8px;font-size:17px">{TITULO[q]}</h3>')
                t.append(TITULO[q].upper() + "\n")
            for e in de:
                detalle = [dia(e["f"], True) if e["f"] else "Sin fecha oficial"]
                if e.get("quien"):
                    detalle.append(e["quien"])
                pie = "Está en su lista por: " + lista(sorted({d.nombre(z) for z in e["por"]})) + "."
                enlace = lambda s, u: f'<a href="{x(u)}">{x(s)}</a>' if u else x(s)
                h.append(f'<div style="margin:0 0 16px"><b>{enlace(e["t"], e["u"])}</b><br>{x(". ".join(detalle))}.')
                t += [f"- {e['t']}", "  " + ". ".join(detalle) + "."]
                for v in e.get("votos", []):
                    u = f"{RASTRO}v/{v['id']}.html"
                    h.append(f"<br>{x(v['e'] or 'Votación')}: {enlace(totales(v), u)}.")
                    t += [f"  {v['e'] or 'Votación'}: {totales(v)}.", f"  {u}"]
                if not e.get("votos") and e["u"]:
                    t.append("  " + e["u"])
                if e.get("suyas"):
                    n = len(e["suyas"])
                    s = "Con este dictamen se resolvió una iniciativa de su lista:" if n == 1 else f"Con este dictamen se resolvieron {n} iniciativas de su lista:"
                    h.append(f'<br>{s}<ul style="margin:4px 0 4px;padding-left:20px">' + "".join(
                        f'<li>{enlace(punto(i["t"]), i["u"])} {x(i["quien"])}. {i["que"]}.</li>' for i in e["suyas"]) + "</ul>")
                    t.append("  " + s)
                    for i in e["suyas"]:
                        t += [f"    * {punto(i['t'])} {i['quien']}. {i['que']}.", f"      {i['u']}"]
                else:
                    h.append("<br>")
                h.append(f'<span style="color:#5f5f5b;font-size:13px">{x(pie)}</span></div>')
                t.append(f"  {pie}\n")
    if any(e["que"] == "Aprobada" or e.get("suyas") for e in cosas):
        p("«Aprobada» quiere decir que la aprobó la Cámara de Diputados, no que ya sea ley.", estilo="font-size:13px;color:#5f5f5b")
    p(f'Datos de la Cámara de Diputados, consultados el {dia(d.corte, True)}, reunidos por <a href="{RASTRO}">RastroMX</a>. '
      "Los temas son clasificación de RastroMX, no oficial. La Cámara a veces registra los cambios días después.",
      f"Datos de la Cámara de Diputados, consultados el {dia(d.corte, True)}, reunidos por RastroMX ({RASTRO}). "
      "Los temas son clasificación de RastroMX, no oficial. La Cámara a veces registra los cambios días después.", "font-size:13px;color:#5f5f5b")
    return asunto(cosas), "\n".join(h), "\n".join(t)


def pagina(c, titulo, cuerpo):
    """Para abrir en el navegador, leer, copiar y pegar en el correo."""
    x = escape
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Aviso para {x(c['cliente'])}</title>
<style>body{{margin:0;background:#efefec;color:#111;font:16px/1.5 Arial,sans-serif}}main{{max-width:680px;margin:0 auto;padding:20px 16px 40px}}
.hoja{{background:#fff;padding:24px;overflow-wrap:anywhere}}.hoja a{{color:#b3005f}}.fila{{display:flex;gap:12px;align-items:center;justify-content:space-between;margin:0 0 12px}}
.fila>div{{min-width:0}}button{{flex:none;min-height:44px;padding:0 16px;border:0;background:#111;color:#fff;font:bold 15px Arial,sans-serif;cursor:pointer}}
button:focus-visible{{outline:3px solid #e5007d;outline-offset:2px}}small{{color:#5f5f5b}}</style></head><body><main>
<p>Aviso para <b>{x(c['cliente'])}</b>. Léalo antes de mandarlo: nada se envía desde aquí.</p>
<div class="fila"><div><small>Asunto</small><br><b id="asunto">{x(titulo)}</b></div><button type="button" data-copia="asunto">Copiar asunto</button></div>
<div class="fila"><small>Mensaje</small><button type="button" data-copia="mensaje">Copiar mensaje</button></div>
<div class="hoja" id="mensaje">
{cuerpo}
</div></main><script>
document.querySelectorAll('[data-copia]').forEach(function(b){{ var t=b.textContent; b.onclick=function(){{
  var s=getSelection(), r=document.createRange(); r.selectNodeContents(document.getElementById(b.dataset.copia)); s.removeAllRanges(); s.addRange(r);
  var ok=document.execCommand('copy'); if(ok)s.removeAllRanges(); b.textContent=ok?'Copiado':'Cópielo con Ctrl+C'; setTimeout(function(){{ b.textContent=t; }},2500); }}; }});
</script></body></html>
"""


# ---------------------------------------------------------------- comandos

def guarda(ruta, texto):
    """Entero o nada: una memoria a medias repetiría o perdería avisos."""
    tmp = ruta.with_name(ruta.name + ".tmp")
    tmp.write_text(texto, encoding="utf-8")
    os.replace(tmp, ruta)


def libre(ruta):
    """Un segundo mensaje del mismo día no pisa al primero, que quizá no se ha mandado."""
    n, r = 2, ruta
    while r.exists():
        r = ruta.with_name(f"{ruta.stem}-{n}{ruta.suffix}")
        n += 1
    return r


def revisar(d, carpeta, desde=""):
    """Escribe los mensajes que toquen y dice qué pasó con cada cliente. Con `desde`, es un ensayo: no lee ni toca la memoria."""
    dicho, mal = [], 0
    rutas = sorted(r for r in Path(carpeta).glob("*.json") if not r.name.endswith(".vistos.json"))
    if not rutas:
        return [f"No hay listas en {carpeta}/. Cree una con «nuevo»."], 1
    for r in rutas:
        try:
            c = json.loads(r.read_text(encoding="utf-8"))
            l, m = sigue(c, d), r.with_name(r.stem + ".vistos.json")
            if desde:
                nuevos, memoria = [{**e, "por": e["toca"] & l} for e in d.eventos if e["toca"] & l and (e["f"] or "") >= desde], None
            else:
                primera = not m.exists()
                antes = {} if primera else json.loads(m.read_text(encoding="utf-8"))
                nuevos, memoria = novedades(d, l, antes)
                if primera:
                    dicho.append(f"{r.stem}: primera revisión. Desde hoy se avisa lo que cambie; {len(memoria['vistos'])} movimientos anteriores quedan como vistos.")
                elif mas := l - set(antes["sigue"]):
                    dicho.append(f"{r.stem}: se agregaron {len(mas)} a la lista; de eso se avisa lo que cambie desde hoy.")
            if nuevos:
                titulo, h, t = mensaje(c, d, nuevos)
                salida = libre(r.parent / "mensajes" / f"{r.stem}_{'ensayo_' if desde else ''}{d.corte}.html")
                salida.parent.mkdir(exist_ok=True)
                guarda(salida, pagina(c, titulo, h))
                guarda(salida.with_suffix(".txt"), f"Asunto: {titulo}\n\n{t}")
                dicho.append(f"{r.stem}: {titulo.removeprefix('RastroMX: ')}. Mensaje en {salida}")
            elif desde or not primera:
                dicho.append(f"{r.stem}: sin novedades.")
            if memoria:                      # al final: si algo falla antes, mañana se vuelve a intentar
                guarda(m, json.dumps(memoria, ensure_ascii=False, indent=1) + "\n")
        except (ValueError, KeyError) as e:   # la lista de uno no detiene a los demás
            mal = 1
            dicho.append(f"{r.stem}: NO SE REVISÓ: {e}")
    return dicho, mal


def buscar(d, texto):
    q = llano(texto).split()
    va = lambda s: all(p in llano(s) for p in q)
    return ([f"tema        {k}  {n}" for k, n in d.temas.items() if va(n)] + [f"ley         {k}  {n}" for k, n in d.leyes.items() if va(n)]
            + [f"iniciativa  {clave(f)}  {f['f']}  {f['s']}  {f['td'][:110]}" for f in reversed(d.filas) if va(f"{clave(f)} {f['t']} {f['a']}")][:20]
            + [f"minuta      {m['k']}  {m['f']}  {m['s']}  {m['t'][:110]}" for m in d.minutas if va(m["k"] + " " + m["t"])][:10])


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--sitio", default=".", type=Path)
    p.add_argument("--carpeta", default="clientes", type=Path)
    s = p.add_subparsers(dest="que", required=True)
    n = s.add_parser("nuevo")
    n.add_argument("archivo", help="nombre corto, sin espacios")
    n.add_argument("--nombre", required=True)
    for x in ("temas", "leyes", "iniciativas"):
        n.add_argument("--" + x, nargs="+", default=[])
    s.add_parser("buscar").add_argument("texto")
    s.add_parser("revisar").add_argument("--ensayo-desde", default="", type=lambda f: f and str(date.fromisoformat(f)), help="AAAA-MM-DD: muestra cómo se vería, sin tocar la memoria")
    a = p.parse_args(argv)
    d = Datos(a.sitio)
    if a.que == "buscar":
        print("\n".join(buscar(d, a.texto)) or "Nada con esas palabras.")
        return 0
    if a.que == "nuevo":
        if not re.fullmatch(r"[a-z0-9-]+", a.archivo):
            raise SystemExit("el nombre corto lleva solo minúsculas, números y guiones")
        c, ruta = {"cliente": a.nombre, "saludo": "Buen día:", "temas": a.temas, "leyes": a.leyes, "iniciativas": a.iniciativas}, a.carpeta / f"{a.archivo}.json"
        if ruta.exists():
            raise SystemExit(f"{ruta} ya existe; edítelo a mano")
        try:
            sigue(c, d)
        except ValueError as e:
            raise SystemExit(str(e))
        a.carpeta.mkdir(exist_ok=True)
        guarda(ruta, json.dumps(c, ensure_ascii=False, indent=2) + "\n")
        print(f"Lista en {ruta}. Corra «revisar» para empezar a contar.")
        return 0
    atraso = (date.today() - date.fromisoformat(d.corte)).days
    if atraso >= ATRASO:
        print(f"OJO: los datos son del {d.corte}, hace {atraso} días. Baje los nuevos (git pull) antes de confiar en un «sin novedades».")
    dicho, mal = revisar(d, a.carpeta, a.ensayo_desde)
    print("\n".join(dicho))
    return mal


if __name__ == "__main__":
    raise SystemExit(main())
