-- Modo regalo (correr UNA vez en la consola de D1)
ALTER TABLE orders ADD COLUMN gift INTEGER NOT NULL DEFAULT 0;
ALTER TABLE orders ADD COLUMN gift_msg TEXT NOT NULL DEFAULT '';
