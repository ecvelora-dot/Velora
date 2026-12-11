-- Historial de pedidos (correr UNA vez en la consola de D1)
CREATE TABLE IF NOT EXISTS order_events (id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT NOT NULL REFERENCES orders(id) ON DELETE CASCADE, ts INTEGER NOT NULL, what TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_events_order ON order_events(order_id);
CREATE INDEX IF NOT EXISTS idx_users_role ON users(role);
INSERT INTO order_events(order_id,ts,what) SELECT id, ts, 'Pedido recibido' FROM orders WHERE id NOT IN (SELECT order_id FROM order_events);
