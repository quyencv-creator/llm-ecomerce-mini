-- ARCHITECTURE §8. Idempotent: safe to re-run.
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS customers (
  id          SERIAL PRIMARY KEY,
  full_name   TEXT NOT NULL,
  phone       TEXT NOT NULL,
  email       TEXT NOT NULL,
  city        TEXT NOT NULL,
  created_at  TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
  sku         TEXT PRIMARY KEY,
  name        TEXT NOT NULL,
  category    TEXT NOT NULL,
  price_vnd   BIGINT NOT NULL CHECK (price_vnd > 0)
);

CREATE TABLE IF NOT EXISTS inventory (
  sku         TEXT NOT NULL REFERENCES products(sku),
  warehouse   TEXT NOT NULL,
  on_hand     INT NOT NULL CHECK (on_hand >= 0),
  reserved    INT NOT NULL DEFAULT 0 CHECK (reserved >= 0),
  updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (sku, warehouse)
);

CREATE TABLE IF NOT EXISTS orders (
  id               TEXT PRIMARY KEY,              -- ORD-1001
  customer_id      INT NOT NULL REFERENCES customers(id),
  status           TEXT NOT NULL CHECK (status IN
                   ('pending','paid','packed','shipped','delivered','cancelled','returned')),
  total_vnd        BIGINT NOT NULL,
  shipping_address TEXT NOT NULL,
  created_at       TIMESTAMPTZ NOT NULL,
  updated_at       TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS orders_customer_idx ON orders(customer_id);
CREATE INDEX IF NOT EXISTS orders_status_created_idx ON orders(status, created_at);

CREATE TABLE IF NOT EXISTS order_items (
  order_id    TEXT NOT NULL REFERENCES orders(id),
  sku         TEXT NOT NULL REFERENCES products(sku),
  qty         INT NOT NULL CHECK (qty > 0),
  unit_price_vnd BIGINT NOT NULL,
  PRIMARY KEY (order_id, sku)
);

-- Cached copy; the payment gateway (mock-ext) is the source of truth (§6).
CREATE TABLE IF NOT EXISTS payments (
  id          TEXT PRIMARY KEY,                  -- PAY-...
  order_id    TEXT NOT NULL REFERENCES orders(id),
  method      TEXT NOT NULL CHECK (method IN ('cod','card','bank_transfer','ewallet')),
  status      TEXT NOT NULL CHECK (status IN ('pending','succeeded','failed','refunded')),
  amount_vnd  BIGINT NOT NULL,
  created_at  TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS payments_order_idx ON payments(order_id);

CREATE TABLE IF NOT EXISTS shipments (
  id          TEXT PRIMARY KEY,                  -- SHP-...
  order_id    TEXT NOT NULL REFERENCES orders(id),
  carrier     TEXT NOT NULL,
  tracking_no TEXT NOT NULL,
  status      TEXT NOT NULL CHECK (status IN ('created','in_transit','delivered','failed')),
  updated_at  TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS returns (
  id          SERIAL PRIMARY KEY,
  order_id    TEXT NOT NULL REFERENCES orders(id),
  reason      TEXT NOT NULL,
  status      TEXT NOT NULL CHECK (status IN ('requested','approved','rejected','refunded')),
  created_at  TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS doc_chunks (
  id          SERIAL PRIMARY KEY,
  source      TEXT NOT NULL,
  section     TEXT NOT NULL,
  content     TEXT NOT NULL,
  embedding   vector(384),        -- D-05: paraphrase-multilingual-MiniLM-L12-v2
  tsv         tsvector GENERATED ALWAYS AS (to_tsvector('simple', content)) STORED
);
CREATE INDEX IF NOT EXISTS doc_chunks_tsv_idx ON doc_chunks USING gin(tsv);
-- Migrate DBs created with the earlier 1024-d column (empty at that point; re-ingest repopulates).
DO $$
BEGIN
  IF (SELECT atttypmod FROM pg_attribute WHERE attrelid = 'doc_chunks'::regclass AND attname = 'embedding') <> 384 THEN
    TRUNCATE doc_chunks;
    ALTER TABLE doc_chunks ALTER COLUMN embedding TYPE vector(384);
  END IF;
END $$;

CREATE TABLE IF NOT EXISTS pending_actions (
  id           SERIAL PRIMARY KEY,
  kind         TEXT NOT NULL CHECK (kind IN ('refund','cancel')),
  order_id     TEXT NOT NULL REFERENCES orders(id),
  amount_vnd   BIGINT,
  reason       TEXT NOT NULL,
  status       TEXT NOT NULL DEFAULT 'PENDING'
               CHECK (status IN ('PENDING','APPROVED','REJECTED','EXECUTED','FAILED')),
  proposed_by  TEXT NOT NULL,
  decided_by   TEXT,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  decided_at   TIMESTAMPTZ
);

ALTER TABLE pending_actions ADD COLUMN IF NOT EXISTS decision_note TEXT;
ALTER TABLE pending_actions ADD COLUMN IF NOT EXISTS result JSONB;
ALTER TABLE pending_actions ADD COLUMN IF NOT EXISTS error TEXT;
-- at most one open (PENDING/APPROVED) action of each kind per order
CREATE UNIQUE INDEX IF NOT EXISTS pending_actions_one_open_idx ON pending_actions(order_id, kind)
  WHERE status IN ('PENDING', 'APPROVED');

CREATE TABLE IF NOT EXISTS audit_log (
  id          BIGSERIAL PRIMARY KEY,
  ts          TIMESTAMPTZ NOT NULL DEFAULT now(),
  trace_id    TEXT,
  username    TEXT NOT NULL,
  role        TEXT NOT NULL,
  tool        TEXT NOT NULL,
  args        JSONB NOT NULL,
  allowed     BOOLEAN NOT NULL,
  latency_ms  INT
);

-- Read-only analytics views for guarded text-to-SQL (§7.2). PII-free variants are the default.
CREATE OR REPLACE VIEW v_orders AS
  SELECT o.id, o.customer_id, o.status, o.total_vnd, o.created_at, o.updated_at, c.city
  FROM orders o JOIN customers c ON c.id = o.customer_id;
CREATE OR REPLACE VIEW v_order_items AS SELECT order_id, sku, qty, unit_price_vnd FROM order_items;
CREATE OR REPLACE VIEW v_products AS SELECT sku, name, category, price_vnd FROM products;
CREATE OR REPLACE VIEW v_inventory AS SELECT sku, warehouse, on_hand, reserved, on_hand - reserved AS available
  FROM inventory;
CREATE OR REPLACE VIEW v_payments AS SELECT id, order_id, method, status, amount_vnd, created_at FROM payments;
CREATE OR REPLACE VIEW v_returns AS SELECT id, order_id, reason, status, created_at FROM returns;
CREATE OR REPLACE VIEW v_customers_pii AS SELECT id, full_name, phone, email, city FROM customers;

DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'assistant_ro') THEN
    CREATE ROLE assistant_ro LOGIN PASSWORD 'assistant_ro';
  END IF;
END $$;
ALTER ROLE assistant_ro SET statement_timeout = '3s';
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM assistant_ro;
GRANT USAGE ON SCHEMA public TO assistant_ro;
GRANT SELECT ON v_orders, v_order_items, v_products, v_inventory, v_payments, v_returns, v_customers_pii
  TO assistant_ro;

-- P4-01 defence in depth: run_sql for roles without pii:read does `SET LOCAL ROLE assistant_ro_nopii`, so even if
-- the static guard were bypassed the DB itself refuses the PII view.
DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'assistant_ro_nopii') THEN
    CREATE ROLE assistant_ro_nopii NOLOGIN;
  END IF;
END $$;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM assistant_ro_nopii;
GRANT USAGE ON SCHEMA public TO assistant_ro_nopii;
GRANT SELECT ON v_orders, v_order_items, v_products, v_inventory, v_payments, v_returns TO assistant_ro_nopii;
GRANT assistant_ro_nopii TO assistant_ro;
