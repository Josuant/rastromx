# Correo con el enlace para entrar

Servicio para Cloudflare Workers. Recibe el correo desde `mi-rastro.html`, pide el enlace a Firebase y lo manda desde hola@rastromx.com con el diseño de `../correo`.

**Encendido desde el 29 de diciembre de 2026.** Para apagarlo sin tocar el servicio, deja vacío `ENVIO` en `rastro.js`: el sitio vuelve a ofrecer solo Google. Con `ENVIO` distinto de `si` en `wrangler.jsonc` queda en ensayo: hace todo menos mandar.

## Ponerlo en marcha

Las claves se escriben solo en Cloudflare. Nunca en el repositorio, que es público, ni en un chat.

1. **Brevo:** crear la cuenta, verificar el dominio rastromx.com (pide registros DNS) y crear una clave de API. Brevo cambia los enlaces del correo por unos suyos para contar clics, y en el plan gratuito no se puede apagar: lo dice el aviso de privacidad.
2. **Google Cloud, proyecto rastromx:** crear una cuenta de servicio solo para esto, que pueda leer usuarios de Firebase Authentication y crear enlaces por correo, sin acceso a Firestore. Bajar su clave JSON y pasarla a base64. Con ella se pueden crear enlaces para entrar a cualquier cuenta: se guarda en Cloudflare y se borra el archivo.
3. **Cloudflare:** crear la cuenta y, desde esta carpeta:
   ```
   npx wrangler login
   npx wrangler deploy
   npx wrangler secret put FIREBASE_CUENTA    # el JSON en base64
   npx wrangler secret put BREVO_CLAVE
   npx wrangler secret put SAL                # un texto largo al azar
   ```
4. **Encender:** `ENVIO` en `si` en `wrangler.jsonc` y, en `rastro.js`, `ENVIO` con la dirección que dio Cloudflare.

## Límites

Por hora, 3 por correo y 10 por conexión; 250 al día en total, para no pasarse del plan gratuito de Brevo. Se cambian en `TOPES`. El contador guarda huellas, no correos, y las borra al caducar.

Si el servicio se cae, el sitio pide a Firebase que mande su propio correo.

## Probar

`python3 -m pytest pruebas/test_envio.py`. Para cambiar el diseño: `node cuentas/correo/arma.cjs`.
