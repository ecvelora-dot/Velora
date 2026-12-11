# Velora Jewelry · tienda en Cloudflare (Worker + D1)

Tienda online de joyería de acero con panel de administración.
Todo corre en Cloudflare: el sitio, la API y la base de datos.

- **Tienda** (pública): catálogo, carrito y pedido por WhatsApp. Cada pedido se guarda en la base de datos y descuenta stock.
- **Administración** (con contraseña): panel de ventas, pedidos, inventario y ajustes. Se entra con el botón "Administración".
- **Clientes** (opcional): pueden crear cuenta con correo o con Google para ver sus pedidos.

## Estructura

| Ruta | Qué es |
|---|---|
| `public/` | El sitio (`index.html`) y las fotos (`img/`) |
| `src/worker.js` | La API: login, pedidos, panel |
| `schema.sql` | Tablas de la base D1 |
| `seed.sql` | Los 30 productos iniciales |
| `wrangler.jsonc` | Configuración de Cloudflare |
| `docs/CLOUDFLARE.md` | **Guía paso a paso para desplegar** |

## Arranque rápido

```bash
npm install
npx wrangler login                      # con la cuenta de Cloudflare del cliente
npx wrangler d1 create velora-db        # copia el database_id en wrangler.jsonc
npm run db:remote                       # crea tablas y productos
npx wrangler secret put ADMIN_EMAIL
npx wrangler secret put ADMIN_PASSWORD
npm run deploy
```

Detalles, Google y dominio propio en [`docs/CLOUDFLARE.md`](docs/CLOUDFLARE.md).

## Versiones anteriores

La demo sin servidor (datos en el navegador) y la versión con login en el navegador siguen en la historia de git (rama `main`).
