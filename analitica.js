/* Google Analytics, solo para quien acepta. Lo carga rastro.js cuando las cuentas están encendidas.
   No recibe qué se busca, qué ficha se abre ni quién tiene la sesión: solo la página, sin lo que va después de «?», y unas cuantas acciones.
   Corre en medicion.html, dentro de un marco, porque Analytics lee por su cuenta la dirección completa de la página donde está. */
const DECIDIO = "rastromx-analitica", SITIO = "rastromx.com", ACCIONES = /^(exportar-csv|descargar-imagen|compartir-enlace|datos-[a-z_]+)$/;
const lee = k => { try { return localStorage.getItem(k); } catch { return null; } };
const LOCAL = ["localhost", "127.0.0.1"].includes(location.hostname) && lee("rastromx-simulador") === "1";
const no = () => (!LOCAL && (location.hostname !== SITIO || navigator.webdriver)) || navigator.globalPrivacyControl || navigator.doNotTrack === "1" || lee("rastromx-no-contar") === "1";
let id, lista = false, base, marco, espera = [];

function manda(evento, datos) { const m = { rastromx: 1, evento, datos, base }; espera ? espera.push(m) : marco.contentWindow.postMessage(m, location.origin); }
function enciende() {
  if (lista || no()) return; lista = true;
  let de = ""; try { const u = new URL(document.referrer); if (u.origin !== location.origin) de = u.origin + "/"; } catch { /* sin origen */ }
  const campana = /[?&]de=([a-z0-9-]{1,30})(?:&|$)/.exec(location.search);
  base = { page_location: location.origin + location.pathname + (campana ? `?utm_source=${campana[1]}&utm_medium=enlace` : ""), page_title: location.pathname.split("/").pop().replace(".html", "") || "inicio", page_referrer: de };
  marco = document.createElement("iframe"); marco.hidden = true; marco.title = "Medición"; marco.referrerPolicy = "no-referrer"; marco.src = "medicion.html#" + id;
  addEventListener("message", e => { if (e.source !== marco.contentWindow || e.origin !== location.origin || e.data?.rastromx !== "listo" || !espera) return; const l = espera; espera = null; l.forEach(m => marco.contentWindow.postMessage(m, location.origin)); });
  document.body.append(marco); manda("");
  const m = window.medir; if (m) { const antes = m.accion; m.accion = n => { antes(n); if (ACCIONES.test(n)) evento(n.replace(/-/g, "_")); }; }
}
export function evento(nombre, datos) { if (lista && lee(DECIDIO) === "si") manda(nombre, datos); }

/* Al decir que no, o arrepentirse, se borran las cookies de Analytics y se recarga para que no quede nada andando */
function decide(si) {
  try { localStorage.setItem(DECIDIO, si ? "si" : "no"); } catch { /* sin guardar: vuelve a preguntar */ }
  document.getElementById("permiso")?.remove();
  if (si) return enciende();
  document.cookie.split(";").map(c => c.split("=")[0].trim()).filter(c => /^_ga/.test(c)).forEach(c => { for (const d of ["", "; domain=." + location.hostname]) document.cookie = c + "=; path=/; max-age=0" + d; });
  if (lista) location.reload();
}
export function pregunta() {
  if (document.getElementById("permiso")) return;
  const d = document.createElement("section"); d.id = "permiso"; d.setAttribute("aria-label", "Permiso para medir el uso");
  d.innerHTML = `<style>#permiso{position:fixed;z-index:60;left:16px;bottom:16px;width:min(440px,calc(100vw - 32px));box-sizing:border-box;background:#fff;color:#111;border:3px solid #111;border-radius:16px;padding:16px 18px;font:400 16px/1.45 var(--texto,H),sans-serif}#permiso p{margin:0 0 12px}#permiso a{color:inherit}#permiso div{display:flex;gap:10px}#permiso button{flex:1;min-height:44px;border:3px solid #111;border-radius:99px;background:#fff;color:#111;font:inherit;font-weight:700;cursor:pointer}#permiso button:hover{background:#111;color:#fff}@media(max-width:767px){body:has(.vistas) #permiso{bottom:calc(78px + env(safe-area-inset-bottom))}}</style>
    <p>¿Nos ayudas a mejorar? Usaríamos cookies de Google Analytics para saber qué partes del sitio se usan. No incluye lo que buscas ni lo que sigues. <a href="metodologia.html#privacidad">Privacidad</a></p><div><button type="button">No, gracias</button><button type="button">Aceptar</button></div>`;
  const [n, s] = d.querySelectorAll("button"); n.onclick = () => decide(false); s.onclick = () => decide(true); document.body.append(d);
}
export function arranca(cual) {
  id = cual; if (no()) return;
  const ya = lee(DECIDIO); if (ya === "si") enciende(); else if (ya !== "no") pregunta();
}
