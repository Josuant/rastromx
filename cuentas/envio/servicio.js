/* Manda el correo con el enlace para entrar. Corre en Cloudflare Workers; cómo ponerlo en marcha, en LEEME.md.
   Recibe {correo} desde rastromx.com, le pide el enlace a Firebase y lo manda con nuestro diseño.
   Con ENVIO distinto de "si" está en ensayo: hace todo menos mandar. La respuesta nunca lleva el enlace, que es la llave de la cuenta,
   ni dice si el correo ya tenía cuenta. No guarda ni anota correos: los límites se cuentan con una huella que caduca. */
import PLANTILLAS from './plantillas.js';
import { baja, semana, TOPE_DIA } from './semana.js';

export const TOPES = { correo: [3, 3600], ip: [10, 3600], dia: [250, 86400] };       // [cuántos, en cuántos segundos]
const SITIO = 'https://rastromx.com/mi-rastro.html', ORIGENES = ['https://rastromx.com', 'https://www.rastromx.com'];
const CORREO = /^[^\s@<>"'(),:;\\[\]]{1,64}@(?=.{4,190}$)[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}$/i;

export default {
  async scheduled(reloj, env) {                                                       // los días y horas, en wrangler.jsonc
    try { console.log('semana:', await semana(env, reloj.scheduledTime)); } catch (e) { console.error('semana:', e instanceof Falla ? e.message : e?.name); }
  },
  async fetch(pide, env) {
    if (new URL(pide.url).pathname === '/baja') return baja(pide, env);
    const origen = pide.headers.get('origin'), vale = (env.ORIGENES ? env.ORIGENES.split(',') : ORIGENES).includes(origen);
    const di = (estado, que) => new Response(que && JSON.stringify(que), { status: estado, headers: { 'content-type': 'application/json', 'cache-control': 'no-store', vary: 'origin',
      ...(vale && { 'access-control-allow-origin': origen, 'access-control-allow-headers': 'content-type', 'access-control-allow-methods': 'POST', 'access-control-max-age': '86400' }) } });
    if (!vale) return di(403, { error: 'origen' });
    if (pide.method === 'OPTIONS') return di(204);
    if (pide.method !== 'POST') return di(405, { error: 'metodo' });
    try {
      const cuerpo = await pide.text(); let correo;
      try { correo = cuerpo.length < 1000 && JSON.parse(cuerpo).correo; } catch { /* se rechaza abajo */ }
      if (typeof correo !== 'string' || !CORREO.test(correo = correo.trim())) return di(400, { error: 'correo' });
      const lleno = await cuenta(env, correo, pide.headers.get('cf-connecting-ip') || '');
      if (lleno) return di(429, { error: lleno === 'dia' ? 'dia' : 'muchos' });
      const { enlace, nueva } = await pideEnlace(env, correo);
      if (env.ENVIO !== 'si') return di(200, { ok: true, ensayo: true });
      await manda(env, correo, arma(correo, enlace, nueva));
      return di(200, { ok: true });
    } catch (e) {
      console.error('no se pudo:', e instanceof Falla ? e.message : e?.name);        // sin el correo ni la respuesta de otros
      return di(502, { error: 'envio' });
    }
  },
};
export class Falla extends Error { constructor(m, estado) { super(m); this.estado = estado; } }

/* ---- Límites ---- */
export async function huella(env, que) {
  if (!env.SAL) throw new Falla('falta SAL');
  const k = await crypto.subtle.importKey('raw', new TextEncoder().encode(env.SAL), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
  return [...new Uint8Array(await crypto.subtle.sign('HMAC', k, new TextEncoder().encode(que)))].slice(0, 16).map(b => b.toString(16).padStart(2, '0')).join('');
}
async function cuenta(env, correo, ip) {
  const [yo, casa] = correo.toLowerCase().split('@');
  const red = ip.includes(':') ? ip.split(':').slice(0, 4).join(':') : ip;            // en IPv6 una casa tiene muchas: se cuenta la red
  const claves = { correo: await huella(env, 'c' + yo.split('+')[0] + '@' + casa), ip: await huella(env, 'i' + red), dia: 'dia' };
  const c = env.CONTADOR.get(env.CONTADOR.idFromName('todo'));
  return (await (await c.fetch('https://contador/', { method: 'POST', body: JSON.stringify(claves) })).json()).lleno;
}
/* Un solo contador para todos: así dos solicitudes al mismo tiempo no se brincan el límite */
export class Contador {
  constructor(estado) { this.e = estado; }
  async fetch(pide) {
    const claves = await pide.json();
    if (new URL(pide.url).pathname === '/semana') return Response.json({ va: await this.e.blockConcurrencyWhile(() => this.avanza(claves)) });
    return Response.json({ lleno: await this.e.blockConcurrencyWhile(() => this.suma(claves)) });
  }
  async suma(claves) {
    const ya = Date.now(), nuevo = {};
    for (const que of ['correo', 'ip', 'dia']) {
      const k = que + ':' + claves[que], v = await this.e.storage.get(k), [n, vence] = v && v[1] > ya ? v : [0, ya + TOPES[que][1] * 1000];
      if (n >= TOPES[que][0]) return que;
      nuevo[k] = [n + 1, vence];
    }
    await this.e.storage.put(nuevo);
    if (await this.e.storage.getAlarm() === null) await this.e.storage.setAlarm(ya + 36e5);
    return null;
  }
  /* El resumen semanal: hasta quién vamos. Sus correos cuentan en el mismo día que los enlaces */
  async avanza({ semana, de, a, suma }) {
    const ya = Date.now(), k = 'semana:' + semana, va = (await this.e.storage.get(k))?.[0] || '', v = await this.e.storage.get('dia:dia'), [n, vence] = v && v[1] > ya ? v : [0, ya + TOPES.dia[1] * 1000];
    if (a === undefined) return va;
    if (va !== (de || '')) return 'otra';                                              // otra corrida avanzó primero
    if (suma && n >= TOPE_DIA) return 'lleno';
    await this.e.storage.put({ [k]: [a, ya + 14 * 864e5], ...(suma && { 'dia:dia': [n + 1, vence] }) });
    if (await this.e.storage.getAlarm() === null) await this.e.storage.setAlarm(ya + 36e5);
    return 'tuya';
  }
  async alarm() {                                                                     // borra lo que ya caducó
    const l = await this.e.storage.list(), ya = Date.now(), viejas = [...l].filter(([, v]) => v[1] <= ya).map(([k]) => k);
    for (let i = 0; i < viejas.length; i += 128) await this.e.storage.delete(viejas.slice(i, i + 128));
    if (l.size > viejas.length) await this.e.storage.setAlarm(ya + 36e5);
  }
}

/* ---- Firebase ---- */
const b64 = x => btoa(typeof x === 'string' ? x : String.fromCharCode(...new Uint8Array(x))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=/g, '');
let pase;
export async function llave(env) {
  if (env.SIMULADOR) return ['owner', 'demo-rastromx'];
  const c = JSON.parse(atob(env.FIREBASE_CUENTA || '') || '{}'); if (!c.private_key) throw new Falla('falta FIREBASE_CUENTA');
  if (!pase || pase.vence < Date.now()) {
    const ya = Math.floor(Date.now() / 1000), der = Uint8Array.from(atob(c.private_key.replace(/-----[^-]+-----|\s/g, '')), x => x.charCodeAt(0));
    const k = await crypto.subtle.importKey('pkcs8', der, { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' }, false, ['sign']);
    const dice = b64(JSON.stringify({ alg: 'RS256', typ: 'JWT' })) + '.' + b64(JSON.stringify({ iss: c.client_email, scope: 'https://www.googleapis.com/auth/identitytoolkit https://www.googleapis.com/auth/datastore', aud: 'https://oauth2.googleapis.com/token', iat: ya, exp: ya + 3600 }));
    const firma = b64(await crypto.subtle.sign('RSASSA-PKCS1-v1_5', k, new TextEncoder().encode(dice)));
    const r = await fetch('https://oauth2.googleapis.com/token', { method: 'POST', body: new URLSearchParams({ grant_type: 'urn:ietf:params:oauth:grant-type:jwt-bearer', assertion: dice + '.' + firma }) });
    if (!r.ok) throw new Falla('Google no dio permiso ' + r.status);
    const t = await r.json(); pase = { llave: t.access_token, vence: Date.now() + (t.expires_in - 120) * 1000 };
  }
  return [pase.llave, c.project_id];
}
async function pideEnlace(env, correo) {
  const [t, proyecto] = await llave(env), base = env.SIMULADOR ? env.SIMULADOR + '/identitytoolkit.googleapis.com' : 'https://identitytoolkit.googleapis.com';
  const pide = async (que, cuerpo) => {
    const r = await fetch(`${base}/v1/projects/${proyecto}/accounts:${que}`, { method: 'POST', headers: { authorization: 'Bearer ' + t, 'content-type': 'application/json' }, body: JSON.stringify(cuerpo) });
    if (!r.ok) throw new Falla(`Firebase ${que} ${r.status}`);
    return r.json();
  };
  const [l, c] = await Promise.all([pide('sendOobCode', { requestType: 'EMAIL_SIGNIN', email: correo, continueUrl: SITIO, canHandleCodeInApp: true, returnOobLink: true }), pide('lookup', { email: [correo] })]);
  // El enlace va directo a rastromx.com, sin pasar por firebaseapp.com
  const de = new URL(l.oobLink).searchParams, a = new URL(SITIO);
  if (!de.get('oobCode')) throw new Falla('Firebase no dio enlace');
  for (const [k, v] of [['mode', 'signIn'], ['oobCode', de.get('oobCode')], ['apiKey', de.get('apiKey')]]) a.searchParams.set(k, v);
  return { enlace: a.href, nueva: !c.users?.length };
}

/* ---- Correo ---- */
export const esc = s => s.replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
export function arma(correo, enlace, nueva) {
  const p = PLANTILLAS[nueva ? 'nueva' : 'regreso'], pon = (s, f) => s.replace(/\[(ENLACE|CORREO)\]/g, (_, q) => f(q === 'ENLACE' ? enlace : correo));
  return { subject: p.asunto, htmlContent: pon(p.html, esc), textContent: pon(p.texto, x => x) };
}
export async function manda(env, correo, que) {
  if (!env.BREVO_CLAVE) throw new Falla('falta BREVO_CLAVE');
  const r = await fetch(env.BREVO || 'https://api.brevo.com/v3/smtp/email', { method: 'POST', headers: { 'api-key': env.BREVO_CLAVE, 'content-type': 'application/json' },
    body: JSON.stringify({ sender: { name: 'RastroMX', email: 'hola@rastromx.com' }, to: [{ email: correo }], tags: ['entrar'], ...que }) });
  if (!r.ok) throw new Falla('Brevo ' + r.status, r.status);
}
