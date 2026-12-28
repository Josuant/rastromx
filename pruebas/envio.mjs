/* Prueba cuentas/envio/servicio.js sin red: Google, Firebase y Brevo son de mentira. La corre test_envio.py */
import assert from 'node:assert/strict';
import { generateKeyPairSync, createVerify } from 'node:crypto';
import servicio, { Contador, TOPES } from '../cuentas/envio/servicio.js';

const { privateKey, publicKey } = generateKeyPairSync('rsa', { modulusLength: 2048 });
const CUENTA = btoa(JSON.stringify({ project_id: 'rastromx', client_email: 'x@y', private_key: privateKey.export({ type: 'pkcs8', format: 'pem' }) }));
let red = [], falla = '', conCuenta = [];
globalThis.fetch = async (u, o) => {
  u = String(u); red.push([u, o]); if (falla && u.includes(falla)) return new Response('{}', { status: 500 });
  if (u.includes('oauth2')) {
    const [a, b, f] = o.body.get('assertion').split('.');
    assert(createVerify('RSA-SHA256').update(a + '.' + b).verify(publicKey, f, 'base64url'), 'firma'); return Response.json({ access_token: 'pase', expires_in: 3600 });
  }
  if (u.includes('googleapis')) assert.equal(o.headers.authorization, 'Bearer pase');
  if (u.endsWith(':sendOobCode')) return Response.json({ oobLink: 'https://rastromx.firebaseapp.com/__/auth/action?apiKey=K&mode=signIn&oobCode=SECRETO&continueUrl=x&lang=en' });
  if (u.endsWith(':lookup')) return Response.json(conCuenta.includes(JSON.parse(o.body).email[0]) ? { users: [{}] } : {});
  if (u.includes('brevo')) return Response.json({ messageId: '1' });
  throw new Error('no esperado ' + u);
};
const nuevo = extra => {
  const m = new Map(); let alarma = null;
  const storage = { get: async k => m.get(k), put: async o => Object.entries(o).forEach(([k, v]) => m.set(k, v)), list: async () => new Map(m), delete: async l => l.forEach(k => m.delete(k)), getAlarm: async () => alarma, setAlarm: async t => { alarma = t; } };
  let fila = Promise.resolve(); const c = new Contador({ storage, blockConcurrencyWhile: f => fila = fila.then(f) });
  return { m, c, env: { SAL: 'sal', FIREBASE_CUENTA: CUENTA, BREVO_CLAVE: 'clave', ENVIO: 'si', CONTADOR: { idFromName: x => x, get: () => ({ fetch: (u, o) => c.fetch(new Request(u, o)) }) }, ...extra } };
};
const pide = async (env, correo, { ip = '1.1.1.1', origen = 'https://rastromx.com', metodo = 'POST', cuerpo } = {}) => {
  const r = await servicio.fetch(new Request('https://s/', { method: metodo, headers: { ...(origen && { origin: origen }), 'cf-connecting-ip': ip }, ...(metodo === 'POST' && { body: cuerpo ?? JSON.stringify({ correo }) }) }), env);
  const t = await r.text(); assert(!t.includes('SECRETO'), 'la respuesta nunca lleva el enlace'); return [r.status, t && JSON.parse(t), r.headers];
};
const mandados = () => red.filter(([u]) => u.includes('brevo')).map(([, o]) => JSON.parse(o.body));
const anotado = []; console.error = (...a) => anotado.push(a.join(' '));

// En ensayo hace todo menos mandar, aunque falte decirlo
for (const ENVIO of [undefined, 'no', 'SI']) { red = []; const [s, d] = await pide(nuevo({ ENVIO }).env, 'ana@example.com'); assert.deepEqual([s, d], [200, { ok: true, ensayo: true }]); assert.equal(mandados().length, 0); }

// Encendido: el correo correcto, con el enlace a rastromx.com
red = []; conCuenta = ['eva@example.com']; let { env, m, c } = nuevo();
let [s, d, h] = await pide(env, ' ana@example.com '); assert.deepEqual([s, d], [200, { ok: true }]); assert.equal(h.get('access-control-allow-origin'), 'https://rastromx.com');
const r2 = await pide(env, 'eva@example.com'); assert.deepEqual(r2[1], d, 'no dice si ya tenía cuenta');
const [ana, eva] = mandados();
assert.match(ana.subject, /Felicidades/); assert.doesNotMatch(eva.subject, /Felicidades/);
assert.deepEqual(ana.to, [{ email: 'ana@example.com' }]); assert.deepEqual(ana.sender, { name: 'RastroMX', email: 'hola@rastromx.com' });
assert(ana.htmlContent.includes('href="https://rastromx.com/mi-rastro.html?mode=signIn&#38;oobCode=SECRETO&#38;apiKey=K"')); assert(ana.textContent.includes('https://rastromx.com/mi-rastro.html?mode=signIn&oobCode=SECRETO&apiKey=K'));
for (const x of [ana, eva]) assert(!/\[(ENLACE|CORREO)\]|firebaseapp/.test(x.htmlContent + x.textContent));
assert(![...m.keys()].some(k => /ana|eva|1\.1\.1/.test(k)), 'el contador no guarda correos ni direcciones');
const pedido = JSON.parse(red.find(([u]) => u.endsWith(':sendOobCode'))[1].body); assert.equal(pedido.returnOobLink, true, 'que Firebase no mande el suyo');

// Lo que se rechaza sin tocar Firebase
red = [];
for (const x of ['', 'sin-arroba', 'a@b', 'a b@example.com', 'a@example.com,b@example.com', '<b>@example.com', 'a@example.com\nBcc: x@example.com', 'a'.repeat(300) + '@example.com', { a: 1 }, null]) assert.equal((await pide(env, x))[0], 400, JSON.stringify(x));
assert.equal((await pide(env, '', { cuerpo: '{' }))[0], 400); assert.equal((await pide(env, '', { cuerpo: ' '.repeat(5000) }))[0], 400);
for (const o of ['https://otro.example', 'https://rastromx.com.otro.example', null]) { const x = await pide(env, 'a@example.com', { origen: o }); assert.equal(x[0], 403); assert.equal(x[2].get('access-control-allow-origin'), null); }
assert.equal((await pide(env, '', { metodo: 'GET' }))[0], 405); assert.equal((await pide(env, '', { metodo: 'OPTIONS' }))[0], 204); assert.equal(red.length, 0);

// Límites, también con todo al mismo tiempo
({ env, m, c } = nuevo());
let l = await Promise.all(Array.from({ length: 8 }, (_, i) => pide(env, i % 2 ? 'Ana+' + i + '@example.com' : 'ana@example.com', { ip: '2.2.2.' + i })));
assert.equal(l.filter(x => x[0] === 200).length, TOPES.correo[0]); assert.equal(l.find(x => x[0] === 429)[1].error, 'muchos');
({ env, m, c } = nuevo()); l = []; for (let i = 0; i < 12; i++) l.push((await pide(env, `p${i}@example.com`, { ip: '2001:db8:1:2::' + i }))[0]); assert.equal(l.filter(x => x === 200).length, TOPES.ip[0]);
({ env, m, c } = nuevo()); m.set('dia:dia', [TOPES.dia[0], Date.now() + 1e6]); assert.deepEqual((await pide(env, 'a@example.com')).slice(0, 2), [429, { error: 'dia' }]);
m.set('dia:dia', [TOPES.dia[0], Date.now() - 1]); assert.equal((await pide(env, 'a@example.com'))[0], 200, 'el límite caduca');
m.set('correo:viejo', [1, Date.now() - 1]); await c.alarm(); assert(!m.has('correo:viejo') && m.has('dia:dia'), 'borra solo lo caducado');

// Si algo falla no se cae ni anota correos
for (const [f, extra] of [['sendOobCode', {}], ['lookup', {}], ['brevo', {}], ['', { FIREBASE_CUENTA: '' }], ['', { BREVO_CLAVE: '' }], ['', { SAL: '' }]]) { falla = f; assert.deepEqual((await pide(nuevo(extra).env, 'privado@example.com')).slice(0, 2), [502, { error: 'envio' }], f); }
assert.equal(anotado.length, 6); assert(!/privado|SECRETO|clave/.test(anotado.join()), 'nada privado en el registro'); console.log('bien', anotado.length);
