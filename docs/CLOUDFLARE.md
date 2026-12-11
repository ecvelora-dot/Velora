# Despliegue en Cloudflare

Hazlo con la **cuenta de Cloudflare del cliente**, así la tienda y los datos quedan a su nombre.

## 1. Requisitos
- Cuenta de Cloudflare (gratis alcanza para empezar).
- Node.js 20 o superior.

## 2. Instalar y entrar
```bash
npm install
npx wrangler login
```
Se abre el navegador: inicia sesión con la cuenta del cliente.

## 3. Crear la base de datos (ya creada: velora-db, id puesto en wrangler.jsonc)
```bash
npx wrangler d1 create velora-db
```
Copia el `database_id` que muestra y pégalo en `wrangler.jsonc`, en lugar de `REEMPLAZAR_POR_EL_ID_DE_LA_BASE`.

## 4. Crear las tablas y cargar los productos
```bash
npm run db:remote
```
Se puede repetir sin riesgo: no duplica productos. (Si ya cambiaste precios, volver a correr `seed.sql` no los pisa.)

## 5. Crear el administrador
Las credenciales no van en el código. Se guardan como secretos:
```bash
npx wrangler secret put ADMIN_EMAIL
npx wrangler secret put ADMIN_PASSWORD
```
La primera vez que se entre con ese correo y contraseña, se crea la cuenta de administración. Usa una contraseña larga y única.
Después de entrar la primera vez, el administrador queda guardado en la base (con la contraseña cifrada).

## 6. Publicar
```bash
npm run deploy
```
Wrangler muestra la dirección, algo como `https://velora.<cuenta>.workers.dev`.

## 7. Probar
1. Abre la dirección: debe verse la tienda con los productos.
2. Haz un pedido de prueba: baja el stock y se abre WhatsApp.
3. Pulsa "Administración" e ingresa con el correo y la contraseña del paso 5. El pedido debe aparecer.
4. Un cliente con cuenta normal **no** puede entrar a administración.

## Entrar con Google (opcional)
1. En Google Cloud Console crea un "ID de cliente de OAuth" tipo *Aplicación web*.
2. En "Orígenes autorizados de JavaScript" agrega la dirección de la tienda.
3. En `wrangler.jsonc`, pon el ID en `vars.GOOGLE_CLIENT_ID` y vuelve a publicar.

El botón de Google aparece solo si el ID está puesto. La administración **nunca** entra con Google, solo con contraseña.

## Dominio propio
En el panel de Cloudflare: Workers & Pages → velora → Settings → Domains & Routes → Add → Custom domain.

## Respaldo
```bash
npx wrangler d1 export velora-db --remote --output=respaldo.sql
```

## Seguridad: qué hace y qué no
- Las contraseñas se guardan cifradas (PBKDF2). Las sesiones usan cookie `HttpOnly` y `Secure`.
- Máximo 5 intentos fallidos por correo y por IP cada 15 minutos.
- Los precios y el total del pedido los calcula el servidor; el navegador no puede cambiarlos.
- El stock se descuenta de forma atómica: dos compras a la vez no venden de más.
- El panel de administración solo responde a la cuenta con rol `admin`.
- Las fotos que se suben desde el panel se guardan en la base (ya reducidas). Para un catálogo muy grande conviene pasar a R2.
- Si el administrador y un cliente tocan el mismo producto al mismo tiempo, gana el último en guardar; el panel se refresca solo cada 45 segundos.

## Pruebas en tu computador
Crea un archivo `.dev.vars` (no se sube a git) con:
```
ADMIN_EMAIL=tu@correo.com
ADMIN_PASSWORD=una-clave-larga
```
y corre `npm run db:local` y luego `npm run dev`.
