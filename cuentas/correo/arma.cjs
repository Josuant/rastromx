/* Arma el correo para entrar: node cuentas/correo/arma.cjs
   Saca nueva.png y regreso.png (encabezados), nueva.html y regreso.html para verlos, y ../envio/plantillas.js, que usa el servicio.
   [ENLACE] y [CORREO] los llena el servicio.
   Los colores se quedan en negro, gris y blanco: los demás son de los partidos. */
const { chromium } = require('playwright'), fs = require('fs'), path = require('path');
const F = n => 'data:font/woff2;base64,' + fs.readFileSync(path.join(__dirname, '../../fuentes', n)).toString('base64');
const SITIO = 'https://rastromx.com/';
const V = {
  nueva: { asunto: '¡Felicidades! Estás a un paso de tu cuenta en RastroMX', previo: 'Toca el botón y empieza a seguir lo que te importa.', t: '¡Felicidades!<br>Estás a un paso', alt: '¡Felicidades! Estás a un paso', 
    p: 'Toca el botón y tu cuenta gratis queda lista. Desde hoy puedes seguir de cerca lo que se decide en la Cámara de Diputados.', b: 'Entrar a RastroMX', h: 'Lo que ya puedes hacer', l: [['Sigue lo que te importa', 'Temas, leyes y diputaciones, con sus novedades en un solo lugar.'], ['Guarda iniciativas', 'En Mi Rastro ves si las aprueban, desechan o retiran.'], ['Llévate los datos', 'Descárgalos gratis para abrirlos en Excel.']] },
  regreso: { asunto: 'Tu enlace para entrar a RastroMX', previo: 'Toca el botón para ver qué cambió en lo que sigues.', t: 'Qué bueno<br>verte de nuevo', alt: 'Qué bueno verte de nuevo',
    p: 'Toca el botón para entrar a tu cuenta y ver qué cambió en lo que sigues y guardaste.', b: 'Entrar a RastroMX', l: [] },
};
const S = "font-family:'Hanken Grotesk',-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;";
const correo = (k, v) => `<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark"><title>${v.asunto}</title>
<style>@media (max-width:480px){.m{padding-left:24px!important;padding-right:24px!important}.bt a{display:block!important}}</style></head>
<body style="margin:0;padding:0;background:#efefec">
<div style="display:none;max-height:0;overflow:hidden">${v.previo}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#efefec"><tr><td align="center" style="padding:24px 12px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;background:#ffffff;border-radius:20px;overflow:hidden">
<tr><td style="background:#111111;border-radius:20px 20px 0 0"><img src="${SITIO}cuentas/correo/${k}.png" width="560" alt="RastroMX. ${v.alt}" style="display:block;width:100%;height:auto;border:0;border-radius:20px 20px 0 0;color:#ffffff;${S}font-size:28px;font-weight:700;line-height:1.3"></td></tr>
<tr><td class="m" style="padding:32px 40px 0;${S}font-size:18px;line-height:1.5;color:#111111">${v.p}</td></tr>
<tr><td class="m bt" style="padding:26px 40px 0"><a href="[ENLACE]" style="display:inline-block;background:#111111;color:#ffffff;${S}font-size:19px;font-weight:700;line-height:24px;text-align:center;text-decoration:none;padding:17px 36px;border-radius:30px">${v.b}</a></td></tr>
<tr><td class="m" style="padding:14px 40px 0;${S}font-size:15px;line-height:1.5;color:#565652">Ábrelo en el mismo navegador donde lo pediste. Sirve una sola vez.</td></tr>
${v.l.length ? `<tr><td class="m" style="padding:34px 40px 0"><table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td style="border-top:3px solid #111111;padding-top:22px;${S}font-size:20px;font-weight:700;line-height:1.3;color:#111111">${v.h}</td></tr></table></td></tr>
<tr><td class="m" style="padding:14px 40px 0"><table role="presentation" width="100%" cellpadding="0" cellspacing="0">${v.l.map(([a, b], i) => `<tr><td width="34" valign="top" style="padding-top:2px"><table role="presentation" cellpadding="0" cellspacing="0"><tr><td width="22" height="22" style="width:22px;height:22px;box-sizing:border-box;border:5px solid #111111;border-radius:11px;font-size:0;line-height:0">&nbsp;</td></tr></table></td><td valign="top" style="padding-bottom:${i < v.l.length - 1 ? 16 : 0}px;${S}font-size:16px;line-height:1.45;color:#565652"><b style="color:#111111">${a}</b><br>${b}</td></tr>`).join('')}</table></td></tr>` : ''}
<tr><td class="m" style="padding:34px 40px 34px;${S}font-size:14px;line-height:1.5;color:#565652">Este correo es para [CORREO]. Si no lo pediste, ignóralo: sin abrir el enlace no pasa nada.<br><br><a href="${SITIO}" style="color:#111111;font-weight:700">RastroMX.com</a> · Sigue las decisiones que mueven a México</td></tr>
</table></td></tr></table></body></html>
`;
const texto = v => `${v.alt}

${v.p.replace('Toca el botón', 'Abre este enlace')}

[ENLACE]

Ábrelo en el mismo navegador donde lo pediste. Sirve una sola vez.

Este correo es para [CORREO]. Si no lo pediste, ignóralo: sin abrir el enlace no pasa nada.

RastroMX.com
`;
const cab = v => `<style>@font-face{font-family:M;src:url(${F('montserrat-alternates-700.woff2')})}@font-face{font-family:H;src:url(${F('hanken-grotesk.woff2')});font-weight:100 900}*{margin:0}body{width:560px;height:330px;background:#111;position:relative;overflow:hidden;color:#fff}
svg{position:absolute;inset:0}h1{position:absolute;left:40px;top:82px;font:700 41px/1.13 M;letter-spacing:-.5px}.lo{position:absolute;left:40px;top:30px;font:700 22px M;display:flex;gap:10px;align-items:center}.lo svg{position:static}</style>
<svg viewBox="0 0 560 330" fill="none" stroke-linecap="round" stroke-linejoin="round"><defs><filter id="g" x="-50%" y="-200%" width="200%" height="500%"><feGaussianBlur stdDeviation="9"/></filter></defs>
<g stroke="#2e2e2c" stroke-width="7"><path d="M600 60H470l-60-60M600 82H461L379 0M600 104H452L348 0"/><path d="M-10 318H250l24 24M330 340l60-60H600"/></g>
<path d="M-10 236H300l50-0 40-40H600" stroke="#4a4a47" stroke-width="11"/><path d="M-10 236H350l40-40H455" stroke="#fff" stroke-width="11"/>
<path d="M200 236H330" stroke="#fff" stroke-width="16" opacity=".75" filter="url(#g)"/>
<circle cx="62" cy="236" r="12" fill="#111" stroke="#fff" stroke-width="7"/><circle cx="455" cy="196" r="34" fill="#fff" opacity=".35" filter="url(#g)"/><circle cx="455" cy="196" r="21" fill="#fff"/></svg>
<div class="lo"><svg width="44" height="22" viewBox="0 0 44 22"><path d="M9 11H35" stroke="#fff" stroke-width="7"/><circle cx="10" cy="11" r="7.5" fill="#111" stroke="#fff" stroke-width="4.5"/><circle cx="34" cy="11" r="9.7" fill="#fff"/></svg>RastroMX</div><h1>${v.t}</h1>
<p style="position:absolute;left:40px;top:262px;font:600 16px H;color:#c9c9c3">Pediste tu enlace</p><p style="position:absolute;left:380px;width:150px;text-align:center;top:230px;font:700 18px M">Mi Rastro</p>`;
(async () => {
  const b = await chromium.launch(), p = await b.newPage({ viewport: { width: 560, height: 330 }, deviceScaleFactor: 2 });
  for (const [k, v] of Object.entries(V)) {
    await p.setContent(cab(v)); await p.evaluate(() => document.fonts.ready); await p.screenshot({ path: path.join(__dirname, k + '.png') });
    fs.writeFileSync(path.join(__dirname, k + '.html'), correo(k, v));
  }
  const sale = Object.fromEntries(Object.entries(V).map(([k, v]) => [k, { asunto: v.asunto, html: correo(k, v), texto: texto(v) }]));
  fs.writeFileSync(path.join(__dirname, '../envio/plantillas.js'), '/* Lo arma cuentas/correo/arma.cjs: no se edita a mano */\nexport default ' + JSON.stringify(sale, null, 1) + ';\n');
  await b.close();
})();
