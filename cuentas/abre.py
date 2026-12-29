"""Abre las cuentas a todo el público. Se corre una vez, cuando esté el domicilio de quien responde:

    python3 cuentas/abre.py "Nombre completo"

El domicilio NO va en el repositorio, que es público y guarda historial. Se escribe en la consola de Firebase, en
Firestore: colección publico, documento responsable, campo domicilio (texto). La página lo pide al tocar «Ver domicilio»
y se cambia ahí mismo, sin publicar nada. Antes hay que publicar cuentas/firestore.rules.

Cambia Avisos y Privacidad en metodologia.html y la entrada de datos.html, y pone ENCENDIDAS=true en rastro.js.
Con --sitio se prueba sobre una copia. El aviso conviene que lo revise un abogado antes de publicarlo."""
import argparse
import html
import json
import re
import urllib.request
from datetime import date
from pathlib import Path

DOMICILIO = "https://firestore.googleapis.com/v1/projects/rastromx/databases/(default)/documents/publico/responsable"
MESES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()

AVISOS = """<section id="avisos"><h2>Avisos</h2><p>Con «Seguir» puedes enterarte de lo que pasa con un tema, una ley o una diputación. Hay tres formas:</p><p><b>Por correo, con tu cuenta gratis.</b> Al seguir algo se activa el resumen semanal, con las novedades de todo lo que sigues y guardaste. Llega los lunes, si hubo votaciones la semana anterior. Se apaga en el mismo cuadro de «Seguir», en Mi Rastro o desde cada correo, y no se vuelve a activar solo.</p><p><b>En Mi Rastro.</b> Marca como nuevo lo que no estaba en tu visita anterior, que es la del último día que entraste. También te dice si cambió el estatus de las iniciativas que guardaste. Lo ves en todos los aparatos donde entres.</p><p><b>En una app de noticias, sin cuenta.</b> Es un enlace RSS: se agrega en una app que los lea y ella muestra cada novedad.</p><p>Avisa de iniciativas nuevas, aprobadas, desechadas y retiradas. En las diputaciones, también de sus votos y licencias. Todo viene de los datos oficiales y cada aviso enlaza a su ficha.</p><p>Los avisos salen cuando se actualizan los datos del sitio. Si la Cámara registra algo días después, llega con la fecha en que lo vimos y el texto dice la fecha oficial. No sustituyen a la Gaceta ni al Diario Oficial.</p></section>"""

# {visitas} es lo que ya decía de GoatCounter, con su botón: se conserva tal cual
PRIVACIDAD = """<section id="privacidad"><h2>Aviso de privacidad</h2><p>Buscar y consultar RastroMX no pide cuenta, y el sitio no tiene anuncios. La cuenta es gratis y sirve para seguir temas, guardar iniciativas y descargar los datos en CSV.</p><p><b>Quién responde por tus datos:</b> {nombre}. Escribe a <a href="mailto:hola@rastromx.com">hola@rastromx.com</a>.</p><p data-nosnippet><b>Domicilio:</b> <span id="domi" role="status"><button type="button" id="verDomi" style="font-family:inherit;font-size:16px;font-weight:600;min-height:44px;padding:8px 20px;border:3px solid #111;border-radius:999px;background:#fff;color:#111;cursor:pointer">Ver domicilio</button></span><noscript> pídelo a hola@rastromx.com.</noscript></p>{codigo}<p><b>Qué guardamos si creas una cuenta:</b> tu correo; el nombre y la foto de tu perfil de Google, que no usamos; lo que sigues y guardas, con tus notas y carpetas; si quieres recibir correos, y las fechas en que creaste la cuenta y entraste por última vez.</p><p><b>Para qué:</b> para darte los servicios de tu cuenta. El resumen semanal por correo se activa cuando sigues un tema, una ley o una diputación, y te lo decimos en ese momento. También puedes pedirlo sin seguir nada. Lo apagas cuando quieras y no se vuelve a activar solo.</p><p><b>Lo que sigues y anotas es privado.</b> Podría dar idea de tus opiniones políticas, que la ley protege como dato sensible. Lo usamos solo para mostrártelo y para avisarte por correo, si lo tienes activado. No lo vendemos, no lo compartimos y no hacemos perfiles con él. Otras personas no pueden verlo; quien administra RastroMX solo lo consultaría para resolver una falla o algo que nos pidas. Al crear tu cuenta nos das permiso para guardarlo.</p><p><b>Dónde está:</b> en Firebase, un servicio de Google que lo guarda por encargo nuestro, en servidores que pueden estar fuera de México.</p><p><b>Si entras con un enlace por correo:</b> lo envía Brevo, por encargo nuestro, desde un servicio que corre en Cloudflare. Brevo recibe tu correo y registra si el mensaje llegó, si lo abriste y si tocaste el enlace.</p><p><b>Si recibes el resumen semanal:</b> también lo envía Brevo, con esos mismos registros. El correo menciona novedades de lo que sigues y guardaste; tus notas y carpetas no se incluyen. Puedes darte de baja desde cada correo o en Mi Rastro.</p><p><b>Tus derechos:</b> en <a href="mi-rastro.html">Mi Rastro</a> ves y cambias lo que guardaste, y «Borrar mi cuenta» lo elimina. Las copias de respaldo de Google pueden tardar más en borrarse. Para acceder a tus datos, corregirlos, cancelarlos, oponerte a su uso o retirar tu permiso, escríbenos desde el correo de tu cuenta: respondemos en un máximo de 20 días hábiles.</p><p><b>Qué se queda en tu equipo:</b> lo que escribes en el buscador, tu estado, tu municipio y la sección de tu credencial. No se mandan a la medición de visitas.</p>{visitas}<p><b>Google Analytics, solo si aceptas:</b> usa cookies para saber qué partes del sitio se usan. No le mandamos lo que buscas, las fichas que abres, tu correo ni lo que sigues. Cambias tu decisión en Mi Rastro, en «Permiso de medición».</p><p><b>Cambios:</b> si este aviso cambia, lo diremos aquí con su fecha. Última actualización: {fecha}.</p></section>"""


CODIGO = """<script>document.getElementById('verDomi').onclick=function(){ var s=document.getElementById('domi'); s.textContent='Cargando…';
fetch('%s',{cache:'no-store'}).then(function(r){ return r.json(); }).then(function(d){ s.textContent=d.fields.domicilio.stringValue; })
.catch(function(){ s.textContent='no se pudo cargar. Inténtalo más tarde o pídelo a hola@rastromx.com.'; }); };</script>""" % DOMICILIO


def hay_domicilio() -> bool:
    """Que el domicilio ya se pueda leer. No lo muestra."""
    try:
        with urllib.request.urlopen(DOMICILIO, timeout=20) as r:
            return len(json.load(r)["fields"]["domicilio"]["stringValue"].split()) >= 4
    except (OSError, KeyError, ValueError):
        return False


def abre(sitio: Path, nombre: str, dia: date) -> None:
    if len(nombre.split()) < 2 or re.search(r"[\[\]<>]", nombre):
        raise SystemExit("Falta el nombre completo")

    def cambia(archivo: str, patron: str, nuevo) -> None:
        a = sitio / archivo
        texto, n = re.subn(patron, nuevo, a.read_text(encoding="utf-8"), flags=re.S)
        if n != 1:
            raise SystemExit(f"{archivo}: se esperaba encontrar una vez «{patron[:50]}» y salió {n}")
        listos[a] = texto
        # se escribe al final, para no dejar el sitio a medias si algo no cuadra

    listos: dict[Path, str] = {}

    def privacidad(m):
        visitas = re.search(r'<p id="mide" hidden>.*?</p><p id="mideB" hidden>.*?</p>', m.group(0), re.S)
        if not visitas:
            raise SystemExit("metodologia.html: no está el párrafo del conteo de visitas")
        return PRIVACIDAD.format(nombre=html.escape(nombre), codigo=CODIGO, visitas=visitas.group(0),
                                 fecha=f"{dia.day} de {MESES[dia.month - 1]} de {dia.year}")

    cambia("metodologia.html", r'<section id="avisos">.*?</section>(?P<medio>.*?)<section id="privacidad">.*?</section>',
           lambda m: AVISOS + m.group("medio") + privacidad(m))
    cambia("datos.html", r"Descárgalas gratis, sin registro\.", "Descárgalas gratis, con tu cuenta.")
    cambia("rastro.js", r"ENCENDIDAS=false", "ENCENDIDAS=true")
    for a, texto in listos.items():
        a.write_text(texto, encoding="utf-8")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("nombre")
    p.add_argument("--sitio", type=Path, default=Path(__file__).parent.parent)
    p.add_argument("--fecha", type=date.fromisoformat, default=date.today())
    o = p.parse_args()
    if o.sitio.resolve() == Path(__file__).resolve().parent.parent and not hay_domicilio():
        raise SystemExit("El domicilio todavía no se puede leer en Firebase: falta escribirlo o publicar las reglas")
    abre(o.sitio, o.nombre, o.fecha)
