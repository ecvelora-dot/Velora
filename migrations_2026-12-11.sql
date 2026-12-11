-- Migración para una base ya creada (correr UNA vez en la consola de D1)
ALTER TABLE orders ADD COLUMN nonce TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS idx_orders_nonce ON orders(nonce);
CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(user_id);
CREATE INDEX IF NOT EXISTS idx_attempts_ts ON login_attempts(ts);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
