/* El resumen semanal: lo manda los lunes a quien lo pidió en su cuenta, y atiende la baja.
   El sitio deja el correo armado en semana/correo.json (recolector/correo_semana.py); aquí se agrega lo que sigue cada quien.
   Va en tandas, por los límites del plan gratuito: 50 llamadas por corrida en Cloudflare y 300 correos al día en Brevo.
   Antes de mandar se anota a quién le toca: si algo se corta, alguien puede quedarse sin su correo, pero nadie lo recibe dos veces. */
import { Falla, esc, huella, llave, manda } from './servicio.js';

export const TANDA = 15, TOPE_DIA = 200;                                             // lo que falta para 250 se aparta para los enlaces de entrada
const SITIO = 'https://rastromx.com/', ID = /^[\w-]{1,128}$/;

/* ---- Envío ---- */
export async function semana(env, ahora) {
  if (env.SEMANA !== 'si' && !env.PRUEBA) return 'apagado';
  const r = await fetch((env.SITIO || SITIO) + 'semana/correo.json', { cf: { cacheTtl: 60 } }); if (!r.ok) throw new Falla('correo.json ' + r.status);
  const e = await r.json(), foto = await fetch(env.SITIO ? e.foto.replace(SITIO, env.SITIO) : e.foto, { method: 'HEAD' });
  if (!foto.ok) return 'falta la imagen';
  if (env.PRUEBA) return prueba(env, e);
  if (e.semana !== lunesPasado(ahora)) return 'no hay edición';                       // sin votaciones no hay correo
  let de = await avanza(env, e.semana);
  if (de === 'fin') return 'ya estaba';
  const l = await quienes(env, de), correos = l.length ? await direcciones(env, l.map(p => p.id)) : {};
  let n = 0;
  for (const p of l) {
    const va = await avanza(env, e.semana, de, p.id, !!correos[p.id]);
    if (va === 'lleno') return `${n} mandados; sigue mañana`;
    if (va !== 'tuya') return `${n} mandados; otra corrida va adelante`;
    if (correos[p.id]) {
      try { await manda(env, correos[p.id], await armaSemana(env, e, p)); n++; } catch (x) {
        // 400 es de ese correo: se salta. Con otra respuesta seguro no salió: se deja para la siguiente corrida
        if (x instanceof Falla && x.estado && x.estado !== 400) { await avanza(env, e.semana, p.id, de, false); throw x; }
        if (x.estado !== 400) throw x;
      }
    }
    de = p.id;
  }
  if (l.length < TANDA) { await avanza(env, e.semana, de, 'fin', false); return `${n} mandados; terminado`; }
  return `${n} mandados; faltan`;
}
export function lunesPasado(t) { const d = new Date(t); d.setUTCDate(d.getUTCDate() - (d.getUTCDay() + 6) % 7 - 7); return d.toISOString().slice(0, 10); }
/* Hasta quién vamos. Con «de» y «a», avanza solo si nadie más avanzó */
async function avanza(env, semana, de, a, suma) {
  const c = env.CONTADOR.get(env.CONTADOR.idFromName('todo'));
  return (await (await c.fetch('https://contador/semana', { method: 'POST', body: JSON.stringify({ semana, de, a, suma }) })).json()).va;
}
/* Una sola, para verla llegar: PRUEBA es el correo de una cuenta. Para repetirla, agregar #2 */
async function prueba(env, e) {
  const correo = env.PRUEBA.split('#')[0], k = 'prueba-' + e.semana + '-' + await huella(env, env.PRUEBA);
  if (await avanza(env, k)) return 'la prueba ya salió';
  const u = (await identidad(env, { email: [correo] })).users?.[0]; if (!u) return 'la prueba no tiene cuenta';                                                  // espera a que la tenga
  if (await avanza(env, k, '', 'fin', true) !== 'tuya') return 'la prueba ya salió';
  const d = await firestore(env, 'GET', '/personas/' + u.localId);
  await manda(env, correo, await armaSemana(env, e, persona(d || { name: 'x/' + u.localId }))); return 'prueba mandada';
}

/* ---- Lo de cada quien ---- */
export async function armaSemana(env, e, p) {
  const baja = await ligaBaja(env, p.id), l = suyo(e, p);
  const filas = l.map(([u, t, x]) => e.fila.replace(/\[(URL|TITULO|TEXTO)\]/g, (_, q) => esc({ URL: u, TITULO: t, TEXTO: x }[q]))).join('');
  const sigue = l.length ? e.titulo + e.bloque.replace('[FILAS]', () => filas) : '';
  const pon = (s, a, b) => s.replace(/\[(SIGUE|BAJA)\]/g, (_, q) => q === 'SIGUE' ? a : b);
  return { subject: e.asunto, htmlContent: pon(e.html, sigue, esc(baja)), tags: ['semana'],
    textContent: pon(e.texto, l.length ? 'Lo que sigues\n' + l.map(([u, t, x]) => `- ${t}: ${x} ${u}\n`).join('') + '\n' : '', baja),
    headers: { 'List-Unsubscribe': `<${baja}>`, 'List-Unsubscribe-Post': 'List-Unsubscribe=One-Click' } };
}
/* [liga, título, texto]: primero lo que guardó y cambió, luego lo que sigue. Nombres y títulos salen del sitio, no de la cuenta */
export function suyo(e, p) {
  const mio = (o, k) => Object.hasOwn(o || {}, k) ? o[k] : null, l = [], fin = new Date(Date.parse(e.semana) + 6 * 864e5).toISOString().slice(0, 10);
  for (const g of p.guardo) { const c = mio(e.guardo, g.k); if (c && c[1] !== g.s) l.push([`${SITIO}?ficha=${encodeURIComponent(g.k)}`, `${c[1]}: una iniciativa que guardaste`, c[0]]); }
  for (const s of p.sigo) { const c = ['tema', 'ley', 'diputado'].includes(s.t) && mio(e[s.t], s.k);
    if (c) l.push([`${SITIO}?${s.t}=${encodeURIComponent(s.k)}` + (s.t === 'diputado' ? '' : `&desde=${e.semana}&hasta=${fin}`), c[0], `${c[1].toLocaleString('en-US')} ${c[1] === 1 ? 'iniciativa nueva' : 'iniciativas nuevas'} esta semana.`]); }
  if (l.length > 12) l.splice(11, l.length, [SITIO + 'mi-rastro.html', `Y ${l.length - 11} más`, 'Están en Mi Rastro.']);
  return l;
}

/* ---- Baja ---- */
async function ligaBaja(env, id) { return `${env.BASE}baja?u=${id}&f=${await huella(env, 'b' + id)}`; }
export async function baja(pide, env) {
  const q = new URL(pide.url).searchParams, id = q.get('u') || '', f = q.get('f') || '';
  if (!ID.test(id) || !igual(f, await huella(env, 'b' + id))) return hoja(400, 'Este enlace no sirve', '<p>Parece incompleto. Ábrelo otra vez desde el correo o apaga el resumen en Mi Rastro.</p><a class="b" href="https://rastromx.com/mi-rastro.html">Ir a Mi Rastro</a>');
  if (pide.method === 'GET' || pide.method === 'HEAD')                                // abrirlo no da de baja: hay programas que visitan los enlaces solos
    return hoja(200, '¿Dejar de recibir el resumen?', '<p>Ya no te llegará el resumen de los lunes. Tu cuenta y lo que sigues se quedan igual.</p><form method="post"><button class="b">Dejar de recibirlo</button></form>');
  if (pide.method !== 'POST') return hoja(405, 'Este enlace no sirve', '');
  try { await firestore(env, 'PATCH', `/personas/${id}?updateMask.fieldPaths=correo.semana&currentDocument.exists=true`, { fields: { correo: { mapValue: { fields: { semana: { booleanValue: false } } } } } }); } catch (x) {
    console.error('baja:', x instanceof Falla ? x.message : x?.name);
    return hoja(502, 'No se pudo', '<p>Inténtalo otra vez en unos minutos o apaga el resumen en Mi Rastro.</p><a class="b" href="https://rastromx.com/mi-rastro.html">Ir a Mi Rastro</a>');
  }
  return hoja(200, 'Listo, ya no te llegará', '<p>Si cambias de opinión, puedes volver a pedirlo en Mi Rastro.</p><a class="b" href="https://rastromx.com/mi-rastro.html">Ir a Mi Rastro</a>');
}
function igual(a, b) { let d = a.length ^ b.length; for (let i = 0; i < b.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i); return d === 0; }
const hoja = (estado, t, c) => new Response(`<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex"><title>${t} | RastroMX</title><style>
@font-face{font-family:M;src:url(https://rastromx.com/fuentes/montserrat-alternates-700.woff2)}@font-face{font-family:H;src:url(https://rastromx.com/fuentes/hanken-grotesk.woff2);font-weight:100 900}
*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;padding:24px;background:#efefec;color:#111;font:18px/1.5 H,system-ui,sans-serif}main{background:#fff;border-radius:20px;max-width:520px;width:100%;padding:40px}
.lo{display:flex;gap:10px;align-items:center;font:700 22px M,sans-serif;color:#111;text-decoration:none}h1{font:700 30px/1.2 M,sans-serif;margin:28px 0 10px;text-wrap:balance}p{margin:0 0 24px}
.b{display:inline-block;border:0;background:#111;color:#fff;font:700 18px/24px H,system-ui,sans-serif;padding:15px 30px;border-radius:30px;text-decoration:none;cursor:pointer}:focus-visible{outline:3px solid #111;outline-offset:3px}</style></head>
<body><main><a class="lo" href="https://rastromx.com/"><svg width="44" height="22" viewBox="0 0 44 22" aria-hidden="true"><path d="M9 11H35" stroke="#111" stroke-width="7"/><circle cx="10" cy="11" r="7.500" fill="#fff" stroke="#111" stroke-width="4.500"/><circle cx="34" cy="11" r="9.700"/></svg>RastroMX</a><h1>${t}</h1>${c}</main></body></html>`,
  { status: estado, headers: { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-store', 'referrer-policy': 'no-referrer', 'x-frame-options': 'DENY' } });

/* ---- Firebase ---- */
async function firestore(env, metodo, ruta, cuerpo) {
  const [t, proyecto] = await llave(env), base = env.FIRESTORE || 'https://firestore.googleapis.com';
  const r = await fetch(`${base}/v1/projects/${proyecto}/databases/(default)/documents${ruta}`, { method: metodo, headers: { authorization: 'Bearer ' + t, 'content-type': 'application/json' }, ...(cuerpo && { body: JSON.stringify(cuerpo) }) });
  if (r.status === 404) return null;                                                   // la cuenta ya se borró
  if (!r.ok) throw new Falla('Firestore ' + r.status);
  return r.json();
}
/* Quienes pidieron el resumen, en orden y a partir de «de» */
async function quienes(env, de) {
  const [, proyecto] = await llave(env);
  const r = await firestore(env, 'POST', ':runQuery', { structuredQuery: { from: [{ collectionId: 'personas' }], limit: TANDA, orderBy: [{ field: { fieldPath: '__name__' } }],
    where: { fieldFilter: { field: { fieldPath: 'correo.semana' }, op: 'EQUAL', value: { booleanValue: true } } },
    ...(de && { startAt: { before: false, values: [{ referenceValue: `projects/${proyecto}/databases/(default)/documents/personas/${de}` }] } }) } });
  return r.filter(x => x.document).map(x => persona(x.document));
}
/* Solo lo que hace falta: las notas y carpetas no se leen */
function persona(d) {
  const l = (campo, claves) => (d.fields?.[campo]?.arrayValue?.values || []).map(v => Object.fromEntries(claves.map(k => [k, v.mapValue?.fields?.[k]?.stringValue || ''])));
  return { id: d.name.split('/').pop(), sigo: l('sigo', ['t', 'k']), guardo: l('guardo', ['k', 's']) };
}
async function identidad(env, que) {
  const [t, proyecto] = await llave(env), base = env.SIMULADOR ? env.SIMULADOR + '/identitytoolkit.googleapis.com' : 'https://identitytoolkit.googleapis.com';
  const r = await fetch(`${base}/v1/projects/${proyecto}/accounts:lookup`, { method: 'POST', headers: { authorization: 'Bearer ' + t, 'content-type': 'application/json' }, body: JSON.stringify(que) });
  if (!r.ok) throw new Falla('Firebase lookup ' + r.status);
  return r.json();
}
const direcciones = async (env, ids) => Object.fromEntries(((await identidad(env, { localId: ids })).users || []).filter(u => u.email && u.emailVerified && !u.disabled).map(u => [u.localId, u.email]));
