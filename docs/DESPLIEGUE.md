# Despliegue en GitHub

## 1. Preparar la cuenta de administración

El archivo trae una cuenta provisional. Cámbiala antes de subir el código.

Requiere [Node.js](https://nodejs.org) (versión 18 o superior).

```bash
cd Velora
node tools/generar-hash.js tucorreo@dominio.com "TuContraseñaSegura" --aplicar
```

- La contraseña debe tener al menos 10 caracteres.
- El comando actualiza `index.html`. No guarda la contraseña en ningún archivo, solo su hash.
- Anota la contraseña en tu gestor de contraseñas. Si la pierdes, vuelve a ejecutar el comando.

## 2. (Opcional) Activar Google

Sigue [CONFIGURACION.md](CONFIGURACION.md#ingreso-con-google). Puedes hacerlo después de publicar, porque necesitas la dirección final del sitio.

## 3. Crear el repositorio en GitHub

1. Entra a <https://github.com/new>.
2. Nombre: `Velora` (o el que prefieras).
3. Visibilidad: **Private** si no quieres que el código sea público. GitHub Pages en repositorios privados requiere un plan de pago; en el plan gratuito el repositorio debe ser **Public**.
4. No marques "Add a README", porque ya existe uno.
5. Pulsa **Create repository**.

## 4. Subir el código

Desde la carpeta del proyecto:

```bash
git init
git add .
git commit -m "Velora: tienda y panel de administración"
git branch -M main
git remote add origin https://github.com/TU_USUARIO/Velora.git
git push -u origin main
```

Reemplaza `TU_USUARIO` por tu usuario u organización de GitHub.

Si GitHub pide contraseña, usa un **token de acceso personal** (Settings > Developer settings > Personal access tokens) o inicia sesión con GitHub CLI: `gh auth login`.

## 5. Activar GitHub Pages

**Opción A (la más simple)**

1. En el repositorio: **Settings > Pages**.
2. En **Build and deployment > Source**, elige **Deploy from a branch**.
3. Branch: `main`, carpeta `/ (root)`. Pulsa **Save**.
4. En 1 a 2 minutos el sitio queda en `https://TU_USUARIO.github.io/Velora/`.

Con esta opción también se publican las carpetas `docs` y `tools`. No contienen secretos, pero si prefieres publicar solo `index.html`, usa la opción B.

**Opción B (publica solo `index.html`, con GitHub Actions)**

1. Copia `docs/plantilla-pages.yml` a `.github/workflows/pages.yml` (crea las carpetas si no existen).
2. En **Settings > Pages > Source**, elige **GitHub Actions**.
3. Haz commit y push. En la pestaña **Actions** corre "Publicar en GitHub Pages" con cada push a `main`. También puedes lanzarlo con **Run workflow**.

## 6. Dominio propio (opcional)

1. En **Settings > Pages > Custom domain**, escribe tu dominio, por ejemplo `www.velora.com`, y guarda.
2. En tu proveedor de dominio, crea un registro **CNAME** de `www` hacia `TU_USUARIO.github.io`.
3. Espera a que GitHub verifique el dominio y marca **Enforce HTTPS**.

## 7. Actualizar el sitio

Cada cambio se publica con:

```bash
git add .
git commit -m "Describe el cambio"
git push
```

## Alternativa: Cloudflare Pages

1. En Cloudflare: **Workers & Pages > Create > Pages > Connect to Git**.
2. Elige el repositorio `Velora`.
3. Framework preset: **None**. Build command: vacío. Build output directory: `/`.
4. Pulsa **Save and Deploy**. La dirección queda como `velora.pages.dev`.

## Problemas frecuentes

| Síntoma | Causa y solución |
|---|---|
| El sitio da error 404 | Pages no está activado (paso 5) o aún está publicando. En la opción B, revisa la pestaña Actions. |
| El flujo falla con "Pages not enabled" | Elige **GitHub Actions** como Source en Settings > Pages y vuelve a ejecutar el flujo. |
| No puedo activar Pages en un repo privado | Requiere plan de pago. Usa un repo público o Cloudflare Pages. |
| El botón de Google no aparece | Falta el ID de cliente o el dominio no está autorizado. Ver CONFIGURACION.md. |
| No puedo entrar como administrador | Revisa que el correo y la contraseña sean los del último `generar-hash`. Tras 5 intentos fallidos se bloquea 30 segundos. |
