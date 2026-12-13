"""Доступ до бази даних SQLite.

Модуль відповідає за підключення, створення таблиць і SQL-запити
(INSERT, SELECT, UPDATE). Предметні правила (валідація, розрахунок вартості,
статуси) лишаються в models.py: сюди об'єкти приходять уже перевіреними,
а з БД повертаються у вигляді об'єктів із models.py.

Структура БД описана в docs/data-model.md; SQL-схема продубльована в
docs/schema.sql.
"""

import os
import sqlite3
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from models import Client, Order, PriceItem, PrintJob

# Шлях до файлу БД. Можна змінити змінною середовища PRINTSHOP_DB (зручно для тестів).
DB_PATH = Path(
    os.environ.get("PRINTSHOP_DB")
    or Path(__file__).resolve().parent / "data" / "printshop.db"
)

SCHEMA = """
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

CREATE INDEX IF NOT EXISTS idx_orders_client_id ON orders (client_id);
CREATE INDEX IF NOT EXISTS idx_orders_status    ON orders (status);
CREATE INDEX IF NOT EXISTS idx_print_jobs_order ON print_jobs (order_id);
"""

# Початковий прайс: (категорія, назва, ціна). Умовні ціни.
DEFAULT_PRICES: List[Tuple[str, str, float]] = [
    ("paper", "Офсетний 80 г/м2", 2.00),
    ("paper", "Крейдований 130 г/м2", 3.50),
    ("format", "A6", 0.70),
    ("format", "A5", 1.50),
    ("format", "A4", 2.50),
    ("color", "Чорно-білий", 1.00),
    ("color", "Кольоровий 4+0", 3.00),
    ("color", "Кольоровий 4+4", 5.00),
]


# --------------------------------------------------------------------------
# Підключення та створення таблиць
# --------------------------------------------------------------------------

def get_connection(path=None) -> sqlite3.Connection:
    """Відкриває з'єднання з БД і вмикає перевірку зовнішніх ключів.

    Якщо файлу немає, SQLite створить його; якщо є, відкриє наявні дані.
    Для тестів можна передати ":memory:".
    """
    path = DB_PATH if path is None else path
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(path))
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db(connection: sqlite3.Connection) -> None:
    """Програмно створює таблиці та індекси. Безпечно викликати повторно
    (CREATE ... IF NOT EXISTS не чіпає вже наявні таблиці й дані)."""
    connection.executescript(SCHEMA)
    connection.commit()


def seed_prices(connection: sqlite3.Connection) -> int:
    """Наповнює прайс початковими даними, лише якщо таблиця порожня.
    Повертає кількість доданих рядків."""
    count = connection.execute("SELECT COUNT(*) FROM price_items").fetchone()[0]
    if count > 0:
        return 0
    with connection:
        connection.executemany(
            "INSERT INTO price_items (category, name, unit_price) VALUES (?, ?, ?)",
            DEFAULT_PRICES,
        )
    return len(DEFAULT_PRICES)


def setup_database(path=None) -> sqlite3.Connection:
    """Підключення + таблиці + початковий прайс. Працює і для нової,
    і для вже створеної бази."""
    connection = get_connection(path)
    init_db(connection)
    seed_prices(connection)
    return connection


# --------------------------------------------------------------------------
# Перетворення рядків БД в об'єкти models.py
# --------------------------------------------------------------------------

def _row_to_client(row: sqlite3.Row) -> Client:
    return Client(row["name"], row["phone"], row["email"], id=row["id"])


def _row_to_price_item(row: sqlite3.Row) -> PriceItem:
    return PriceItem(row["category"], row["name"], row["unit_price"], id=row["id"])


def _row_to_job(row: sqlite3.Row) -> PrintJob:
    return PrintJob(
        order_id=row["order_id"], product_type=row["product_type"],
        quantity=row["quantity"], paper_id=row["paper_id"],
        format_id=row["format_id"], color_id=row["color_id"],
        unit_price=row["unit_price"], price=row["price"], id=row["id"],
    )


def _row_to_order(row: sqlite3.Row) -> Order:
    return Order(
        client_id=row["client_id"],
        deadline=date.fromisoformat(row["deadline"]),
        created_at=date.fromisoformat(row["created_at"]),
        status=row["status"], total_price=row["total_price"], id=row["id"],
    )


# --------------------------------------------------------------------------
# clients
# --------------------------------------------------------------------------

def insert_client(connection: sqlite3.Connection, client: Client) -> int:
    """INSERT клієнта. Записує згенерований id в об'єкт і повертає його.
    Дублікат телефону дає ValueError."""
    try:
        with connection:
            cursor = connection.execute(
                "INSERT INTO clients (name, phone, email) VALUES (?, ?, ?)",
                (client.name.strip(), client.phone.strip(),
                 client.email.strip() if client.email else None),
            )
    except sqlite3.IntegrityError:
        raise ValueError(f"Клієнт із телефоном {client.phone} уже існує.") from None
    client.id = cursor.lastrowid
    return client.id


def get_clients(connection: sqlite3.Connection) -> List[Client]:
    """SELECT усіх клієнтів."""
    rows = connection.execute("SELECT id, name, phone, email FROM clients ORDER BY id")
    return [_row_to_client(row) for row in rows]


def get_client(connection: sqlite3.Connection, client_id: int) -> Optional[Client]:
    row = connection.execute(
        "SELECT id, name, phone, email FROM clients WHERE id = ?", (client_id,)
    ).fetchone()
    return _row_to_client(row) if row else None


# --------------------------------------------------------------------------
# price_items
# --------------------------------------------------------------------------

def get_price_items(connection: sqlite3.Connection,
                    category: Optional[str] = None) -> List[PriceItem]:
    """SELECT рядків прайсу (усіх або однієї категорії)."""
    if category is None:
        rows = connection.execute(
            "SELECT id, category, name, unit_price FROM price_items ORDER BY id")
    else:
        rows = connection.execute(
            "SELECT id, category, name, unit_price FROM price_items "
            "WHERE category = ? ORDER BY id", (category,))
    return [_row_to_price_item(row) for row in rows]


def get_price_item(connection: sqlite3.Connection, item_id: int) -> Optional[PriceItem]:
    row = connection.execute(
        "SELECT id, category, name, unit_price FROM price_items WHERE id = ?", (item_id,)
    ).fetchone()
    return _row_to_price_item(row) if row else None


# --------------------------------------------------------------------------
# orders та print_jobs
# --------------------------------------------------------------------------

def insert_order(connection: sqlite3.Connection, order: Order) -> int:
    """INSERT замовлення. Записує згенерований id в об'єкт і повертає його."""
    try:
        with connection:
            cursor = connection.execute(
                "INSERT INTO orders (client_id, created_at, deadline, status, total_price) "
                "VALUES (?, ?, ?, ?, ?)",
                (order.client_id, order.created_at.isoformat(),
                 order.deadline.isoformat(), order.status, order.total_price),
            )
    except sqlite3.IntegrityError as error:
        raise ValueError(f"Не вдалося зберегти замовлення: {error}") from None
    order.id = cursor.lastrowid
    return order.id


def insert_print_job(connection: sqlite3.Connection, order: Order, job: PrintJob) -> int:
    """INSERT позиції та UPDATE суми замовлення в одній транзакції.

    Якщо будь-який із запитів завершиться помилкою, не збережеться нічого.
    Очікує, що позиція вже додана в order.jobs (Order.add_job), тому
    order.total_price уже перераховано.
    """
    try:
        with connection:
            cursor = connection.execute(
                "INSERT INTO print_jobs (order_id, product_type, paper_id, format_id, "
                "color_id, quantity, unit_price, price) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (order.id, job.product_type.strip(), job.paper_id, job.format_id,
                 job.color_id, job.quantity, job.unit_price, job.price),
            )
            connection.execute(
                "UPDATE orders SET total_price = ? WHERE id = ?",
                (order.total_price, order.id),
            )
    except sqlite3.IntegrityError as error:
        raise ValueError(f"Не вдалося зберегти позицію: {error}") from None
    job.id = cursor.lastrowid
    return job.id


def get_jobs(connection: sqlite3.Connection, order_id: int) -> List[PrintJob]:
    """SELECT позицій одного замовлення."""
    rows = connection.execute(
        "SELECT id, order_id, product_type, paper_id, format_id, color_id, "
        "quantity, unit_price, price FROM print_jobs WHERE order_id = ? ORDER BY id",
        (order_id,),
    )
    return [_row_to_job(row) for row in rows]


def get_order(connection: sqlite3.Connection, order_id: int) -> Optional[Order]:
    """SELECT замовлення разом із його позиціями."""
    row = connection.execute(
        "SELECT id, client_id, created_at, deadline, status, total_price "
        "FROM orders WHERE id = ?", (order_id,)
    ).fetchone()
    if row is None:
        return None
    order = _row_to_order(row)
    order.jobs = get_jobs(connection, order.id)
    return order


def get_orders(connection: sqlite3.Connection,
               status: Optional[str] = None) -> List[Order]:
    """SELECT замовлень (усіх або за статусом) разом з позиціями."""
    if status is None:
        rows = connection.execute(
            "SELECT id, client_id, created_at, deadline, status, total_price "
            "FROM orders ORDER BY id").fetchall()
    else:
        rows = connection.execute(
            "SELECT id, client_id, created_at, deadline, status, total_price "
            "FROM orders WHERE status = ? ORDER BY id", (status,)).fetchall()
    orders = [_row_to_order(row) for row in rows]
    for order in orders:
        order.jobs = get_jobs(connection, order.id)
    return orders


def get_client_names(connection: sqlite3.Connection) -> Dict[int, str]:
    """Словник {id клієнта: ім'я} для підписів у списках замовлень."""
    rows = connection.execute("SELECT id, name FROM clients")
    return {row["id"]: row["name"] for row in rows}
