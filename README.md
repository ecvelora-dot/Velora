# Velora Jewelry

Tienda en línea de joyas de acero inoxidable con panel de administración. Es un sitio estático de un solo archivo (`index.html`): no necesita instalar nada para abrirlo o publicarlo.

## Qué incluye

**Tienda**
- Catálogo con filtros por categoría y búsqueda.
- Carrito y envío del pedido por WhatsApp.

**Panel de administración**
- Hoy: pedidos por confirmar, por cobrar, por reponer y resumen de ventas (mes, pedidos, cobrado, ticket promedio, lo más vendido).
- Pedidos, inventario (precio, stock, publicar u ocultar) y datos de la tienda.

**Cambio de vista**
- Arriba a la derecha hay dos botones, **Tienda** y **Administración**, para pasar de una vista a otra. Es la versión de demostración: no tiene inicio de sesión.
- La versión con login (cliente y administración por separado, y Google) está guardada en el commit `33dfe1f` del historial de Git.

## Estructura

```
index.html                  Sitio completo (tienda + panel)
tools/generar-hash.js       Solo para la versión con login (commit 33dfe1f)
docs/plantilla-pages.yml    Flujo opcional de GitHub Actions para publicar solo index.html
docs/DESPLIEGUE.md          Cómo subirlo a GitHub y publicarlo
docs/CONFIGURACION.md       Administrador, Google, WhatsApp y datos de la tienda
docs/LIMITACIONES.md        Qué es demo y qué falta para producción
.nojekyll                   Evita que GitHub procese el sitio con Jekyll
```

## Probar en tu computadora

Abre `index.html` con doble clic.

Para probarlo con un servidor local:

```bash
npx serve .
```

## Antes de publicar

Lee [docs/LIMITACIONES.md](docs/LIMITACIONES.md). Esta versión no tiene inicio de sesión: cualquiera que abra el sitio puede entrar a la vista de Administración, y los datos se guardan en el navegador de cada persona, no en un servidor.

Pasos completos: [docs/DESPLIEGUE.md](docs/DESPLIEGUE.md).
