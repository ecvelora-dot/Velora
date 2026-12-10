# Limitaciones y siguiente paso

Este sitio es estático: no hay servidor ni base de datos. Es útil para presentar la tienda y probar el flujo, pero no es todavía una tienda de producción.

## Qué significa en la práctica

| Tema | Situación actual |
|---|---|
| Dónde se guardan los datos | En el navegador de cada persona (almacenamiento local). Productos, pedidos, stock y cuentas no se comparten entre dispositivos. |
| Pedidos del administrador | El panel solo ve los pedidos hechos desde el mismo navegador. Los pedidos reales llegan por WhatsApp. |
| Ventas del panel | Se calculan con los pedidos guardados en ese navegador. No reflejan las ventas de todos los clientes. |
| Cuentas de clientes | Existen solo en el navegador donde se crearon. Un cliente no puede entrar desde otro dispositivo con la cuenta de correo. Con Google, la sesión también es local. |
| Seguridad del administrador | El acceso separa las vistas, pero no protege los datos. Cualquier persona con conocimientos técnicos puede saltarse el login desde las herramientas del navegador. |
| Contraseñas | Se guardan como hash, pero el hash del administrador va dentro del código público. Usa una contraseña larga y única. |

## Qué NO hacer con esta versión

- No guardes datos sensibles de clientes (cédula, tarjetas, direcciones completas) esperando que estén protegidos.
- No la uses para cobrar en línea.
- No reutilices en el panel una contraseña que uses en otros servicios.

## Siguiente paso recomendado: servidor y base de datos

Para que el panel muestre las ventas reales y las cuentas queden separadas de verdad:

- **Base de datos:** Cloudflare D1 (productos, pedidos, usuarios).
- **API y login:** Cloudflare Workers, con verificación del token de Google en el servidor y sesiones con cookie segura.
- **Roles:** la API decide qué puede ver cada rol; el panel deja de depender del navegador.
- **Fotos:** Cloudflare R2.
- **Hosting del sitio:** Cloudflare Pages o el mismo GitHub Pages.

Con esto, un pedido hecho por un cliente desde su celular aparece en el panel del administrador en tiempo real, y las cuentas funcionan desde cualquier dispositivo.
