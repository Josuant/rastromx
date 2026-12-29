/* Prueba el resumen semanal (cuentas/envio/semana.js) sin red: Google, Firebase, Brevo y el sitio son de mentira. La corre test_envio.py */
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { generateKeyPairSync } from 'node:crypto';
import servicio, { Contador, TOPES } from '../cuentas/envio/servicio.js';
import { lunesPasado, suyo, TANDA, TOPE_DIA } from '../cuentas/envio/semana.js';

const CUENTA = btoa(JSON.stringify({ project_id: 'rastromx', client_email: 'x@y', private_key: generateKeyPairSync('rsa', { modulusLength: 2048 }).privateKey.export({ type: 'pkcs8', format: 'pem' }) }));
const E = JSON.parse(readFileSync(new URL('../semana/correo.json', import.meta.url)));
const LUNES = Date.parse(E.semana) + 7 * 864e5 + 15 * 36e5;
let gente = [], red = [], responde = () => 201, foto = 200;
const txt = o => ({ mapValue: { fields: Object.fromEntries(Object.entries(o).map(([k, v]) => [k, { stringValue: v }])) } });
const doc = p => ({ name: 'projects/rastromx/databases/(default)/documents/personas/' + p.id, fields: { sigo: { arrayValue: { values: (p.sigo || []).map(txt) } }, guardo: { arrayValue: { values: (p.guardo || []).map(txt) } } } });
globalThis.fetch = async (u, o = {}) => {
  u = String(u); red.push([u, o]);
  if (u.includes('oauth2')) return Response.json({ access_token: 'pase', expires_in: 3600 });
  if (u.endsWith('correo.json')) return Response.json(E);
  if (o.method === 'HEAD') return new Response(null, { status: foto });
  if (u.endsWith(':runQuery')) {
    const q = JSON.parse(o.body).structuredQuery, de = q.startAt?.values[0].referenceValue.split('/').pop() || '';
    return Response.json([{ readTime: 'x' }, ...gente.filter(p => p.semana && p.id > de).sort((a, b) => a.id < b.id ? -1 : 1).slice(0, q.limit).map(p => ({ document: doc(p) }))]);
  }
  if (o.method === 'PATCH') { const p = gente.find(p => u.includes('/personas/' + p.id + '?')); if (!p) return new Response('{}', { status: 404 }); p.semana = JSON.parse(o.body).fields.correo.mapValue.fields.semana.booleanValue; return Response.json({}); }
  if (u.includes('/personas/')) return Response.json(doc(gente.find(p => u.endsWith(p.id))));
  if (u.endsWith(':lookup')) { const b = JSON.parse(o.body); return Response.json({ users: gente.filter(p => b.localId?.includes(p.id) || b.email?.includes(p.correo)).map(p => ({ localId: p.id, email: p.correo, emailVerified: !p.sin, disabled: !!p.fuera })) }); }
  if (u.includes('brevo')) { const s = responde(JSON.parse(o.body)); if (s === 'corte') throw new TypeError('red'); return new Response('{}', { status: s }); }
  throw new Error('no esperado ' + u);
};
const nuevo = extra => {
  const m = new Map(); let alarma = null, fila = Promise.resolve();
  const storage = { get: async k => m.get(k), put: async o => Object.entries(o).forEach(([k, v]) => m.set(k, v)), list: async () => new Map(m), delete: async l => l.forEach(k => m.delete(k)), getAlarm: async () => alarma, setAlarm: async t => { alarma = t; } };
  const c = new Contador({ storage, blockConcurrencyWhile: f => fila = fila.then(f) });
  return { m, env: { SAL: 'sal', FIREBASE_CUENTA: CUENTA, BREVO_CLAVE: 'clave', SEMANA: 'si', BASE: 'https://s/', CONTADOR: { idFromName: x => x, get: () => ({ fetch: (u, o) => c.fetch(new Request(u, o)) }) }, ...extra } };
};
const anotado = []; console.error = console.log = (...a) => anotado.push(a.join(' '));
const corre = async (env, t = LUNES) => { red = []; await servicio.scheduled({ scheduledTime: t }, env); assert(red.length + red.filter(([u]) => u.includes('brevo')).length + 3 <= 50, 'cabe en una corrida'); return anotado.at(-1); };
const mandados = () => red.filter(([u]) => u.includes('brevo')).map(([, o]) => JSON.parse(o.body));
const personas = n => Array.from({ length: n }, (_, i) => ({ id: 'p' + String(i).padStart(4, '0'), correo: `p${i}@example.com`, semana: true }));

// Cuándo: solo la semana que acaba de terminar, y solo encendido
assert.equal(lunesPasado(Date.parse('2026-12-14T15:07Z')), '2026-12-07'); assert.equal(lunesPasado(Date.parse('2026-12-16T23:37Z')), '2026-12-07'); assert.equal(lunesPasado(Date.parse('2027-01-03T15:07Z')), '2026-12-21');
gente = personas(3);
for (const SEMANA of [undefined, 'no']) { await corre(nuevo({ SEMANA }).env); assert.equal(red.length, 0); }
await corre(nuevo().env, LUNES + 7 * 864e5); assert.equal(mandados().length, 0, 'una edición vieja no se manda');
foto = 404; await corre(nuevo().env); assert.equal(mandados().length, 0, 'espera a la imagen'); foto = 200;

// A quién: a todos los que lo pidieron, una sola vez
gente = [...personas(TANDA * 2 + 4), { id: 'z1', correo: 'no@example.com', semana: false }, { id: 'z2', correo: 'sin@example.com', semana: true, sin: true }, { id: 'z3', correo: 'fuera@example.com', semana: true, fuera: true }];
let { env, m } = nuevo(), todos = [];
for (let i = 0; i < 6; i++) { await corre(env); todos.push(...mandados().map(x => x.to[0].email)); }
assert.equal(todos.length, TANDA * 2 + 4); assert.equal(new Set(todos).size, todos.length); assert(!todos.some(x => /^(no|sin|fuera)@/.test(x))); assert.match(anotado.at(-1), /ya estaba/);
assert.equal(m.get('dia:dia')[0], todos.length, 'cuentan en el día');
({ env, m } = nuevo()); red = []; await Promise.all([1, 2, 3].map(() => servicio.scheduled({ scheduledTime: LUNES }, env)));
let a = mandados().map(x => x.to[0].email); assert.equal(new Set(a).size, a.length, 'dos corridas a la vez no repiten');

// Fallas: si seguro no salió, se reintenta; si no se sabe, no se repite; un correo malo no detiene a los demás
gente = personas(4); let vez = 0;
const con = async f => { ({ env, m } = nuevo()); vez = 0; responde = f; const l = []; for (let i = 0; i < 3; i++) { await corre(env); l.push(...mandados().map(x => x.to[0].email[1])); } responde = () => 201; return l.join(''); };
assert.equal(await con(() => ++vez === 2 ? 429 : 201), '01123'); assert.equal(await con(() => ++vez === 2 ? 'corte' : 201), '0123'); assert.equal(await con(() => ++vez === 2 ? 400 : 201), '0123');
({ env, m } = nuevo()); m.set('dia:dia', [TOPE_DIA - 1, Date.now() + 1e6]); await corre(env); assert.equal(mandados().length, 1); await corre(env); assert.equal(mandados().length, 0);
assert(TOPE_DIA < TOPES.dia[0], 'quedan enlaces para entrar'); m.set('dia:dia', [9, Date.now() - 1]); await corre(env); assert.equal(mandados().length, 3, 'al día siguiente sigue');

// Qué dice: lo suyo, sin repetir cambios que ya vio y sin nada que venga de la cuenta
const k = Object.keys(E.guardo)[0], [tema, ley, dip] = ['tema', 'ley', 'diputado'].map(t => Object.keys(E[t])[0]);
gente = [{ id: 'a', correo: 'a@example.com', semana: true, sigo: [{ t: 'tema', k: tema, n: '<b>malo' }, { t: 'ley', k: ley }, { t: 'diputado', k: dip }, { t: 'tema', k: 'constructor' }, { t: 'html', k: '0' }], guardo: [{ k, s: 'Pendiente', n: 'nota privada', t: '<i>x' }] }, { id: 'b', correo: 'b@example.com', semana: true, guardo: [{ k, s: E.guardo[k][1] }] }];
({ env, m } = nuevo()); await corre(env); const [x, y] = mandados();
assert.deepEqual(x.sender, { name: 'RastroMX', email: 'hola@rastromx.com' }); assert.equal(x.subject, E.asunto); assert.deepEqual(x.tags, ['semana']);
for (const t of [x.htmlContent, x.textContent]) assert(t.includes('Lo que sigues') && t.includes(E.tema[tema][0]) && !/malo|nota privada|<i>x|undefined/.test(t));
assert.equal(suyo(E, { sigo: gente[0].sigo, guardo: gente[0].guardo }).length, 4); assert(!y.htmlContent.includes('Lo que sigues'), 'sin novedades no hay sección');
for (const c of [x, y]) assert(!/\[(SIGUE|BAJA|FILAS|URL|TITULO|TEXTO)\]/.test(c.htmlContent + c.textContent)); assert(x.htmlContent.length < 100000);
assert.equal(suyo(E, { guardo: [], sigo: Object.keys(E.ley).slice(0, 30).map(k => ({ t: 'ley', k })) }).length, 12);

// Baja: abrir no basta, el botón sí; también la del programa de correo, y nadie puede dar de baja a otro
const url = x.textContent.match(/https:\/\/s\/baja\S+/)[0]; assert.equal(x.headers['List-Unsubscribe'], `<${url}>`); assert.equal(x.headers['List-Unsubscribe-Post'], 'List-Unsubscribe=One-Click');
const abre = async (u, method = 'GET') => { const r = await servicio.fetch(new Request(u, { method, ...(method === 'POST' && { body: 'List-Unsubscribe=One-Click' }) }), env); return [r.status, await r.text()]; };
let r = await abre(url); assert.equal(r[0], 200); assert(r[1].includes('<form method="post">')); assert(gente[0].semana);
for (const mal of [url.replace('u=a', 'u=b'), url.slice(0, -1), url + '0', 'https://s/baja', url.replace('u=a', 'u=a%2F..%2Fb')]) assert.equal((await abre(mal, 'POST'))[0], 400); assert(gente.every(p => p.semana));
r = await abre(url, 'POST'); assert.equal(r[0], 200); assert(!gente[0].semana && gente[1].semana); const p = red.find(([, o]) => o.method === 'PATCH'); assert(p[0].includes('updateMask.fieldPaths=correo.semana&currentDocument.exists=true'));
gente = []; assert.equal((await abre(url, 'POST'))[0], 200, 'si la cuenta ya no existe, también');

// La prueba llega a una sola cuenta, una vez, aunque esté apagado
gente = []; ({ env, m } = nuevo({ SEMANA: 'no', PRUEBA: 'p1@example.com' })); await corre(env); assert.equal(mandados().length, 0); gente = personas(3); await corre(env, LUNES + 30 * 864e5); assert.deepEqual(mandados().map(x => x.to[0].email), ['p1@example.com']); await corre(env); assert.equal(mandados().length, 0);
assert(!/example\.com|p000/.test(anotado.join() + [...m.keys()]), 'nada privado en el registro'); process.stdout.write('bien\n');
