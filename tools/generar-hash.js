#!/usr/bin/env node
/*
  Genera el hash de la cuenta de administración de Velora.
  Usa el mismo algoritmo que index.html (SHA-256 con sal e iteraciones).

  Solo mostrar el hash:
    node tools/generar-hash.js correo@dominio.com "TuContraseñaSegura"

  Mostrar y aplicarlo directamente en index.html:
    node tools/generar-hash.js correo@dominio.com "TuContraseñaSegura" --aplicar
*/
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');

const args = process.argv.slice(2).filter(a => !a.startsWith('--'));
const aplicar = process.argv.includes('--aplicar');
const [correo, clave] = args;

if (!correo || !clave) {
  console.error('Uso: node tools/generar-hash.js correo@dominio.com "contraseña" [--aplicar]');
  process.exit(1);
}
if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(correo)) { console.error('El correo no es válido.'); process.exit(1); }
if (clave.length < 10) { console.error('Usa una contraseña de al menos 10 caracteres.'); process.exit(1); }

const sha = s => crypto.createHash('sha256').update(s, 'utf8').digest('hex');
const SAL = 'velora.v1';
const email = correo.trim().toLowerCase();
let h = sha(SAL + '|' + email + '|' + clave);
for (let i = 0; i < 1500; i++) h = sha(h + SAL);

console.log('Correo :', email);
console.log('Hash   :', h);

if (aplicar) {
  const archivo = path.join(__dirname, '..', 'index.html');
  let html = fs.readFileSync(archivo, 'utf8');
  const re = /var ADMIN_EMAIL='[^']*', ADMIN_HASH='[^']*';/;
  if (!re.test(html)) { console.error('No encontré ADMIN_EMAIL/ADMIN_HASH en index.html.'); process.exit(1); }
  html = html.replace(re, () => `var ADMIN_EMAIL='${email}', ADMIN_HASH='${h}';`);
  fs.writeFileSync(archivo, html);
  console.log('Listo: index.html actualizado. Haz commit y push para publicarlo.');
} else {
  console.log("Para aplicarlo: agrega --aplicar, o reemplaza a mano la línea 'var ADMIN_EMAIL=...' en index.html.");
}
