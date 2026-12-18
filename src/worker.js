// Velora: API en Cloudflare Workers + D1. Los archivos estáticos salen de ./public.
const SESSION_DAYS = 14;
const COOKIE = 'velora_session';
const PBKDF2_ITER = 100000; // máximo permitido por Workers
const enc = new TextEncoder();

const json = (data, status = 200, headers = {}) =>
  new Response(JSON.stringify(data), {
    status,
    headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store', 'x-content-type-options': 'nosniff', 'referrer-policy': 'strict-origin-when-cross-origin', ...headers },
  });
const fail = (status, error) => json({ ok: false, error }, status);

const hex = (buf) => [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, '0')).join('');
const sha256 = async (s) => hex(await crypto.subtle.digest('SHA-256', enc.encode(s)));
const rand = (n = 32) => hex(crypto.getRandomValues(new Uint8Array(n)).buffer);

async function hashPass(pass, salt) {
  const key = await crypto.subtle.importKey('raw', enc.encode(pass), 'PBKDF2', false, ['deriveBits']);
  const bits = await crypto.subtle.deriveBits(
    { name: 'PBKDF2', hash: 'SHA-256', salt: enc.encode(salt), iterations: PBKDF2_ITER }, key, 256);
  return hex(bits);
}
function safeEq(a, b) {
  if (a.length !== b.length) return false;
  let r = 0;
  for (let i = 0; i < a.length; i++) r |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return r === 0;
}

const emailOk = (e) => typeof e === 'string' && e.length <= 120 && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(e);
const clean = (s, max = 200) => String(s ?? '').trim().slice(0, max);

function getCookie(req, name) {
  const m = (req.headers.get('cookie') || '').match(new RegExp('(?:^|; )' + name + '=([^;]*)'));
  return m ? m[1] : null;
}
const cookieHeader = (value, maxAge) =>
  `${COOKIE}=${value}; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=${maxAge}`;

async function currentUser(req, env) {
  const tok = getCookie(req, COOKIE);
  if (!tok) return null;
  const th = await sha256(tok);
  return env.DB.prepare(
    `SELECT u.id, u.email, u.name, u.role FROM sessions s JOIN users u ON u.id = s.user_id
     WHERE s.token_hash = ? AND s.expires_at > ?`).bind(th, Date.now()).first();
}

async function startSession(env, user) {
  const tok = rand(32);
  const exp = Date.now() + SESSION_DAYS * 864e5;
  await env.DB.batch([
    env.DB.prepare('DELETE FROM sessions WHERE expires_at < ?').bind(Date.now()),
    env.DB.prepare('INSERT INTO sessions(token_hash,user_id,expires_at) VALUES(?,?,?)').bind(await sha256(tok), user.id, exp),
  ]);
  return cookieHeader(tok, SESSION_DAYS * 86400);
}

async function tooManyAttempts(env, key, max = 5) {
  const r = await env.DB.prepare('SELECT COUNT(*) c FROM login_attempts WHERE k = ? AND ts > ?')
    .bind(key, Date.now() - 15 * 60e3).first();
  return r.c >= max;
}
const noteAttempt = (env, key) =>
  env.DB.prepare('INSERT INTO login_attempts(k,ts) VALUES(?,?)').bind(key, Date.now()).run();
const clearAttempts = (env, key) => env.DB.prepare('DELETE FROM login_attempts WHERE k = ?').bind(key).run();

const publicUser = (u) => (u ? { id: u.id, email: u.email, name: u.name, role: u.role } : null);

/* ---------- auth ---------- */
async function login(req, env) {
  const b = await req.json().catch(() => ({}));
  const email = clean(b.email, 120).toLowerCase();
  const pass = String(b.password || '');
  if (!emailOk(email) || !pass) return fail(400, 'Escribe tu correo y contraseña.');
  const ip = req.headers.get('cf-connecting-ip') || '-';
  // 5 fallos por correo desde la misma conexión, 20 por conexión. Así un extraño no puede bloquear al admin.
  const keys = ['e:' + email + '|' + ip, 'i:' + ip];
  if (await tooManyAttempts(env, keys[0], 5) || await tooManyAttempts(env, keys[1], 20))
    return fail(429, 'Demasiados intentos. Espera 15 minutos.');

  let user = await env.DB.prepare('SELECT * FROM users WHERE email = ?').bind(email).first();

  // Primer administrador: se crea al entrar con las credenciales guardadas como secretos.
  if (!user && env.ADMIN_EMAIL && env.ADMIN_PASSWORD && email === env.ADMIN_EMAIL.toLowerCase()
      && safeEq(pass, env.ADMIN_PASSWORD)) {
    const salt = rand(16);
    const hash = await hashPass(pass, salt);
    const r = await env.DB.prepare(
      "INSERT INTO users(email,name,role,pass_hash,pass_salt,created_at) VALUES(?,?, 'admin', ?,?,?)")
      .bind(email, 'Administración', hash, salt, Date.now()).run();
    user = { id: r.meta.last_row_id, email, name: 'Administración', role: 'admin', pass_hash: hash, pass_salt: salt };
  }

  let ok = false;
  if (user && user.pass_hash) ok = safeEq(await hashPass(pass, user.pass_salt), user.pass_hash);
  else await hashPass(pass, 'relleno'); // tiempo parecido si el usuario no existe
  if (!ok) {
    await Promise.all(keys.map((k) => noteAttempt(env, k)));
    return fail(401, 'Correo o contraseña incorrectos.');
  }
  // los clientes ya no inician sesión: se identifican por su número al hacer el pedido
  if (user.role !== 'admin') return fail(403, 'El ingreso es solo para el equipo de Velora. Para comprar no necesitas cuenta.');
  await Promise.all(keys.map((k) => clearAttempts(env, k)));
  const cookie = await startSession(env, user);
  return json({ ok: true, user: publicUser(user) }, 200, { 'set-cookie': cookie });
}

async function register(req, env) {
  if (!env.ALLOW_CLIENT_ACCOUNTS) return fail(410, 'Para comprar no necesitas cuenta: deja tu número en el carrito.');
  const b = await req.json().catch(() => ({}));
  const email = clean(b.email, 120).toLowerCase();
  const name = clean(b.name, 80);
  const pass = String(b.password || '');
  if (!name) return fail(400, 'Escribe tu nombre.');
  if (!emailOk(email)) return fail(400, 'Correo no válido.');
  if (pass.length < 8 || pass.length > 100) return fail(400, 'La contraseña debe tener al menos 8 caracteres.');
  if (env.ADMIN_EMAIL && email === env.ADMIN_EMAIL.toLowerCase()) return fail(409, 'Ese correo no está disponible.');
  const ip = req.headers.get('cf-connecting-ip') || '-';
  const made = await env.DB.prepare('SELECT COUNT(*) c FROM login_attempts WHERE k = ? AND ts > ?').bind('r:' + ip, Date.now() - 3600e3).first();
  if (made.c >= 5) return fail(429, 'Se crearon varias cuentas desde esta conexión. Intenta en una hora.');
  const exists = await env.DB.prepare('SELECT id FROM users WHERE email = ?').bind(email).first();
  if (exists) return fail(409, 'Ya existe una cuenta con ese correo.');
  const salt = rand(16);
  const hash = await hashPass(pass, salt);
  const r = await env.DB.prepare(
    "INSERT INTO users(email,name,role,pass_hash,pass_salt,created_at) VALUES(?,?, 'cliente', ?,?,?)")
    .bind(email, name, hash, salt, Date.now()).run();
  const user = { id: r.meta.last_row_id, email, name, role: 'cliente' };
  await noteAttempt(env, 'r:' + ip);
  return json({ ok: true, user: publicUser(user) }, 200, { 'set-cookie': await startSession(env, user) });
}

async function googleLogin(req, env) {
  if (!env.GOOGLE_CLIENT_ID) return fail(400, 'El acceso con Google no está configurado.');
  const b = await req.json().catch(() => ({}));
  const cred = String(b.credential || '');
  if (!cred) return fail(400, 'Falta la credencial de Google.');
  if (!env.ALLOW_CLIENT_ACCOUNTS) return fail(410, 'Para comprar no necesitas cuenta: deja tu número en el carrito.');
  const r = await fetch('https://oauth2.googleapis.com/tokeninfo?id_token=' + encodeURIComponent(cred));
  if (!r.ok) return fail(401, 'Google no validó el acceso.');
  const t = await r.json();
  if (t.aud !== env.GOOGLE_CLIENT_ID || !(t.email_verified === 'true' || t.email_verified === true) || !t.sub)
    return fail(401, 'Google no validó el acceso.');
  const email = clean(t.email, 120).toLowerCase();
  let user = await env.DB.prepare('SELECT * FROM users WHERE google_sub = ?').bind(t.sub).first();
  if (!user) {
    const byMail = await env.DB.prepare('SELECT * FROM users WHERE email = ?').bind(email).first();
    if (byMail) {
      // Un administrador nunca entra con Google: solo con su contraseña.
      if (byMail.role === 'admin') return fail(403, 'Esta cuenta entra con contraseña.');
      await env.DB.prepare('UPDATE users SET google_sub = ? WHERE id = ?').bind(t.sub, byMail.id).run();
      user = byMail;
    } else {
      if (env.ADMIN_EMAIL && email === env.ADMIN_EMAIL.toLowerCase()) return fail(403, 'Esta cuenta entra con contraseña.');
      const ins = await env.DB.prepare(
        "INSERT INTO users(email,name,role,google_sub,created_at) VALUES(?,?, 'cliente', ?,?)")
        .bind(email, clean(t.name || email.split('@')[0], 80), t.sub, Date.now()).run();
      user = { id: ins.meta.last_row_id, email, name: clean(t.name || email, 80), role: 'cliente' };
    }
  }
  if (user.role === 'admin') return fail(403, 'Esta cuenta entra con contraseña.');
  return json({ ok: true, user: publicUser(user) }, 200, { 'set-cookie': await startSession(env, user) });
}

async function changePassword(req, env, u) {
  const b = await req.json().catch(() => ({}));
  const next = String(b.next || '');
  if (next.length < 8 || next.length > 100) return fail(400, 'La nueva contraseña debe tener al menos 8 caracteres.');
  const row = await env.DB.prepare('SELECT pass_hash, pass_salt FROM users WHERE id = ?').bind(u.id).first();
  if (row.pass_hash) {
    const ip = req.headers.get('cf-connecting-ip') || '-';
    if (await tooManyAttempts(env, 'p:' + u.id, 5)) return fail(429, 'Demasiados intentos. Espera 15 minutos.');
    if (!safeEq(await hashPass(String(b.current || ''), row.pass_salt), row.pass_hash)) {
      await noteAttempt(env, 'p:' + u.id); void ip;
      return fail(401, 'La contraseña actual no es correcta.');
    }
  }
  const salt = rand(16);
  const tok = getCookie(req, COOKIE);
  await env.DB.batch([
    env.DB.prepare('UPDATE users SET pass_hash = ?, pass_salt = ? WHERE id = ?').bind(await hashPass(next, salt), salt, u.id),
    // cierra las demás sesiones abiertas de esa cuenta
    env.DB.prepare('DELETE FROM sessions WHERE user_id = ? AND token_hash <> ?').bind(u.id, await sha256(tok || '')),
  ]);
  return json({ ok: true });
}

async function resetCustomerPassword(env, id) {
  const u = await env.DB.prepare("SELECT id, email FROM users WHERE id = ? AND role = 'cliente'").bind(id).first();
  if (!u) return fail(404, 'Cliente no encontrado.');
  if (u.email.startsWith('tel:')) return fail(400, 'Este cliente compra con su número: no usa contraseña.');
  const abc = 'abcdefghjkmnpqrstuvwxyzABCDEFGHJKMNPQRSTUVWXYZ23456789';
  const temp = [...crypto.getRandomValues(new Uint8Array(10))].map((n) => abc[n % abc.length]).join('');
  const salt = rand(16);
  await env.DB.batch([
    env.DB.prepare('UPDATE users SET pass_hash = ?, pass_salt = ? WHERE id = ?').bind(await hashPass(temp, salt), salt, id),
    env.DB.prepare('DELETE FROM sessions WHERE user_id = ?').bind(id),
  ]);
  return json({ ok: true, temp });
}

async function logout(req, env) {
  const tok = getCookie(req, COOKIE);
  if (tok) await env.DB.prepare('DELETE FROM sessions WHERE token_hash = ?').bind(await sha256(tok)).run();
  return json({ ok: true }, 200, { 'set-cookie': cookieHeader('', 0) });
}

/* ---------- tienda ---------- */
const imgUrl = (r) => (r.img && r.img.startsWith('data:') ? `/api/img/${encodeURIComponent(r.id)}?v=${r.updated_at}` : r.img || '');
const rowToProduct = (r) => ({
  id: r.id, code: r.code, name: r.name, cat: r.cat, price: r.price, stock: r.stock,
  pub: !!r.pub, img: imgUrl(r), desc: r.descr || '',
});
// Solo las columnas necesarias: la foto completa (data:) NO viaja en la lista.
const PRODUCT_COLS = "id,code,name,cat,price,stock,pub,descr,updated_at,CASE WHEN img LIKE 'data:%' THEN 'data:' ELSE img END AS img";

async function productImage(env, id) {
  const r = await env.DB.prepare('SELECT img FROM products WHERE id = ?').bind(id).first();
  const m = r && r.img && /^data:(image\/[a-z+]+);base64,(.+)$/.exec(r.img);
  if (!m) return new Response('No encontrada', { status: 404 });
  const bin = Uint8Array.from(atob(m[2]), (c) => c.charCodeAt(0));
  return new Response(bin, { headers: { 'content-type': m[1], 'cache-control': 'public, max-age=31536000, immutable' } });
}

async function readSettings(env) {
  const { results } = await env.DB.prepare('SELECT k,v FROM settings').all();
  const s = {};
  for (const r of results) { try { s[r.k] = JSON.parse(r.v); } catch { s[r.k] = r.v; } }
  return s;
}

async function catalog(env) {
  const [{ results }, settings] = await Promise.all([
    env.DB.prepare(`SELECT ${PRODUCT_COLS} FROM products WHERE pub = 1 ORDER BY rowid`).all(),
    readSettings(env),
  ]);
  // al público solo se le muestra lo necesario
  const pub = {};
  for (const k of ['wa', 'city', 'hours', 'ig', 'pay', 'ship', 'xmas', 'low', 'cats', 'catsOff']) if (k in settings) pub[k] = settings[k];
  return json({ ok: true, products: results.map(rowToProduct), settings: pub, googleClientId: env.GOOGLE_CLIENT_ID || '' });
}

// "099 123 4567", "+593 99 123 4567", "0991234567" -> "593991234567"; null si no parece un número
function normPhone(raw) {
  let d = String(raw || '').replace(/\D/g, '');
  if (d.startsWith('00')) d = d.slice(2);
  if (d.length === 13 && d.startsWith('5930')) d = '593' + d.slice(4);
  if (d.length === 10 && d.startsWith('0')) d = '593' + d.slice(1);
  else if (d.length === 9 && d.startsWith('9')) d = '593' + d;
  return d.length >= 8 && d.length <= 15 ? d : null;
}

async function createOrder(req, env) {
  const b = await req.json().catch(() => ({}));
  const ip = req.headers.get('cf-connecting-ip') || '-';
  // Freno anti-spam: máximo 6 pedidos cada 15 minutos por conexión (evita que alguien "reserve" todo el stock).
  const recent = await env.DB.prepare('SELECT COUNT(*) c FROM login_attempts WHERE k = ? AND ts > ?')
    .bind('o:' + ip, Date.now() - 15 * 60e3).first();
  if (recent.c >= 6) return fail(429, 'Hiciste varios pedidos seguidos. Espera unos minutos o escríbenos por WhatsApp.');
  const name = clean(b.name, 80);
  const delivery = b.delivery === 'envio' ? 'envio' : 'retiro';
  const address = delivery === 'envio' ? clean(b.address, 200) : '';
  const note = clean(b.note, 300);
  const gift = b.gift ? 1 : 0;
  const giftMsg = gift ? clean(b.giftMsg, 150) : '';
  if (!name) return fail(400, 'Escribe tu nombre.');
  const phone = normPhone(b.phone);
  if (!phone) return fail(400, 'Escribe tu número de WhatsApp (ej: 099 123 4567).');
  const key = 'tel:' + phone; // el número identifica al cliente en el panel (se guarda en la columna de contacto)
  if (delivery === 'envio' && !address) return fail(400, 'Escribe a dónde enviamos.');
  const want = new Map();
  for (const it of Array.isArray(b.items) ? b.items.slice(0, 40) : []) {
    const qty = Math.floor(+it.qty);
    if (it && typeof it.id === 'string' && qty > 0 && qty <= 99) want.set(it.id, (want.get(it.id) || 0) + qty);
  }
  if (!want.size) return fail(400, 'El carrito está vacío.');
  if (want.size > 20) return fail(400, 'Máximo 20 productos distintos por pedido. Divide tu compra en dos pedidos.');

  const ids = [...want.keys()];
  const { results: prods } = await env.DB.prepare(
    `SELECT id,code,cat,name,price,stock FROM products WHERE pub = 1 AND id IN (${ids.map(() => '?').join(',')})`).bind(...ids).all();
  if (prods.length !== ids.length) return fail(409, 'Algún producto ya no está disponible. Actualiza la página.');
  for (const p of prods) if (p.stock < want.get(p.id))
    return fail(409, `No hay suficiente stock de «${p.name}» (quedan ${p.stock}).`);

  const total = Math.round(prods.reduce((s, p) => s + p.price * want.get(p.id), 0) * 100) / 100;
  const ts = Date.now();
  const nonce = rand(12);
  const OID = '(SELECT id FROM orders WHERE nonce = ?)';
  const list = prods.map((p) => [p.id, want.get(p.id), p.name, p.price]);
  // 7 sentencias fijas por pedido, sin importar cuántos productos (límite de 50 consultas del plan gratis).
  const stmts = [
    // 0) registra al cliente por su número, o actualiza su nombre si ya compró antes (mismo número = mismo cliente)
    env.DB.prepare(`INSERT INTO users(email,name,role,created_at) VALUES(?,?,'cliente',?)
      ON CONFLICT(email) DO UPDATE SET name = excluded.name WHERE users.role = 'cliente'`).bind(key, name, ts),
    // 1) descuenta todo el stock de una vez; si algo queda negativo, CHECK(stock >= 0) deshace el lote completo
    env.DB.prepare(`UPDATE products SET updated_at = ?, stock = stock - CASE id ${list.map(() => 'WHEN ? THEN ?').join(' ')} END
      WHERE id IN (${list.map(() => '?').join(',')})`).bind(ts, ...list.flatMap((l) => [l[0], l[1]]), ...list.map((l) => l[0])),
    // 2) el número V-0001… se calcula dentro de la transacción: dos compras nunca chocan
    env.DB.prepare(`INSERT INTO orders(id,nonce,user_id,ts,name,delivery,address,note,gift,gift_msg,status,paid,total)
      SELECT 'V-' || printf('%04d', COALESCE(MAX(CAST(substr(id,3) AS INTEGER)),0) + 1),?,(SELECT id FROM users WHERE email = ?),?,?,?,?,?,?,?,'nuevo',0,? FROM orders`)
      .bind(nonce, key, ts, name, delivery, address, note, gift, giftMsg, total),
    // 3) copia fija de nombre y precio: si luego cambian, el historial no se altera
    env.DB.prepare(`INSERT INTO order_items(order_id,product_id,name,qty,price)
      SELECT ${OID}, column1, column3, column2, column4 FROM (VALUES ${list.map(() => '(?,?,?,?)').join(',')})`)
      .bind(nonce, ...list.flat()),
    // 4) movimientos de inventario
    env.DB.prepare(`INSERT INTO moves(ts,name,d,why) SELECT ?, name, -qty, 'Pedido ' || order_id FROM order_items WHERE order_id = ${OID}`)
      .bind(ts, nonce),
  ];
  // 5) historial y 6) número asignado
  stmts.push(env.DB.prepare(`INSERT INTO order_events(order_id,ts,what) VALUES(${OID},?,'Pedido recibido')`).bind(nonce, ts));
  stmts.push(env.DB.prepare('SELECT id FROM orders WHERE nonce = ?').bind(nonce));
  let res;
  try {
    res = await env.DB.batch(stmts);
  } catch (e) {
    if (/CHECK constraint/i.test(String(e && e.message || e)))
      return fail(409, 'Alguien compró antes que tú y ya no alcanza el stock. Actualiza la página.');
    throw e;
  }
  await noteAttempt(env, 'o:' + ip);
  const oid = res[res.length - 1].results[0].id;
  // se devuelve exactamente lo que quedó guardado: el mensaje de WhatsApp usa estos números, no los del navegador
  const byIdP = Object.fromEntries(prods.map((p) => [p.id, p]));
  const items = list.map(([id, qty, name, price]) => ({ id, name, qty, price, code: byIdP[id].code || '', cat: byIdP[id].cat || '',
    line: Math.round(qty * price * 100) / 100 }));
  return json({ ok: true, order: { id: oid, total, ts, items } });
}

/* ---------- administración ---------- */
async function adminState(env) {
  const [prods, ords, items, mv, settings, ev] = await Promise.all([
    env.DB.prepare(`SELECT ${PRODUCT_COLS} FROM products ORDER BY rowid DESC`).all(),
    env.DB.prepare(`SELECT o.*, u.email AS email FROM orders o LEFT JOIN users u ON u.id = o.user_id WHERE o.ts > ?1 OR o.status IN ('nuevo','confirmado') ORDER BY o.ts DESC LIMIT 3000`).bind(Date.now() - 120 * 864e5).all(),
    env.DB.prepare(`SELECT i.* FROM order_items i JOIN orders o ON o.id = i.order_id WHERE o.ts > ?1 OR o.status IN ('nuevo','confirmado')`).bind(Date.now() - 120 * 864e5).all(),
    env.DB.prepare('SELECT ts,name,d,why FROM moves ORDER BY id DESC LIMIT 150').all(),
    readSettings(env),
    env.DB.prepare(`SELECT e.order_id, e.ts, e.what FROM order_events e JOIN orders o ON o.id = e.order_id WHERE o.ts > ?1 OR o.status IN ('nuevo','confirmado') ORDER BY e.ts`).bind(Date.now() - 120 * 864e5).all(),
  ]);
  const evs = {};
  for (const e of ev.results) (evs[e.order_id] ||= []).push({ ts: e.ts, what: e.what });
  const byOrder = {};
  for (const it of items.results) (byOrder[it.order_id] ||= []).push({ id: it.product_id, name: it.name, qty: it.qty, price: it.price });
  return json({
    ok: true,
    products: prods.results.map(rowToProduct),
    orders: ords.results.map((o) => ({
      id: o.id, ts: o.ts, name: o.name, delivery: o.delivery, address: o.address, note: o.note,
      status: o.status, paid: !!o.paid, total: o.total, items: byOrder[o.id] || [], gift: !!o.gift, giftMsg: o.gift_msg || '', email: o.email || '', events: evs[o.id] || [],
    })),
    moves: mv.results,
    settings,
  });
}

// Pulso liviano para las alertas del panel: una sola consulta con índices, sin descargar pedidos.
// La "firma" cambia cuando entra un pedido o cuando cualquier pedido cambia de estado o de cobro.
async function pulse(env) {
  const r = await env.DB.prepare(`SELECT
      (SELECT id FROM orders ORDER BY ts DESC LIMIT 1) last_id,
      (SELECT MAX(ts) FROM orders) last_ts,
      (SELECT MAX(id) FROM order_events) ev,
      (SELECT COUNT(*) FROM orders WHERE status = 'nuevo') n,
      (SELECT COUNT(*) FROM orders WHERE status = 'confirmado') c`).first();
  return json({ ok: true, lastId: r.last_id || '', lastTs: r.last_ts || 0, sig: [r.last_ts || 0, r.ev || 0, r.n, r.c].join('|'), nuevo: r.n, confirmado: r.c });
}

const CATS = ['anillos-mujer', 'anillos-hombre', 'cinturones', 'gafas', 'navidad', 'juguetes',
  'Aretes', 'Collares', 'Pulseras', 'Dijes', 'Diademas', 'Vinchas', 'Moños y tocados', 'Fashion'];
const SETTING_KEYS = ['wa', 'city', 'hours', 'ig', 'pay', 'ship', 'xmas', 'low'];
// Categorías creadas desde el panel: [{k:'aretes', l:'Aretes'}]. Se guardan en settings (sin cambiar la base de datos).
const BASE_CATS = ['anillos-mujer', 'anillos-hombre', 'cinturones', 'gafas', 'navidad', 'juguetes'];
function cleanCats(list) {
  if (!Array.isArray(list)) return null;
  const out = [], seen = new Set();
  for (const c of list.slice(0, 40)) {
    const k = String(c && c.k || '').toLowerCase().slice(0, 40), l = clean(c && c.l, 40);
    if (!/^[a-z0-9]+(-[a-z0-9]+)*$/.test(k) || !l || seen.has(k)) continue;
    seen.add(k); out.push({ k, l });
  }
  return out;
}

async function adminSync(req, env) {
  const b = await req.json().catch(() => null);
  if (!b) return fail(400, 'Datos no válidos.');
  const now = Date.now();
  const stmts = [];
  for (const p of Array.isArray(b.products) ? b.products.slice(0, 200) : []) {
    const id = clean(p.id, 40);
    const price = Math.round(+p.price * 100) / 100, stock = Math.floor(+p.stock); // precios siempre con 2 decimales
    const keepImg = typeof p.img === 'string' && p.img.startsWith('/api/img/'); // foto ya guardada: no se toca
    const img = typeof p.img === 'string' && p.img.length <= 400000 &&
      (p.img === '' || p.img.startsWith('/img/') || p.img.startsWith('data:image/')) ? p.img : '';
    const base = Number.isFinite(+p._base) ? Math.floor(+p._base) : null;
    if (!id || !clean(p.name) || !(price >= 0) || !(stock >= 0)) return fail(400, 'Producto no válido: ' + id);
    const hasImg = keepImg || !!img;
    stmts.push(env.DB.prepare(
      `INSERT INTO products(id,code,name,cat,price,stock,pub,img,descr,updated_at) VALUES(?1,?2,?3,?4,?5,?6,?7,?8,?9,?10)
       ON CONFLICT(id) DO UPDATE SET code=excluded.code,name=excluded.name,cat=excluded.cat,price=excluded.price,
       stock=CASE WHEN ?11 IS NULL THEN excluded.stock ELSE MAX(0, products.stock + excluded.stock - ?11) END,
       pub=excluded.pub,img=CASE WHEN ?12 THEN products.img ELSE excluded.img END,descr=excluded.descr,updated_at=excluded.updated_at`)
      .bind(id, clean(p.code, 30), clean(p.name, 120), clean(p.cat, 40) || CATS[0], price, stock,
        p.pub && hasImg ? 1 : 0, keepImg ? '' : img, clean(p.desc, 400), now, base, keepImg ? 1 : 0));
  }
  for (const id of Array.isArray(b.deleted) ? b.deleted.slice(0, 200) : [])
    stmts.push(env.DB.prepare('DELETE FROM products WHERE id = ?').bind(clean(id, 40)));
  for (const o of Array.isArray(b.orders) ? b.orders.slice(0, 200) : []) {
    if (!['nuevo', 'confirmado', 'entregado', 'cancelado'].includes(o.status)) return fail(400, 'Estado no válido.');
    const oid = clean(o.id, 20), paid = o.paid ? 1 : 0;
    if (o.status === 'cancelado') {
      // devuelve el stock UNA sola vez: solo si el pedido aún no estaba cancelado (seguro ante dos pestañas)
      const notYet = "EXISTS (SELECT 1 FROM orders WHERE id = ?1 AND status <> 'cancelado')";
      stmts.push(env.DB.prepare(`UPDATE products SET updated_at = ?2, stock = stock + COALESCE((SELECT SUM(qty) FROM order_items
        WHERE order_id = ?1 AND product_id = products.id), 0) WHERE id IN (SELECT product_id FROM order_items WHERE order_id = ?1) AND ${notYet}`)
        .bind(oid, now));
      stmts.push(env.DB.prepare(`INSERT INTO moves(ts,name,d,why) SELECT ?2, name, qty, 'Cancelación ' || order_id FROM order_items
        WHERE order_id = ?1 AND ${notYet}`).bind(oid, now));
    }
    const LABEL = { nuevo: 'Vuelto a por confirmar', confirmado: 'Confirmado', entregado: 'Entregado', cancelado: 'Cancelado' };
    // historial: se registra solo si el estado o el cobro cambian de verdad
    stmts.push(env.DB.prepare('INSERT INTO order_events(order_id,ts,what) SELECT id,?,? FROM orders WHERE id = ? AND status <> ?')
      .bind(now, LABEL[o.status], oid, o.status));
    stmts.push(env.DB.prepare('INSERT INTO order_events(order_id,ts,what) SELECT id,?,? FROM orders WHERE id = ? AND paid <> ?')
      .bind(now, paid ? 'Marcado como cobrado' : 'Marcado por cobrar', oid, paid));
    stmts.push(env.DB.prepare('UPDATE orders SET status = ?, paid = ? WHERE id = ?').bind(o.status, paid, oid));
  }
  if (b.settings && typeof b.settings === 'object') {
    const st = b.settings;
    if ('wa' in st && !/^\d{8,15}$/.test(String(st.wa))) return fail(400, 'El WhatsApp debe tener solo números, con código de país (ej. 593991234567).');
    if ('low' in st && !(Number.isInteger(+st.low) && +st.low >= 0 && +st.low <= 99)) return fail(400, 'El aviso de stock bajo debe ser un número entre 0 y 99.');
    if ('catsOff' in st) {
      if (!Array.isArray(st.catsOff)) return fail(400, 'La lista de categorías no es válida.');
      const off = [...new Set(st.catsOff.map(String).filter((k) => BASE_CATS.includes(k)))];
      stmts.push(env.DB.prepare('INSERT INTO settings(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v').bind('catsOff', JSON.stringify(off)));
    }
    if ('cats' in st) {
      const cats = cleanCats(st.cats);
      if (!cats) return fail(400, 'La lista de categorías no es válida.');
      stmts.push(env.DB.prepare('INSERT INTO settings(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v').bind('cats', JSON.stringify(cats)));
    }
    for (const k of SETTING_KEYS) if (k in st) {
      const v = k === 'xmas' ? !!st[k] : k === 'low' ? +st[k] : clean(st[k], 160);
      stmts.push(env.DB.prepare('INSERT INTO settings(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v').bind(k, JSON.stringify(v)));
    }
  }
  for (const m of Array.isArray(b.moves) ? b.moves.slice(0, 100) : [])
    stmts.push(env.DB.prepare('INSERT INTO moves(ts,name,d,why) VALUES(?,?,?,?)')
      .bind(Math.floor(+m.ts) || now, clean(m.name, 120), Math.floor(+m.d) || 0, clean(m.why, 80)));
  // el panel envía por lotes; este tope protege el límite de consultas por petición
  if (stmts.length > 45) return fail(413, 'Demasiados cambios a la vez. Recarga el panel e intenta de nuevo.');
  if (stmts.length) await env.DB.batch(stmts);
  return json({ ok: true });
}

/* ---------- analítica (todo el historial, agregado en la base) ---------- */
// Venta = pedido confirmado o entregado. Los "por confirmar" aún no son venta y los cancelados nunca lo son.
// Ecuador = UTC-5: los días se cortan a la medianoche local
const LOCAL = "(ts/1000 - 18000)";
async function analytics(env) {
  const since = Date.now() - 800 * 864e5;
  const [days, items, years, cust] = await Promise.all([
    env.DB.prepare(`SELECT date(${LOCAL},'unixepoch') d, COUNT(*) n, ROUND(SUM(total),2) total, SUM(gift) gifts,
      SUM(CASE WHEN paid=1 THEN total ELSE 0 END) paid FROM orders WHERE status IN ('confirmado','entregado') AND ts > ? GROUP BY d ORDER BY d`).bind(since).all(),
    env.DB.prepare(`SELECT date(${LOCAL.replace('ts','o.ts')},'unixepoch') d, i.name, COALESCE(p.cat,'') cat, SUM(i.qty) qty, ROUND(SUM(i.qty*i.price),2) amount
      FROM order_items i JOIN orders o ON o.id = i.order_id LEFT JOIN products p ON p.id = i.product_id
      WHERE o.status IN ('confirmado','entregado') AND o.ts > ? GROUP BY d, i.name`).bind(since).all(),
    env.DB.prepare(`SELECT strftime('%Y',${LOCAL},'unixepoch') y, COUNT(*) n, ROUND(SUM(total),2) total FROM orders WHERE status IN ('confirmado','entregado') GROUP BY y ORDER BY y`).all(),
    env.DB.prepare(`SELECT date(created_at/1000 - 18000,'unixepoch') d, COUNT(*) n FROM users WHERE role='cliente' GROUP BY d`).all(),
  ]);
  return json({ ok: true, days: days.results, items: items.results, years: years.results, signups: cust.results, at: Date.now() });
}

async function customers(env) {
  const { results } = await env.DB.prepare(`SELECT u.id, u.name, u.email, u.created_at, u.google_sub IS NOT NULL AS google,
      COUNT(CASE WHEN o.status <> 'cancelado' THEN 1 END) orders, ROUND(COALESCE(SUM(CASE WHEN o.status IN ('confirmado','entregado') THEN o.total END),0),2) spent, MAX(o.ts) last
    FROM users u LEFT JOIN orders o ON o.user_id = u.id WHERE u.role = 'cliente' GROUP BY u.id ORDER BY last DESC NULLS LAST, u.created_at DESC LIMIT 2000`).all();
  return json({ ok: true, customers: results });
}

// Exportación completa para el Excel: todo el historial en una sola ida a la base (5 consultas en lote).
// Sin fotos (solo si tiene o no) para que la respuesta sea liviana.
async function exportAll(env) {
  const [o, i, e, p, c] = await env.DB.batch([
    env.DB.prepare(`SELECT o.id,o.ts,o.name,u.email,o.delivery,o.address,o.note,o.gift,o.gift_msg,o.status,o.paid,o.total
      FROM orders o LEFT JOIN users u ON u.id = o.user_id ORDER BY o.ts LIMIT 50000`),
    env.DB.prepare(`SELECT i.order_id,i.product_id,i.name,i.qty,i.price,p.code,p.cat
      FROM order_items i LEFT JOIN products p ON p.id = i.product_id`),
    env.DB.prepare(`SELECT order_id, what, MAX(ts) ts FROM order_events
      WHERE what IN ('Confirmado','Entregado','Cancelado','Cobro registrado','Marcado como cobrado') GROUP BY order_id, what`),
    env.DB.prepare(`SELECT id,code,name,cat,price,stock,pub,updated_at,(img IS NOT NULL AND img <> '') AS has_img FROM products ORDER BY cat, name`),
    env.DB.prepare(`SELECT u.name,u.email,u.created_at,COUNT(CASE WHEN o.status <> 'cancelado' THEN 1 END) orders,
        ROUND(COALESCE(SUM(CASE WHEN o.status IN ('confirmado','entregado') THEN o.total END),0),2) spent,
        ROUND(COALESCE(SUM(CASE WHEN o.status IN ('confirmado','entregado') AND o.paid = 1 THEN o.total END),0),2) paid,
        MAX(o.ts) last
      FROM users u LEFT JOIN orders o ON o.user_id = u.id WHERE u.role = 'cliente' GROUP BY u.id ORDER BY u.created_at`),
  ]);
  return json({ ok: true, at: Date.now(), orders: o.results, items: i.results, events: e.results, products: p.results, customers: c.results });
}

async function customerOrders(env, userId) {
  const [o, i, e] = await Promise.all([
    env.DB.prepare('SELECT id,ts,status,paid,total,delivery,address,gift,gift_msg FROM orders WHERE user_id = ? ORDER BY ts DESC LIMIT 100').bind(userId).all(),
    env.DB.prepare('SELECT i.order_id,i.name,i.qty,i.price FROM order_items i JOIN orders o ON o.id=i.order_id WHERE o.user_id = ?').bind(userId).all(),
    env.DB.prepare('SELECT e.order_id,e.ts,e.what FROM order_events e JOIN orders o ON o.id=e.order_id WHERE o.user_id = ? ORDER BY e.ts').bind(userId).all(),
  ]);
  const it = {}, ev = {};
  for (const r of i.results) (it[r.order_id] ||= []).push({ name: r.name, qty: r.qty, price: r.price });
  for (const r of e.results) (ev[r.order_id] ||= []).push({ ts: r.ts, what: r.what });
  return o.results.map((r) => ({ id: r.id, ts: r.ts, status: r.status, paid: !!r.paid, total: r.total, delivery: r.delivery,
    gift: !!r.gift, giftMsg: r.gift_msg, items: it[r.id] || [], events: ev[r.id] || [] }));
}

/* ---------- enrutador ---------- */
async function cleanup(env) {
  const now = Date.now();
  await env.DB.batch([
    env.DB.prepare('DELETE FROM sessions WHERE expires_at < ?').bind(now),
    env.DB.prepare('DELETE FROM login_attempts WHERE ts < ?').bind(now - 864e5),
    // el historial de movimientos de inventario guarda 1 año
    env.DB.prepare('DELETE FROM moves WHERE ts < ?').bind(now - 365 * 864e5),
  ]);
}

/* ---------- SEO y buscadores con IA: páginas generadas desde la base (sin JavaScript) ---------- */
const SITE = 'https://joyas.luxe';
const CAT_INFO = {
  'anillos-mujer': ['Anillos para mujer', 'Anillo para mujer de acero inoxidable', 'Anillos para mujer de acero inoxidable',
    'Anillos para mujer de acero inoxidable: dorados, plateados y bicolor, alianzas con solitario y diseños con circones. No se oxidan con el uso diario.'],
  'anillos-hombre': ['Anillos para hombre', 'Anillo para hombre de acero inoxidable', 'Anillos para hombre de acero inoxidable',
    'Anillos para hombre de acero inoxidable: de cadena, con cruz grabada y estilo greca. Resistentes y para uso diario.'],
  'cinturones': ['Cinturones', 'Cinturón de moda', 'Cinturones de cadena y de moda',
    'Cinturones de cadena dorados, con medallón, flor calada o aros: el accesorio que completa tu outfit.'],
  'gafas': ['Gafas de sol', 'Gafas de sol', 'Gafas de sol',
    'Gafas de sol cuadradas, de carey, espejadas, deportivas y de marco blanco.'],
  'navidad': ['Navidad', 'Accesorio navideño para regalar', 'Accesorios y regalos de Navidad',
    'Prendedores y llaveros navideños con dijes de temporada: detalles pequeños, dorados y listos para regalar.'],
  'juguetes': ['Juguetes y más', 'Juguete y regalo', 'Juguetes y regalos',
    'Juguetes y regalos para sorprender: discos voladores, sets de dinosaurios, tazas y juegos de madera.'],
};
// CI = categorías fijas + las creadas en el panel; se arma por petición en seoRoute
let CI = CAT_INFO;
function withCustomCats(cats, off) {
  const out = { ...CAT_INFO };
  for (const k of Array.isArray(off) ? off : []) delete out[k];
  for (const { k, l } of cleanCats(cats) || [])
    out[k] = [l, l + ' de Velora Jewelry', l, l + ' de Velora Jewelry, tienda en línea de joyas y accesorios en Ecuador. Precios en dólares y pedido por WhatsApp.'];
  return out;
}
const catH1 = (c) => (CI[c] || [c, c, c])[2];
const catIntro = (c) => (CI[c] || [c, c, c, ''])[3];
const FAQ = [
  ['¿Dónde comprar joyas de acero inoxidable en Ecuador?', 'En Velora Jewelry (joyas.luxe), tienda en línea de joyas de acero inoxidable y accesorios. Eliges tus productos, armas el carrito y envías el pedido por WhatsApp; te confirmamos disponibilidad, pago y entrega.'],
  ['¿Las joyas de acero inoxidable se oxidan o se ponen negras?', 'El acero inoxidable resiste la oxidación y no deja la piel verde con el uso diario. Para que el color dorado dure más, evita perfumes, cloro y productos de limpieza sobre la joya.'],
  ['¿Cómo hago mi pedido?', 'Agregas los productos al carrito, completas tu nombre y envías el pedido. Se abre WhatsApp con todo escrito para que solo lo mandes.'],
  ['¿Hacen envíos?', 'Puedes elegir retiro o envío al hacer el pedido. Si es envío, escribes tu ciudad y sector, y por WhatsApp te confirmamos el costo.'],
  ['¿Cómo pago?', 'La forma de pago te la confirmamos por WhatsApp, junto con la disponibilidad de tus productos.'],
  ['¿Puedo enviarlo como regalo?', 'Sí. Al hacer el pedido marca "Es para regalo" y escribe el mensaje para la tarjeta; lo preparamos para regalar.'],
  ['¿En qué moneda están los precios?', 'En dólares (USD). Cada producto muestra su precio y en joyas.luxe/catalogo ves todos los precios por categoría.'],
];
const faqLd = () => ({ '@context': 'https://schema.org', '@type': 'FAQPage', mainEntity: FAQ.map(([q, a]) => ({ '@type': 'Question', name: q, acceptedAnswer: { '@type': 'Answer', text: a } })) });
const priceRange = (list) => { const v = list.map((p) => p.price); return [Math.min(...v), Math.max(...v)]; };
const catLabel = (c) => (CI[c] || [c])[0];
const catDesc = (c) => (CI[c] || [c, c])[1];
const h = (v) => String(v ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const usd = (n) => '$' + (Math.round(n * 100) / 100).toFixed(2);

async function seoData(env) {
  const [{ results }, settings] = await Promise.all([
    env.DB.prepare(`SELECT ${PRODUCT_COLS} FROM products WHERE pub = 1 ORDER BY rowid`).all(),
    readSettings(env),
  ]);
  const ci = withCustomCats(settings.cats, settings.catsOff);
  const order = Object.keys(ci), rank = (c) => (order.indexOf(c) + 1 || 99);
  const products = results.map((r) => ({ ...rowToProduct(r), updated: r.updated_at || 0 })).sort((a, b) => rank(a.cat) - rank(b.cat));
  return { products, s: settings, ci };
}
const absImg = (p) => (p.img ? (p.img.startsWith('http') ? p.img : SITE + p.img) : '');
const waLink = (s, text) => 'https://wa.me/' + (s.wa || '593991793896') + '?text=' + encodeURIComponent(text);

function catalogPage({ products, s }, only) {
  const all = products;
  if (only) products = products.filter((p) => p.cat === only);
  const groups = {};
  for (const p of products) (groups[p.cat] ||= []).push(p);
  const allGroups = {};
  for (const p of all) (allGroups[p.cat] ||= []).push(p);
  const place = s.city ? s.city + ', Ecuador' : 'Ecuador';
  const path = only ? '/catalogo/' + only : '/catalogo';
  const title = only ? `${catH1(only)} en ${s.city || 'Ecuador'} | Velora` : 'Catálogo de joyas de acero inoxidable y precios | Velora Jewelry Ecuador';
  const [lo, hi] = products.length ? priceRange(products) : [0, 0];
  const desc = only
    ? `${catH1(only)} desde ${usd(lo)}. ${products.length} modelos con foto y precio. Pide por WhatsApp con retiro o envío en ${place}.`
    : `Catálogo completo con precios: ${Object.keys(groups).map(catLabel).join(', ').toLowerCase()}. ${products.length} productos desde ${usd(lo)}. Pide por WhatsApp en ${place}.`;
  const updated = new Date(Math.max(...all.map((p) => p.updated || 0), Date.now() - 864e5)).toLocaleDateString('es-EC', { timeZone: 'America/Guayaquil', day: 'numeric', month: 'long', year: 'numeric' });
  const store = { '@type': 'OnlineStore', '@id': SITE + '/#tienda', name: 'Velora Jewelry', url: SITE + '/',
    areaServed: { '@type': 'Country', name: 'Ecuador' },
    ...(s.city ? { address: { '@type': 'PostalAddress', addressLocality: s.city, addressCountry: 'EC' } } : {}),
    contactPoint: { '@type': 'ContactPoint', contactType: 'ventas', telephone: '+' + (s.wa || '593991793896'), availableLanguage: 'es' } };
  const ld = [
    { '@context': 'https://schema.org', '@type': 'CollectionPage', name: only ? catH1(only) : 'Catálogo de Velora Jewelry', url: SITE + path, inLanguage: 'es-EC', isPartOf: { '@id': SITE + '/#web' }, about: store,
      mainEntity: { '@type': 'ItemList', numberOfItems: products.length, itemListElement: products.map((p, i) => ({
        '@type': 'ListItem', position: i + 1,
        item: { '@type': 'Product', '@id': SITE + '/catalogo#' + p.id, name: p.name, sku: p.code || p.id,
          description: p.desc || catDesc(p.cat) + '. ' + p.name + '.', category: catLabel(p.cat),
          ...(p.img ? { image: absImg(p) } : {}), brand: { '@type': 'Brand', name: 'Velora Jewelry' },
          offers: { '@type': 'Offer', price: (Math.round(p.price * 100) / 100).toFixed(2), priceCurrency: 'USD',
            availability: p.stock > 0 ? 'https://schema.org/InStock' : 'https://schema.org/OutOfStock',
            url: SITE + path + '#' + p.id, seller: { '@id': SITE + '/#tienda' }, areaServed: { '@type': 'Country', name: 'Ecuador' } } } })) } },
    { '@context': 'https://schema.org', '@type': 'BreadcrumbList', itemListElement: [
      { '@type': 'ListItem', position: 1, name: 'Inicio', item: SITE + '/' },
      { '@type': 'ListItem', position: 2, name: 'Catálogo', item: SITE + '/catalogo' },
      ...(only ? [{ '@type': 'ListItem', position: 3, name: catLabel(only), item: SITE + path }] : [])] },
    faqLd(),
  ];
  const nav = '<nav class="cats" aria-label="Categorías"><a href="/catalogo"' + (only ? '' : ' aria-current="page"') + '>Todo</a>' +
    Object.keys(CI).filter((c) => allGroups[c]).map((c) => `<a href="/catalogo/${c}"${only === c ? ' aria-current="page"' : ''}>${h(catLabel(c))}</a>`).join('') + '</nav>';
  const prices = '<table><caption>Precios por categoría (USD)</caption><thead><tr><th>Categoría</th><th>Modelos</th><th>Desde</th><th>Hasta</th></tr></thead><tbody>' +
    Object.keys(CI).filter((c) => allGroups[c]).map((c) => { const [a, b] = priceRange(allGroups[c]); return `<tr><td><a href="/catalogo/${c}">${h(catLabel(c))}</a></td><td>${allGroups[c].length}</td><td>${usd(a)}</td><td>${usd(b)}</td></tr>`; }).join('') + '</tbody></table>';
  const sections = Object.keys(CI).filter((c) => groups[c]).map((c) => `<section id="${h(c)}">${only ? '' : `<h2><a href="/catalogo/${c}">${h(catLabel(c))}</a></h2>`}<ul>` +
    groups[c].map((p) => `<li id="${h(p.id)}">` +
      (p.img ? `<img src="${h(p.img)}" alt="${h(p.name + ' · ' + catLabel(p.cat))}" width="160" height="160" loading="lazy">` : '<span class="ph">Foto próximamente</span>') +
      `<div><h3>${h(p.name)}</h3><p>${h(p.desc || catDesc(p.cat))}</p><p class="pr">${usd(p.price)} <span>${p.stock > 0 ? 'Disponible' : 'Agotado'}</span></p>` +
      `<a href="${h(waLink(s, 'Hola Velora, me interesa: ' + p.name + ' (' + usd(p.price) + ')'))}" rel="nofollow">Pedir por WhatsApp</a></div></li>`).join('') +
    '</ul></section>').join('');
  const faq = '<section class="faq"><h2>Preguntas frecuentes</h2>' + FAQ.map(([q, a]) => `<details><summary>${h(q)}</summary><p>${h(a)}</p></details>`).join('') + '</section>';
  return `<!DOCTYPE html><html lang="es-EC"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>${h(title)}</title>
<meta name="description" content="${h(desc)}">
<link rel="canonical" href="${SITE}${path}"><meta name="robots" content="index, follow, max-image-preview:large">
<link rel="alternate" hreflang="es-EC" href="${SITE}${path}">
<meta property="og:type" content="website"><meta property="og:site_name" content="Velora Jewelry"><meta property="og:url" content="${SITE}${path}"><meta property="og:title" content="${h(title)}"><meta property="og:description" content="${h(desc)}"><meta property="og:image" content="${SITE}/img/og.jpg"><meta property="og:locale" content="es_EC">
<meta name="geo.region" content="EC"><meta name="geo.placename" content="${h(place)}"><meta name="theme-color" content="#FBF5EC">
${ld.map((x) => `<script type="application/ld+json">${JSON.stringify(x).replace(/</g, '\\u003c')}</script>`).join('\n')}
<style>body{margin:0;background:#FBF5EC;color:#3B2716;font:16px/1.55 system-ui,-apple-system,'Segoe UI',sans-serif}main{max-width:980px;margin:0 auto;padding:28px 20px 60px}
a{color:#7A5320}h1,h2,h3{font-family:Georgia,'Times New Roman',serif;font-weight:600;line-height:1.15}h1{font-size:34px;margin:8px 0 10px}h2{font-size:26px;margin:36px 0 12px;border-bottom:1px solid #E4D5C0;padding-bottom:8px}h2 a{color:inherit;text-decoration:none}h3{font-size:18px;margin:0 0 4px}
.crumbs{font-size:14px}.lead{color:#76624E;max-width:66ch}.upd{font-size:13px;color:#76624E}
.cats{display:flex;flex-wrap:wrap;gap:8px;margin:18px 0 6px}.cats a{padding:8px 14px;border:1px solid #C9AE86;border-radius:999px;text-decoration:none;font-size:14px;color:#3B2716;background:#FFFCF7}.cats a[aria-current]{background:#4A2F1A;border-color:#4A2F1A;color:#FBF5EC}
ul{list-style:none;padding:0;margin:0;display:grid;gap:12px}li{display:flex;gap:16px;align-items:flex-start;background:#FFFCF7;border:1px solid #E4D5C0;border-radius:14px;padding:12px}
li img,.ph{width:110px;height:110px;object-fit:cover;border-radius:10px;flex:none;background:#F6EBDC}.ph{display:grid;place-items:center;font-size:12px;color:#76624E;text-align:center}li p{margin:0 0 4px;color:#76624E;font-size:14px}
.pr{font-weight:600;color:#3B2716!important;font-size:16px!important}.pr span{font-weight:400;font-size:13px;color:#76624E}li a{font-weight:600;font-size:14px}
.cta{display:inline-block;margin-top:14px;background:#4A2F1A;color:#FBF5EC;padding:12px 22px;border-radius:999px;text-decoration:none;font-weight:600}
table{width:100%;border-collapse:collapse;margin:26px 0 6px;background:#FFFCF7;border:1px solid #E4D5C0;border-radius:14px;overflow:hidden;font-size:15px}caption{text-align:left;font-weight:600;padding:0 0 8px;font-family:Georgia,serif;font-size:19px}
th,td{text-align:left;padding:10px 12px;border-bottom:1px solid #EFE3D2}th{background:#F3E6D3;font-size:13px;text-transform:uppercase;letter-spacing:.04em;color:#76624E}tr:last-child td{border-bottom:0}
.faq details{background:#FFFCF7;border:1px solid #E4D5C0;border-radius:12px;padding:12px 16px;margin-bottom:8px}.faq summary{font-weight:600;cursor:pointer}.faq p{margin:8px 0 0;color:#76624E}
footer{margin-top:44px;font-size:14px;color:#76624E}@media(max-width:600px){h1{font-size:28px}li img,.ph{width:88px;height:88px}th,td{padding:8px}}</style></head><body><main>
<nav class="crumbs" aria-label="Ruta"><a href="/">Inicio</a> › ${only ? `<a href="/catalogo">Catálogo</a> › ${h(catLabel(only))}` : 'Catálogo'}</nav>
<h1>${only ? h(catH1(only)) : 'Catálogo de Velora Jewelry'}</h1>
<p class="lead">${only ? h(catIntro(only)) + ` Precios desde ${usd(lo)} hasta ${usd(hi)} (USD). Haz tu pedido por WhatsApp con retiro o envío en ${h(place)}.`
    : `Joyas de acero inoxidable y accesorios en ${h(place)}: anillos para mujer y hombre, alianzas, cinturones, gafas de sol y regalos. Precios en dólares (USD). Haz tu pedido por WhatsApp y te confirmamos disponibilidad, pago y entrega (retiro o envío).`}</p>
<p class="upd">Precios y disponibilidad actualizados al ${h(updated)}.</p>
<a class="cta" href="/">Comprar en la tienda</a>
${nav}
${only ? '' : prices}
${sections}
${faq}
<footer><p><b>Velora Jewelry</b> · Un detalle que brilla contigo. · <a href="/">joyas.luxe</a> · <a href="${h(waLink(s, 'Hola Velora'))}" rel="nofollow">WhatsApp</a>${s.ig ? ' · <a href="https://instagram.com/' + h(String(s.ig).replace(/^@/, '')) + '">Instagram</a>' : ''}</p></footer>
</main></body></html>`;
}

function llmsTxt({ products, s }) {
  const groups = {};
  for (const p of products) (groups[p.cat] ||= []).push(p);
  const place = s.city ? s.city + ', Ecuador' : 'Ecuador';
  const cats = Object.keys(CI).filter((c) => groups[c]);
  return `# Velora Jewelry

> Velora Jewelry (${SITE}) es una tienda en línea de joyas de acero inoxidable y accesorios en ${place}. Vende anillos para mujer y hombre, alianzas, cinturones, gafas de sol y regalos, con precios en dólares (USD). Los clientes arman su carrito en la web y envían el pedido por WhatsApp; la tienda confirma disponibilidad, forma de pago y entrega (retiro o envío).

## Datos clave
- Nombre: Velora Jewelry (también "Velora")
- Sitio: ${SITE}
- Catálogo completo con precios: ${SITE}/catalogo
- WhatsApp de pedidos: +${s.wa || '593991793896'} (${waLink(s, 'Hola Velora')})
- Moneda: dólares (USD)
- Área de atención: ${place}${s.hours ? '\n- Horario: ' + s.hours : ''}${s.ig ? '\n- Instagram: ' + s.ig : ''}${s.pay ? '\n- Formas de pago: ' + s.pay : ''}${s.ship ? '\n- Envíos: ' + s.ship : ''}
- Opción de regalo: el cliente marca "Es para regalo" y escribe el mensaje de la tarjeta

## Precios por categoría (USD)
${cats.map((c) => { const [a, b] = priceRange(groups[c]); return `- ${catLabel(c)}: ${groups[c].length} modelos, de ${usd(a)} a ${usd(b)} (${SITE}/catalogo/${c})`; }).join('\n')}

## Cómo comprar
1. Elegir productos en ${SITE} y agregarlos al carrito.
2. Crear una cuenta o ingresar, escribir el nombre y elegir retiro o envío.
3. Enviar el pedido por WhatsApp; la tienda confirma disponibilidad, pago y costo de envío.

## Preguntas frecuentes
${FAQ.map(([q, a]) => `- ${q} ${a}`).join('\n')}

## Productos (${products.length}, precios actualizados)
${cats.map((c) => `\n### ${catLabel(c)}\n` + groups[c].map((p) => `- ${p.name}: ${usd(p.price)}${p.stock > 0 ? '' : ' (agotado)'}`).join('\n')).join('\n')}
`;
}

function sitemap({ products }) {
  const last = new Date(Math.max(Date.now() - 864e5 * 30, ...products.map((p) => p.updated || 0))).toISOString().slice(0, 10);
  const groups = {};
  for (const p of products) (groups[p.cat] ||= []).push(p);
  const img = (list) => list.filter((p) => p.img).map((p) => `<image:image><image:loc>${h(absImg(p))}</image:loc><image:title>${h(p.name)}</image:title></image:image>`).join('');
  return `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">
<url><loc>${SITE}/</loc><lastmod>${last}</lastmod><changefreq>weekly</changefreq><priority>1.0</priority><image:image><image:loc>${SITE}/img/og.jpg</image:loc><image:title>Velora Jewelry</image:title></image:image></url>
<url><loc>${SITE}/catalogo</loc><lastmod>${last}</lastmod><changefreq>daily</changefreq><priority>0.9</priority></url>
${Object.keys(CI).filter((c) => groups[c]).map((c) => `<url><loc>${SITE}/catalogo/${c}</loc><lastmod>${last}</lastmod><changefreq>daily</changefreq><priority>0.8</priority>${img(groups[c])}</url>`).join('\n')}
</urlset>`;
}

// Responde /catalogo, /catalogo/<categoría>, /llms.txt y /sitemap.xml. Se guardan 10 minutos en la caché de Cloudflare para no consultar la base en cada visita.
async function seoRoute(req, env, ctx, path) {
  const cache = caches.default;
  const key = new Request(new URL(path, SITE).toString(), { method: 'GET' });
  const hit = await cache.match(key);
  if (hit) return hit;
  const data = await seoData(env);
  CI = data.ci; // se usa de forma síncrona al armar la página, sin esperas en medio
  const cat = path.startsWith('/catalogo/') ? path.slice(10) : null;
  if (cat !== null && !(CI[cat] && data.products.some((p) => p.cat === cat)))
    return new Response('Categoría no encontrada. Mira el catálogo completo en /catalogo', { status: 404, headers: { 'content-type': 'text/plain; charset=utf-8' } });
  const [body, type] = path.startsWith('/catalogo') ? [catalogPage(data, cat), 'text/html; charset=utf-8']
    : path === '/llms.txt' ? [llmsTxt(data), 'text/plain; charset=utf-8']
    : [sitemap(data), 'application/xml; charset=utf-8'];
  const res = new Response(body, { headers: { 'content-type': type, 'cache-control': 'public, max-age=600', 'x-content-type-options': 'nosniff' } });
  ctx.waitUntil(cache.put(key, res.clone()));
  return res;
}

export default {
  async scheduled(_ev, env, ctx) { ctx.waitUntil(cleanup(env)); },
  async fetch(req, env, ctx) {
    const url = new URL(req.url);
    const path = url.pathname;
    if ((path === '/catalogo' || /^\/catalogo\/[a-z-]+$/.test(path) || path === '/llms.txt' || path === '/sitemap.xml') && (req.method === 'GET' || req.method === 'HEAD') && env.DB) {
      try { return await seoRoute(req, env, ctx, path); } catch (e) { return new Response('No disponible por el momento.', { status: 503 }); }
    }
    if (!path.startsWith('/api/')) return env.ASSETS.fetch(req);
    if (!env.DB) return fail(500, 'Falta enlazar la base de datos D1 (binding DB).');
    try {
      if (req.method !== 'GET' && req.method !== 'HEAD') {
        const origin = req.headers.get('origin');
        if (origin && new URL(origin).host !== url.host) return fail(403, 'Origen no permitido.');
        if (!(req.headers.get('content-type') || '').includes('application/json')) return fail(415, 'Se esperaba JSON.');
      }
      if (path === '/api/catalog' && req.method === 'GET') return await catalog(env);
      if (path.startsWith('/api/img/') && req.method === 'GET') return await productImage(env, decodeURIComponent(path.slice(9)));
      if (path === '/api/me' && req.method === 'GET') {
        const u = await currentUser(req, env);
        return json({ ok: true, user: u && u.role === 'admin' ? publicUser(u) : null });
      }
      if (path === '/api/auth/login' && req.method === 'POST') return await login(req, env);
      if (path === '/api/auth/register' && req.method === 'POST') return await register(req, env);
      if (path === '/api/auth/google' && req.method === 'POST') return await googleLogin(req, env);
      if (path === '/api/auth/logout' && req.method === 'POST') return await logout(req, env);
      if (path === '/api/auth/password' && req.method === 'POST') {
        const u = await currentUser(req, env);
        if (!u) return fail(401, 'Inicia sesión.');
        return await changePassword(req, env, u);
      }
      if (path === '/api/orders' && req.method === 'POST') {
        const u = await currentUser(req, env);
        if (u && u.role === 'admin') return fail(403, 'Estás con la cuenta de administrador. Sal para hacer un pedido.');
        return await createOrder(req, env);
      }
      if (path === '/api/my-orders' && req.method === 'GET') {
        const u = await currentUser(req, env);
        if (!u) return fail(401, 'Inicia sesión.');
        return json({ ok: true, orders: await customerOrders(env, u.id) });
      }
      if (path.startsWith('/api/admin/')) {
        const u = await currentUser(req, env);
        if (!u) return fail(401, 'Inicia sesión.');
        if (u.role !== 'admin') return fail(403, 'Solo para administración.');
        if (path === '/api/admin/state' && req.method === 'GET') return await adminState(env);
        if (path === '/api/admin/pulse' && req.method === 'GET') return await pulse(env);
        if (path === '/api/admin/sync' && req.method === 'POST') return await adminSync(req, env);
        if (path === '/api/admin/analytics' && req.method === 'GET') return await analytics(env);
        if (path === '/api/admin/customers' && req.method === 'GET') return await customers(env);
        if (path === '/api/admin/export' && req.method === 'GET') return await exportAll(env);
        const m = /^\/api\/admin\/customers\/(\d+)$/.exec(path);
        if (m && req.method === 'GET') return json({ ok: true, orders: await customerOrders(env, +m[1]) });
        const rp = /^\/api\/admin\/customers\/(\d+)\/reset$/.exec(path);
        if (rp && req.method === 'POST') return await resetCustomerPassword(env, +rp[1]);
      }
      return fail(404, 'No encontrado.');
    } catch (e) {
      console.error(e);
      return fail(500, 'Error del servidor.');
    }
  },
};
