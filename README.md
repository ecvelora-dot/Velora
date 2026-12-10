# Velora Jewelry

Tienda en línea de joyas de acero inoxidable con panel de administración. Es un sitio estático de un solo archivo (`index.html`): no necesita instalar nada para abrirlo o publicarlo.

## Qué incluye

**Tienda (clientes y visitantes)**
- Catálogo con filtros por categoría y búsqueda.
- Carrito y envío del pedido por WhatsApp.
- Cuenta de cliente: crear cuenta, ingresar con correo y contraseña, o ingresar con Google (opcional).

**Panel de administración (solo cuenta administradora)**
- Hoy: pedidos por confirmar, por cobrar, por reponer y resumen de ventas (mes, pedidos, cobrado, ticket promedio, lo más vendido).
- Pedidos, inventario (precio, stock, publicar u ocultar) y datos de la tienda.

**Separación por rol**
- Cliente o visitante: solo ve la tienda.
- Administración: solo ve el panel. No tiene acceso a la vista de tienda.
- El acceso está en **Iniciar sesión**, arriba a la derecha.

## Estructura

```
index.html                  Sitio completo (tienda + panel)
tools/generar-hash.js       Cambia el correo y la contraseña del administrador
docs/plantilla-pages.yml    Flujo opcional de GitHub Actions para publicar solo index.html
docs/DESPLIEGUE.md          Cómo subirlo a GitHub y publicarlo
docs/CONFIGURACION.md       Administrador, Google, WhatsApp y datos de la tienda
docs/LIMITACIONES.md        Qué es demo y qué falta para producción
.nojekyll                   Evita que GitHub procese el sitio con Jekyll
```

## Probar en tu computadora

Abre `index.html` con doble clic. Todo funciona excepto el ingreso con Google, que requiere una dirección `https://` publicada.

Para probarlo con un servidor local:

```bash
npx serve .
```

## Antes de publicar (obligatorio)

1. Cambia la cuenta de administración: `node tools/generar-hash.js tucorreo@dominio.com "TuContraseñaSegura" --aplicar`
2. Lee [docs/LIMITACIONES.md](docs/LIMITACIONES.md). Este sitio guarda los datos en el navegador de cada persona, no en un servidor.

Pasos completos: [docs/DESPLIEGUE.md](docs/DESPLIEGUE.md).
