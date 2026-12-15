-- SQL-схема бази даних printshop.db (система обліку замовлень друкарні, варіант 5).
-- Таблиці створюються програмно функцією database.init_db(); цей файл - копія для здачі.
-- Джерело істини: константа SCHEMA в database.py.
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS clients (
    id    INTEGER PRIMARY KEY AUTOINCREMENT,
    name  TEXT NOT NULL,
    phone TEXT NOT NULL UNIQUE,
    email TEXT
);

CREATE TABLE IF NOT EXISTS price_items (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    category   TEXT NOT NULL CHECK (category IN ('paper', 'format', 'color')),
    name       TEXT NOT NULL,
    unit_price REAL NOT NULL CHECK (unit_price >= 0),
    UNIQUE (category, name)
);

CREATE TABLE IF NOT EXISTS orders (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id   INTEGER NOT NULL,
    created_at  TEXT NOT NULL,
    deadline    TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'new'
                CHECK (status IN ('new', 'in_progress', 'ready', 'delivered', 'cancelled')),
    total_price REAL NOT NULL DEFAULT 0 CHECK (total_price >= 0),
    closed_at   TEXT,
    CHECK (deadline >= created_at),
    FOREIGN KEY (client_id) REFERENCES clients (id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS print_jobs (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id     INTEGER NOT NULL,
    product_type TEXT NOT NULL,
    paper_id     INTEGER NOT NULL,
    format_id    INTEGER NOT NULL,
    color_id     INTEGER NOT NULL,
    quantity     INTEGER NOT NULL CHECK (quantity >= 1),
    unit_price   REAL NOT NULL CHECK (unit_price >= 0),
    price        REAL NOT NULL CHECK (price >= 0),
    FOREIGN KEY (order_id)  REFERENCES orders (id)      ON DELETE CASCADE,
    FOREIGN KEY (paper_id)  REFERENCES price_items (id) ON DELETE RESTRICT,
    FOREIGN KEY (format_id) REFERENCES price_items (id) ON DELETE RESTRICT,
    FOREIGN KEY (color_id)  REFERENCES price_items (id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS order_status_history (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id   INTEGER NOT NULL,
    old_status TEXT
               CHECK (old_status IS NULL OR
                      old_status IN ('new', 'in_progress', 'ready', 'delivered', 'cancelled')),
    new_status TEXT NOT NULL
               CHECK (new_status IN ('new', 'in_progress', 'ready', 'delivered', 'cancelled')),
    changed_at TEXT NOT NULL,
    comment    TEXT,
    FOREIGN KEY (order_id) REFERENCES orders (id) ON DELETE CASCADE
);

-- Захист на рівні БД (етап 11): статус можна змінити лише за таблицею переходів
-- models.ALLOWED_TRANSITIONS, навіть якщо UPDATE виконано повз програму.
CREATE TRIGGER IF NOT EXISTS trg_orders_status_transition
BEFORE UPDATE OF status ON orders
WHEN NEW.status <> OLD.status AND NOT (
       (OLD.status = 'new'         AND NEW.status IN ('in_progress', 'cancelled'))
    OR (OLD.status = 'in_progress' AND NEW.status = 'ready')
    OR (OLD.status = 'ready'       AND NEW.status = 'delivered'))
BEGIN
    SELECT RAISE(ABORT, 'Недозволений перехід статусу замовлення');
END;

CREATE INDEX IF NOT EXISTS idx_status_history_order ON order_status_history (order_id);
CREATE INDEX IF NOT EXISTS idx_orders_client_id ON orders (client_id);
CREATE INDEX IF NOT EXISTS idx_orders_status    ON orders (status);
CREATE INDEX IF NOT EXISTS idx_print_jobs_order ON print_jobs (order_id);
