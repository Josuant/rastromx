# Correo con el enlace para entrar

Servicio para Cloudflare Workers. Recibe el correo desde `mi-rastro.html`, pide el enlace a Firebase y lo manda desde hola@rastromx.com con el diseño de `../correo`.

**Encendido desde el 29 de diciembre de 2026.** Para apagarlo sin tocar el servicio, deja vacío `ENVIO` en `rastro.js`: el sitio vuelve a ofrecer solo Google. Con `ENVIO` distinto de `si` en `wrangler.jsonc` queda en ensayo: hace todo menos mandar.

## Ponerlo en marcha

Las claves se escriben solo en Cloudflare. Nunca en el repositorio, que es público, ni en un chat.

1. **Brevo:** crear la cuenta, verificar el dominio rastromx.com (pide registros DNS) y crear una clave de API. Brevo cambia los enlaces del correo por unos suyos para contar clics, y en el plan gratuito no se puede apagar: lo dice el aviso de privacidad.
2. **Google Cloud, proyecto rastromx:** crear una cuenta de servicio solo para esto, que pueda leer usuarios de Firebase Authentication y crear enlaces por correo, y con el rol «Usuario de Cloud Datastore», que necesita el resumen semanal para leer quién lo pidió y anotar las bajas. Bajar su clave JSON y pasarla a base64. Con ella se puede entrar a cualquier cuenta y leer lo que guarda: se guarda en Cloudflare y se borra el archivo.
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

## Resumen semanal

`semana.js`. El sitio deja el correo armado en `semana/correo.json` (`recolector/correo_semana.py`) y el servicio agrega «Lo que sigues» y el enlace de baja de cada persona. Sale los lunes desde las 9 a. m. del centro de México, solo si la semana anterior hubo votaciones.

- **Encender y apagar:** `SEMANA` en `si` o `no`, en `wrangler.jsonc`, y volver a subirlo.
- **Probar con una sola cuenta:** `npx wrangler deploy --var PRUEBA:correo@ejemplo.com`. Manda la última edición, una vez, en la siguiente media hora de lunes a miércoles. Para repetir, `correo@ejemplo.com#2`. Al terminar, `npx wrangler deploy`.
- **Tandas:** 15 personas cada media hora y 200 al día, para dejar lugar a los enlaces de entrada. De lunes a miércoles alcanza para unas 600; con más hace falta un plan de paga en Brevo.
- **Nunca repite:** anota a quién le toca antes de mandar. Si algo se corta justo ahí, esa persona no lo recibe esa semana.
- **`BASE`** es la dirección del servicio y `SAL` firma los enlaces de baja: si cambian, los de correos anteriores dejan de servir.

## Probar

`python3 -m pytest pruebas/test_envio.py`. Para cambiar el diseño: `node cuentas/correo/arma.cjs`.
