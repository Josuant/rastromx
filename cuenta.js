/* Cuentas: entrar con Google o con un enlace al correo, y tener lo mismo en todos los aparatos.
   Se encienden con ENCENDIDAS, en rastro.js. firebase.js se baja únicamente cuando alguien va a entrar. */
const R = window.Rastro, { CONFIG, PRUEBA } = R;
export const HAY = R.HAY;
const BASE = "rastromx-base", CORREO = "rastromx-correo";
let F, auth, bd, listo;

function carga() {
  return listo ||= import("./firebase.js").then(async m => {
    F = m;
    const app = F.initializeApp(PRUEBA ? { apiKey: "prueba", projectId: "demo-rastromx", authDomain: "localhost" } : CONFIG);
    auth = F.getAuth(app); auth.languageCode = "es-419"; bd = F.getFirestore(app);
    if (PRUEBA) { F.connectAuthEmulator(auth, "http://127.0.0.1:9099", { disableWarnings: true }); F.connectFirestoreEmulator(bd, "127.0.0.1", 8080); }
    await auth.authStateReady();
  }).catch(e => { listo = null; throw e; });
}
const marca = u => {
  if (!u) return [R.CUENTA, R.INICIAL].forEach(k => localStorage.removeItem(k));
  localStorage.setItem(R.CUENTA, "1"); localStorage.setItem(R.INICIAL, [...(u.displayName || u.email || "")][0]?.toUpperCase() || "");
};
const quien = u => u && { id: u.uid, correo: u.email || "", nombre: u.displayName || "", nueva: u.metadata.creationTime === u.metadata.lastSignInTime };

/* Quién está dentro, sin bajar nada si nunca entró */
export async function sesion() {
  if (!HAY || (!localStorage.getItem(R.CUENTA) && !/[?&]oobCode=/.test(location.search))) return null;
  await carga(); marca(auth.currentUser);
  return quien(auth.currentUser);
}
export const prepara = () => carga();          // antes del clic, para que el navegador no bloquee la ventana de Google
export async function conGoogle() {
  await carga(); const p = new F.GoogleAuthProvider(); p.setCustomParameters({ prompt: "select_account" });
  const r = await F.signInWithPopup(auth, p); marca(r.user); return quien(r.user);
}
/* Nuestro servicio (cuentas/envio). Si falla, false: lo manda Firebase. Los límites sí se respetan. */
async function porServicio(correo) {
  if (!R.ENVIO) return false;
  let r, d; try { r = await fetch(R.ENVIO, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ correo }), signal: AbortSignal.timeout(12e3) }); d = await r.json(); } catch { return false; }
  const code = { correo: "auth/invalid-email", muchos: "auth/too-many-requests", dia: "auth/quota-exceeded" }[d.error];
  if (code) throw { code };
  return r.ok && d.ok && !d.ensayo;
}
export async function mandaEnlace(correo) {
  if (!await porServicio(correo)) { await carga(); await F.sendSignInLinkToEmail(auth, correo, { url: new URL("mi-rastro.html", location.href).href, handleCodeInApp: true }); }
  localStorage.setItem(CORREO, correo);
}
export async function esEnlace() { if (!HAY || !/[?&]oobCode=/.test(location.search)) return false; await carga(); return F.isSignInWithEmailLink(auth, location.href); }
export const correoPedido = () => localStorage.getItem(CORREO) || "";
export async function conEnlace(correo) {
  await carga(); const r = await F.signInWithEmailLink(auth, correo, location.href);
  localStorage.removeItem(CORREO); marca(r.user); history.replaceState(null, "", "mi-rastro.html"); return quien(r.user);
}

/* De la lista a {id: texto} y de regreso. Lo de las visitas (d, h, p, a) es de cada aparato y no se manda. */
const deSigo = l => Object.fromEntries(l.map(x => [x.t + "/" + x.k, JSON.stringify([x.t, x.k, x.n])]));
const deGuardo = l => Object.fromEntries(l.map(x => [x.k, JSON.stringify([x.k, x.t, x.s || "", x.d || "", x.n || "", x.c || ""])]));
const aSigo = m => Object.values(m).map(v => { const [t, k, n] = JSON.parse(v); return { t, k, n }; });
const aGuardo = m => Object.values(m).map(v => { const [k, t, s, d, n, c] = JSON.parse(v); return { k, t, s, d, n, c }; }).sort((a, b) => a.d < b.d ? 1 : a.d > b.d ? -1 : 0);
const lista = (v, bien) => Array.isArray(v) ? v.filter(bien) : [];
let turno = Promise.resolve();

/* correo.semana: recibe el resumen. correo.avisos: ya decidió sobre el correo; entonces seguir algo más no se lo vuelve a activar.
   Con {semana} o {avisos} en correo decide la persona; sin él, lo activa haber seguido algo nuevo (Rastro.avisa) si no ha decidido. */
export function sincroniza(correo) { return turno = turno.catch(() => {}).then(() => iguala(correo)); }
async function iguala(correo) {
  await carga(); const u = auth.currentUser; if (!u) { marca(null); return null; }
  const sigue = localStorage.getItem(R.PORSEGUIR);
  let base; try { base = JSON.parse(localStorage.getItem(BASE)); } catch { /* se arma de nuevo */ }
  if (!base || base.id !== u.uid) base = { id: u.uid, sigo: {}, guardo: {} };
  const ref = F.doc(bd, "personas", u.uid), aqui = { sigo: deSigo(R.sigo()), guardo: deGuardo(R.guardadas()) };
  const fin = await F.runTransaction(bd, async t => {
    const d = await t.get(ref), v = d.exists() ? d.data() : {};
    const alla = { sigo: deSigo(lista(v.sigo, R.esSigo)), guardo: deGuardo(lista(v.guardo, R.esGuardada)) };
    const sigo = aSigo(R.une(base.sigo, aqui.sigo, alla.sigo)).slice(0, R.TOPE.sigo), guardo = aGuardo(R.une(base.guardo, aqui.guardo, alla.guardo)).slice(0, R.TOPE.guardo);
    const antes = { semana: false, avisos: false, ...v.correo }, x = { ...antes, ...correo };
    if ((sigue || correo?.sigue) && correo?.semana === undefined && !antes.avisos && !antes.semana && !correo?.avisos) x.semana = true;
    const c = { semana: !!x.semana, avisos: !!(x.avisos || x.semana || correo?.semana === false) };
    t.set(ref, { v: 1, sigo, guardo, correo: c, act: F.serverTimestamp() });
    return { sigo, guardo, correo: c };
  });
  // Mientras viajaba pudo cambiar algo aquí: se conserva y se manda en la siguiente vuelta
  const b = { id: u.uid, sigo: deSigo(fin.sigo), guardo: deGuardo(fin.guardo) }, ya = R.sigo();
  const s = aSigo(R.une(aqui.sigo, deSigo(ya), b.sigo)).map(x => ({ ...ya.find(y => y.t === x.t && y.k === x.k), ...x }));
  R.escribe(R.SIGO, s); R.escribe(R.GUARDO, aGuardo(R.une(aqui.guardo, deGuardo(R.guardadas()), b.guardo)));
  localStorage.setItem(BASE, JSON.stringify(b)); localStorage.setItem(R.PORCORREO, fin.correo.semana ? "1" : "0"); if (sigue) localStorage.removeItem(R.PORSEGUIR);
  return fin.correo;
}
function limpia() { [R.SIGO, R.GUARDO, R.CUENTA, R.INICIAL, R.PORSEGUIR, R.PORCORREO, BASE, CORREO].forEach(k => localStorage.removeItem(k)); }
/* Al salir se quita todo de este aparato, por si es compartido; sigue en la cuenta. Si no se pudo mandar, no se sale. */
export async function sal() { await sincroniza(); await F.signOut(auth); limpia(); }
/* Borra los datos y la cuenta. Google pide haber entrado hace poco: si no, se avisa antes de tocar nada. */
export async function borra() {
  await carga(); const u = auth.currentUser;
  if (Date.now() - new Date(u.metadata.lastSignInTime) > 4 * 60e3) throw { code: "auth/requires-recent-login" };
  await turno.catch(() => {}); await F.deleteDoc(F.doc(bd, "personas", u.uid)); await F.deleteUser(u); limpia();
}
