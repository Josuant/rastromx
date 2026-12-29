/* Mi Rastro: lo que sigues, lo que guardaste y, si hay cuentas, entrar y salir */
import * as C from "./cuenta.js";
import { evento, pregunta } from "./analitica.js";
const R = window.Rastro, $ = i => document.getElementById(i), PAGINA = 20;
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => "&#" + c.charCodeAt(0) + ";");
const MES = "ene feb mar abr may jun jul ago sep oct nov dic".split(" "), fecha = f => { const [a, m, d] = f.split("-"); return `${+d} ${MES[m - 1]} ${a}`; };
const TIPO = { tema: "Tema", ley: "Ley", diputado: "Diputación" };
const QUIERO = "rastromx-quiero", esSeguir = () => R.esSigo(R.quiso());
// Al entrar para seguir algo, la casilla ya viene marcada: "s" la dejó así, "n" la quitó. "1", la marcó por su cuenta
const quiero = () => { const c = $("quiero"), v = !c ? "" : esSeguir() ? c.checked ? "s" : "n" : c.checked ? "1" : ""; v ? localStorage.setItem(QUIERO, v) : localStorage.removeItem(QUIERO); };
const PIDE = { 1: { semana: true }, s: { sigue: true }, n: { avisos: true } };
let carpeta = "", ver = PAGINA, vuelta = 0, yo = null, correo = null;
const cosas = (n, una, varias) => n.toLocaleString("es-MX") + " " + (n === 1 ? una : varias);

const pedidos = {};
const trae = ruta => pedidos[ruta] ||= fetch(ruta).then(r => { if (!r.ok) throw r.status; return r.text(); }).catch(e => { delete pedidos[ruta]; throw e; });
const avisos = x => trae(`avisos/${x.t}/${x.k}.xml`).then(R.avisosDe).catch(() => null);
const pagina = k => "i/" + encodeURIComponent(k.replace(/\//g, "_")) + ".html";
// El estatus de hoy, y su fecha si la tiene: [«Aprobada», «10/12/2026»]. Sale de la página ligera de cada iniciativa
const estatus = k => trae(pagina(k)).then(t => [...new DOMParser().parseFromString(t, "text/html").querySelectorAll("dt")].find(d => d.textContent.startsWith("Estatus"))?.nextElementSibling?.textContent.trim().split(", ") || null).catch(() => null);

function deAviso(i, nuevo) {
  const m = /^(Nueva|Aprobada|Desechada|Retirada): ([\s\S]+)$/.exec(i.t);
  let u; try { u = new URL(i.u); u = /(^|\.)rastromx\.com$/.test(u.hostname) ? "." + u.pathname + u.search : "./"; } catch { u = "./"; }
  return `<li${nuevo ? ' class="nv"' : ""}><small>${nuevo ? '<b class="nu">Nuevo</b> ' : ""}${fecha(i.f)}${m ? ", " + (m[1] === "Nueva" ? "presentada" : m[1].toLowerCase()) : ""}</small><a href="${esc(u)}">${esc(m ? m[2] : i.t)}</a></li>`;
}
async function pintaSigo() {
  const l = R.sigo(), hoy = R.hoy(), av = await Promise.all(l.map(avisos)), m = R.sigo();
  if (JSON.stringify(m.map(x => x.t + x.k)) !== JSON.stringify(l.map(x => x.t + x.k))) return pintaSigo();
  let tot = 0;
  const T = m.map((x, i) => { const n = av[i] ? R.visita(x, av[i], hoy) : []; tot += n.length; return { x, l: av[i], n }; });
  R.escribe(R.SIGO, m);
  T.sort((a, b) => b.n.length - a.n.length || a.x.n.localeCompare(b.x.n, "es"));
  $("siC").innerHTML = T.length ? '<div class="tj">' + T.map(({ x, l, n }) => {
    const va = `./?${x.t}=${encodeURIComponent(x.k)}`, li = !l ? [] : (n.length ? n : l).slice(0, 3);
    return `<article><small>${TIPO[x.t]}</small><h3><a href="${esc(va)}">${esc(x.n)}</a></h3><p class="qe">${!l ? "No se pudieron cargar sus novedades. Recarga la página." : n.length ? `<b>${n.length === l.length ? "Al menos " : ""}${cosas(n.length, "novedad", "novedades")}</b> desde el ${fecha(x.p)}` : x.p ? `Sin novedades desde el ${fecha(x.p)}. Lo más reciente:` : "Lo sigues desde hoy. Lo más reciente:"}</p>`
      + (li.length ? `<ul class="via">${li.map(i => deAviso(i, n.includes(i))).join("")}</ul>` : "")
      + `<div class="ac"><a class="li" href="${esc(va)}">Ver todo<span class="vh"> de ${esc(x.n)}</span></a><button class="li" data-deja="${x.t}/${esc(x.k)}">Dejar de seguir<span class="vh"> ${esc(x.n)}</span></button></div></article>`;
  }).join("") + "</div>" : '<div class="va"><p>Todavía no sigues nada. Abre un tema, una ley o a tu diputación y toca «Seguir»: aquí verás lo nuevo cada vez que vuelvas.</p><div class="bo"><a class="b" href="./?vista=temas">Elegir temas</a><a class="b c" href="./?vista=diputados">Buscar a mi diputación</a></div></div>';
  return tot;
}
async function pintaGuardadas() {
  const mia = ++vuelta, todas = R.guardadas(), cs = [...new Set(todas.map(x => x.c).filter(Boolean))].sort((a, b) => a.localeCompare(b, "es"));
  if (carpeta && !cs.includes(carpeta)) carpeta = "";
  $("guF").hidden = !cs.length;
  $("guF").innerHTML = ["", ...cs].map(c => `<button type="button" data-c="${esc(c)}" aria-pressed="${c === carpeta}">${esc(c || "Todas")} (${todas.filter(x => !c || x.c === c).length})</button>`).join("");
  if (!todas.length) { $("guC").innerHTML = '<div class="va"><p>Cuando abras una iniciativa, toca «Guardar». Aquí le puedes poner una nota y te diremos si cambia su estatus.</p><div class="bo"><a class="b" href="./?vista=todas">Buscar iniciativas</a></div></div>'; return 0; }
  const hoy = new Map(await Promise.all(todas.map(async x => [x.k, await estatus(x.k)])));
  if (mia !== vuelta) return 0;                          // ya hay otra más reciente en camino
  const cambio = x => hoy.get(x.k) && hoy.get(x.k)[0] !== x.s;
  const l = todas.filter(x => !carpeta || x.c === carpeta).sort((a, b) => !!cambio(b) - !!cambio(a));
  $("guC").innerHTML = '<ul class="gu">' + l.slice(0, ver).map(x => {
    const [s, f] = hoy.get(x.k) || [], k = esc(x.k);
    return `<li data-k="${k}"><h3><a href="./?ficha=${encodeURIComponent(x.k)}">${esc(x.t)}</a></h3><p class="es ${esc(s || x.s)}"><i></i>${esc(s || x.s)}</p>`
      + (cambio(x) ? `<p class="cb"><b class="nu">Cambió</b> De ${esc(x.s.toLowerCase())} a ${esc(s.toLowerCase())}${f ? " el " + fecha(f.split("/").reverse().join("-")) : ""}. <button class="li" data-visto="${esc(s)}">Entendido</button></p>` : !s ? '<p class="cb">No pudimos consultar su estatus de hoy; este es el de cuando la guardaste.</p>' : "")
      + (x.n ? `<p class="no">${esc(x.n)}</p>` : "")
      + `<details><summary>${x.n || x.c ? "Editar nota y carpeta" : "Agregar nota o carpeta"}</summary><form><label>Nota<textarea name="n" rows="3" maxlength="600">${esc(x.n)}</textarea></label><label>Carpeta<input name="c" maxlength="40" list="cs" autocomplete="off" placeholder="Por ejemplo: Reportaje de agua" value="${esc(x.c)}"></label><div class="bo"><button class="b" style="margin-top:12px">Guardar</button></div></form></details>`
      + `<div class="ac"><small style="align-self:center">Guardada el ${fecha(x.d || R.hoy())}</small><button class="li" data-quita>Quitar<span class="vh">: ${esc(x.t)}</span></button></div></li>`;
  }).join("") + "</ul>" + (l.length > ver ? `<p class="bo" style="margin-top:20px"><button class="b c" id="mas">Ver ${Math.min(PAGINA, l.length - ver)} más</button></p>` : "") + `<datalist id="cs">${cs.map(c => `<option value="${esc(c)}">`).join("")}</datalist>`;
  return todas.filter(cambio).length;
}
async function pinta() {
  $("mio").hidden = !yo;
  if (!yo) { const q = R.quiso(); $("saludo").textContent = C.HAY ? q ? q.csv ? "Para descargar el CSV, crea tu cuenta gratis o entra." : `Para ${q.n ? "seguir" : "guardar"} «${q.n || q.t}», crea tu cuenta gratis o entra.` : "Entérate de lo que te importa en la Cámara de Diputados." : "Esta parte de RastroMX abre pronto. Mientras tanto, puedes buscar y consultar todo sin cuenta."; return; }
  const [a, b] = await Promise.all([pintaSigo(), pintaGuardadas()]), n = R.sigo().length, g = R.guardadas().length;
  $("saludo").innerHTML = !n && !g ? "Junta en un solo lugar lo que te importa de la Cámara de Diputados." :
    a || b ? "Hay " + [a && `<b>${cosas(a, "novedad", "novedades")}</b> en lo que sigues`, b && `<b>${cosas(b, "cambio", "cambios")}</b> en lo que guardaste`].filter(Boolean).join(" y ") + "." : "Sin novedades desde tu última visita.";
}

/* ---- Guardadas y seguidos ---- */
const enfoca = i => $(i).focus({ preventScroll: true });
$("siC").addEventListener("click", async e => {
  const b = e.target.closest("[data-deja]"); if (!b) return;
  R.escribe(R.SIGO, R.sigo().filter(x => x.t + "/" + x.k !== b.dataset.deja)); R.avisa(); await pinta(); enfoca("siT");
});
$("guF").addEventListener("click", async e => { const b = e.target.closest("[data-c]"); if (!b) return; carpeta = b.dataset.c; ver = PAGINA; await pintaGuardadas(); $("guF").querySelector("[aria-pressed=true]")?.focus(); });
$("guC").addEventListener("click", async e => {
  const li = e.target.closest("li[data-k]"), k = li?.dataset.k;
  if (e.target.id === "mas") { const n = ver; ver += PAGINA; await pintaGuardadas(); $("guC").querySelectorAll("li h3 a")[n]?.focus(); }
  else if (e.target.closest("[data-quita]")) { R.cambiaGuardada({ k }, false); await pinta(); enfoca("guT"); }
  else if (e.target.closest("[data-visto]")) { R.anota(k, { s: e.target.closest("[data-visto]").dataset.visto }); await pinta(); enfoca("guT"); }
});
$("guC").addEventListener("submit", async e => {
  e.preventDefault(); const k = e.target.closest("li").dataset.k, f = new FormData(e.target);
  R.anota(k, { n: f.get("n").trim(), c: f.get("c").trim().replace(/\s+/g, " ") }); await pintaGuardadas(); $("guC").querySelector(`li[data-k="${CSS.escape(k)}"] summary`)?.focus();
});

$("mide").addEventListener("click", pregunta);

/* ---- Cuenta ---- */
const G = '<svg width="20" height="20" viewBox="0 0 48 48" aria-hidden="true"><path fill="#EA4335" d="M24 9.500c3.500 0 6.700 1.200 9.200 3.600l6.900-6.900C35.900 2.400 30.500 0 24 0 14.600 0 6.500 5.400 2.600 13.200l8 6.200C12.400 13.700 17.700 9.500 24 9.500z"/><path fill="#4285F4" d="M47 24.600c0-1.600-.2-3.100-.4-4.600H24v9h12.900c-.6 3-2.300 5.500-4.800 7.200l7.700 6C44.400 38 47 31.800 47 24.600z"/><path fill="#FBBC05" d="M10.500 28.600c-.5-1.500-.8-3-.8-4.600s.3-3.100.8-4.600l-8-6.200C.9 16.500 0 20.100 0 24s.9 7.500 2.600 10.800l7.900-6.200z"/><path fill="#34A853" d="M24 48c6.500 0 11.900-2.100 15.900-5.800l-7.700-6c-2.200 1.400-4.900 2.300-8.200 2.300-6.300 0-11.600-4.200-13.500-9.900l-8 6.200C6.500 42.600 14.600 48 24 48z"/></svg>';
const FALLA = { "auth/popup-closed-by-user": "Se cerró la ventana de Google antes de terminar.", "auth/cancelled-popup-request": "", "auth/popup-blocked": "Tu navegador bloqueó la ventana de Google. Permite las ventanas emergentes" + (R.CORREO ? " o entra con tu correo." : " e inténtalo otra vez."),
  "auth/invalid-action-code": "Ese enlace ya se usó o venció. Pide otro.", "auth/expired-action-code": "Ese enlace ya venció. Pide otro.", "auth/invalid-email": "Revisa el correo: no parece completo.", "auth/quota-exceeded": "Hoy ya no podemos mandar más enlaces por correo. Entra con Google o inténtalo mañana.",
  "auth/requires-recent-login": "Por seguridad, para borrar la cuenta sal, vuelve a entrar y bórrala enseguida.", "auth/network-request-failed": "No hay conexión. Inténtalo otra vez.",
  "auth/operation-not-allowed": "Por ahora no se puede entrar de esta forma. " + (R.CORREO ? "Prueba con la otra opción." : "Inténtalo más tarde."), "auth/too-many-requests": "Hubo muchos intentos seguidos. Espera unos minutos y vuelve a intentarlo." };
const falla = e => {
  const clave = String(e?.code || "").replace(/^auth\//, ""), m = FALLA[e?.code] ?? (yo ? "No se pudo guardar en tu cuenta. Inténtalo otra vez." : "No se pudo entrar. Inténtalo otra vez.") + (clave ? ` (Error: ${clave})` : "");
  $("cuMal").classList.remove("bien"); $("cuMal").textContent = m; if (m) $("cuMal").scrollIntoView({ block: "center" });
};
async function intenta(boton, hace) { boton.disabled = true; $("cuMal").textContent = ""; try { await hace(); } catch (e) { if ($("cuMal")) falla(e); } finally { boton.disabled = false; } }

function pintaCuenta(di = "") {
  if (!C.HAY) return;
  $("cuenta").hidden = $("entrar").hidden = $("mide").hidden = false; $("entrar").textContent = yo ? "Mi cuenta" : "Entrar";
  if (yo) {
    $("cuT").textContent = "Tu cuenta";
    $("cuC").innerHTML = `<div class="caja"><div><p>Entraste como <b>${esc(yo.correo)}</b>.</p><p class="av">Lo que sigues y guardas aparece en todos los aparatos donde entres.</p><div class="ac"><button class="li" id="sal">Salir de este aparato</button><button class="li" id="borra">Borrar mi cuenta</button></div></div>
      <div><h3>Resumen por correo</h3><label class="pr"><input type="checkbox" name="semana"${correo?.semana ? " checked" : ""}>Quiero el resumen de cada semana</label><p class="av">Qué se votó y qué hay de nuevo en lo que sigues y guardaste. Llega los lunes, si hubo votaciones la semana anterior.</p></div></div><p class="mal${di ? " bien" : ""}" id="cuMal" role="alert">${esc(di)}</p>`;
  } else {
    const n = R.sigo().length, g = R.guardadas().length, ya = [n && cosas(n, "cosa que sigues", "cosas que sigues"), g && cosas(g, "iniciativa guardada", "iniciativas guardadas")].filter(Boolean).join(" y ");
    $("cuT").textContent = "Crea tu cuenta gratis o entra";
    $("cuC").innerHTML = `<div class="caja"><div><ul class="ga"><li><b>Sigue lo que te importa.</b> Temas, leyes y diputaciones: ves juntas las novedades desde tu última visita.</li><li><b>Guarda iniciativas.</b> Te decimos si las aprueban, desechan o retiran.</li><li><b>Organízalas.</b> Con notas y carpetas privadas.</li><li><b>Descarga los datos.</b> En CSV, para abrirlos en Excel.</li><li><b>Llévalo contigo.</b> Lo mismo en tu celular y en tu computadora.</li></ul>${ya ? `<p class="ya">En este navegador ya tienes ${ya}. Al entrar pasan a tu cuenta.</p>` : ""}</div>
      <div><p class="mal${di ? " bien" : ""}" id="cuMal" role="alert">${esc(di)}</p><label class="pr"><input type="checkbox" id="quiero"${esSeguir() ? " checked" : ""}>${esSeguir() ? "Recibir sus novedades por correo, en el resumen de los lunes" : "Quiero el resumen semanal por correo"}</label><button class="b c" id="google">${G}Continuar con Google</button>${R.CORREO ? `<p class="o">o recibe un enlace para entrar, sin contraseña:</p><form id="enlace"><label>Correo electrónico<input type="email" name="correo" required autocomplete="email" value="${esc(C.correoPedido())}"></label><button class="b">Enviarme el enlace</button></form>` : ""}<p class="av">Guardamos tu correo y lo que elijas seguir y guardar. Puedes borrar todo cuando quieras. Al continuar aceptas el <a href="metodologia.html#privacidad">aviso de privacidad</a>.</p></div></div><p class="av">Buscar y consultar RastroMX sigue abierto, sin cuenta.</p>`;
  }
}
async function entro(u, por) { yo = u; evento(u.nueva ? "sign_up" : "login", { method: por }); const p = R.cumple(), q = localStorage.getItem(QUIERO); localStorage.removeItem(QUIERO); try { correo = await C.sincroniza(PIDE[q]); pintaCuenta(); } catch (e) { pintaCuenta(); falla(e); $("cuT").focus(); return pinta(); } await pinta(); $("saludo").insertAdjacentHTML("afterbegin", `Entraste como <b>${esc(u.correo)}</b>. ${p?.csv ? `<a href="${esc(p.u)}">Volver a descargar el CSV</a>. ` : p ? `Ya ${p.que} <a href="${esc(p.u)}">${esc(p.n)}</a>${p.que === "sigues" && correo?.semana ? " y te llegará por correo" : ""}. ` : ""}`); scrollTo(0, 0); }
$("cuenta").addEventListener("pointerover", () => { if (!yo) C.prepara().catch(() => {}); }, { once: true });
$("cuenta").addEventListener("focusin", () => { if (!yo) C.prepara().catch(() => {}); }, { once: true });
$("cuenta").addEventListener("click", e => {
  const b = e.target.closest("button"); if (!b) return;
  if (b.id === "google") intenta(b, async () => { quiero(); return entro(await C.conGoogle(), "google"); });
  if (b.id === "sal") intenta(b, async () => { await C.sal(); yo = correo = null; pintaCuenta("Saliste. En este aparato ya no queda nada; en tu cuenta sigue todo."); await pinta(); enfoca("cuT"); });
  if (b.id === "borra" && confirm("Se borrarán tu cuenta y lo que sigues y guardaste, también en este aparato. En otros donde hayas entrado puede quedar una copia. No se puede deshacer. ¿Borrar?")) intenta(b, async () => { await C.borra(); yo = correo = null; pintaCuenta("Se borró tu cuenta con todos sus datos."); await pinta(); enfoca("cuT"); });
});
$("cuenta").addEventListener("change", e => { if (e.target.type === "checkbox" && yo) { const x = e.target; intenta(x, async () => { try { correo = await C.sincroniza({ [x.name]: x.checked }); } catch (f) { x.checked = !x.checked; throw f; } }); } });
$("cuenta").addEventListener("submit", e => {
  e.preventDefault(); const c = new FormData(e.target).get("correo").trim(), b = e.target.querySelector("button");
  if (e.target.dataset.confirma) return intenta(b, async () => entro(await C.conEnlace(c), "correo"));
  intenta(b, async () => { quiero(); await C.mandaEnlace(c); $("cuC").innerHTML = `<div class="caja" style="display:block"><p><b>Te mandamos un enlace a ${esc(c)}.</b> Ábrelo en este mismo navegador para entrar. Si no llega en unos minutos, revisa el correo no deseado.</p></div><p class="mal" id="cuMal"></p>`; $("cuT").textContent = "Revisa tu correo"; enfoca("cuT"); });
});
async function arranca() {
  if (!C.HAY) return pinta();
  if (!R.dentro()) { pintaCuenta(); pinta(); }
  try {
    if (await C.esEnlace()) {
      const c = C.correoPedido(); if (c) return await entro(await C.conEnlace(c), "correo");
      $("cuT").textContent = "Confirma tu correo"; setTimeout(() => $("cuT").focus());
      $("cuC").innerHTML = '<div class="caja" style="display:block"><form data-confirma="1"><label>El correo donde recibiste el enlace<input type="email" name="correo" required autocomplete="email"></label><button class="b">Entrar</button></form></div><p class="mal" id="cuMal" role="alert"></p>'; return;
    }
    const u = await C.sesion(); if (u) { yo = u; pintaCuenta(); pinta(); correo = await C.sincroniza(); } pintaCuenta(); await pinta();
  } catch (e) { if (!$("cuMal")) pintaCuenta(); falla(e); if (!yo) pinta(); }
}
arranca();
