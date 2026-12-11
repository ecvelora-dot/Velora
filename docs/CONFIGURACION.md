# Configuración

> Las secciones "Cuenta de administración" e "Ingreso con Google" aplican solo a la versión con login, guardada en el commit `33dfe1f` del historial de Git. La versión actual no tiene inicio de sesión.

## Cuenta de administración

Una sola cuenta administradora, definida en `index.html` con las variables `ADMIN_EMAIL` y `ADMIN_HASH`.

Para cambiarla:

```bash
node tools/generar-hash.js tucorreo@dominio.com "TuContraseñaSegura" --aplicar
```

Luego haz commit y push (ver [DESPLIEGUE.md](DESPLIEGUE.md#7-actualizar-el-sitio)).

El administrador entra desde **Iniciar sesión > pestaña Administración**. Esta pestaña no usa Google.

## Ingreso con Google

Aplica solo a clientes. El botón aparece cuando `GOOGLE_CLIENT_ID` tiene un valor en `index.html`.

1. Entra a <https://console.cloud.google.com> y crea o elige un proyecto.
2. Ve a **APIs y servicios > Pantalla de consentimiento de OAuth**. Tipo **Externo**, escribe el nombre de la app (Velora Jewelry) y tu correo. Publica la app (estado **En producción**) para que cualquier cliente pueda entrar.
3. Ve a **Credenciales > Crear credenciales > ID de cliente de OAuth**.
4. Tipo de aplicación: **Aplicación web**.
5. En **Orígenes autorizados de JavaScript**, agrega la dirección exacta donde publicaste el sitio:
   - `https://TU_USUARIO.github.io` (sin la ruta `/Velora`)
   - `https://www.tudominio.com` si usas dominio propio
   - `http://localhost:3000` si lo pruebas en local con `npx serve`
6. Crea y copia el ID (termina en `.apps.googleusercontent.com`).
7. En `index.html`, busca esta línea y pega el ID entre las comillas:

   ```js
   var GOOGLE_CLIENT_ID='';
   ```

8. Haz commit y push.

El ID de cliente es público por diseño: no es un secreto y puede ir en el repositorio. **Nunca** pegues un "client secret" en el sitio.

Los cambios en Google pueden tardar unos minutos en aplicarse.

## WhatsApp de la tienda

Los pedidos llegan por WhatsApp. El número está en `index.html`, dentro de `settings`, en `wa:'593991793896'` (código de país sin el signo +). Cámbialo por el número de la tienda.

## Datos de la tienda

Desde el panel, en **Mi tienda**, el administrador completa ciudad, horario, Instagram, pagos y envíos. Se muestran al pie de la tienda.

## Productos, fotos y stock

Se gestionan desde el panel, en **Inventario**. Los productos de ejemplo vienen incluidos en el archivo y se pueden editar, ocultar o eliminar desde ahí.
