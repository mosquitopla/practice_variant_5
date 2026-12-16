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
from datetime import date, datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from models import (
    CATEGORY_LABELS, CLOSED_CODES, DELETABLE_CODES, STATUS_LABELS, Client, Order, PriceItem,
    PrintJob, STATUS_DELIVERED, StatusChange, check_transition, state_for,
)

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

def _ulower(value):
    """Нижній регістр для будь-яких мов. Вбудований LIKE в SQLite не розрізняє
    регістр лише в ASCII, тому для кирилиці («Іван» і «іван») потрібна власна функція."""
    return None if value is None else str(value).casefold()


_UK_ALPHABET = "абвгґдеєжзиіїйклмнопрстуфхцчшщьюя"


def _collation_key(text: str) -> tuple:
    """Ключ порівняння за українським алфавітом: цифри та латиниця йдуть перед
    кирилицею, регістр не враховується. Звичайне порівняння кодів символів ставить
    «і», «ї», «є», «ґ» після «я», тому для імен потрібен власний порядок."""
    return tuple((1, _UK_ALPHABET.index(ch)) if ch in _UK_ALPHABET else (0, ord(ch))
                 for ch in text.casefold())


def _compare_uk(first: str, second: str) -> int:
    a, b = _collation_key(first), _collation_key(second)
    return (a > b) - (a < b)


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
    # SQL-функція ulower(текст) для пошуку без урахування регістру (етап 13).
    connection.create_function("ulower", 1, _ulower, deterministic=True)
    # Сортування імен за українським алфавітом: ORDER BY name COLLATE UKR.
    connection.create_collation("UKR", _compare_uk)
    return connection


def _columns(connection: sqlite3.Connection, table: str) -> set:
    rows = connection.execute("SELECT name FROM pragma_table_info(?)", (table,))
    return {row["name"] for row in rows}


def _migrate(connection: sqlite3.Connection) -> None:
    """Додає колонки, яких немає в базах, створених попередніми етапами.

    orders.closed_at (етап 10): дата видачі чи скасування. Для замовлень, які
    вже були закриті, дата береться із записів історії (лише дата без часу).
    order_status_history.comment (етап 10): коментар чи причина скасування.
    Команди ALTER TABLE не приймають параметрів, але містять лише сталі назви.
    """
    if "closed_at" not in _columns(connection, "orders"):
        with connection:
            connection.execute("ALTER TABLE orders ADD COLUMN closed_at TEXT")
            connection.execute(
                "UPDATE orders SET closed_at = ("
                "  SELECT substr(h.changed_at, 1, 10) FROM order_status_history h"
                "  WHERE h.order_id = orders.id AND h.new_status IN ('delivered', 'cancelled')"
                "  ORDER BY h.id DESC LIMIT 1"
                ") WHERE status IN ('delivered', 'cancelled')"
            )
    if "comment" not in _columns(connection, "order_status_history"):
        with connection:
            connection.execute("ALTER TABLE order_status_history ADD COLUMN comment TEXT")


def init_db(connection: sqlite3.Connection) -> None:
    """Програмно створює таблиці та індекси й додає відсутні колонки.
    Безпечно викликати повторно (CREATE ... IF NOT EXISTS не чіпає вже наявні
    таблиці й дані, а міграція виконується лише за потреби)."""
    connection.executescript(SCHEMA)
    connection.commit()
    _migrate(connection)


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
        closed_at=date.fromisoformat(row["closed_at"]) if row["closed_at"] else None,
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


# --------------------------------------------------------------------------
# Пошук, фільтрація, сортування (етап 13). Усе виконується в SQL; текст
# користувача передається лише параметрами, а колонка сортування береться
# з білого списку, тому в запит не потрапляє нічого, що ввів користувач.
# --------------------------------------------------------------------------

CLIENT_SORTS = {"id": "id", "name": "name COLLATE UKR", "phone": "phone"}
ORDER_SORTS = {
    "id": "o.id",
    "created": "o.created_at",
    "deadline": "o.deadline",
    "total": "o.total_price",
    "client": "c.name COLLATE UKR",
}

_PHONE_DIGITS = "replace(replace(replace(replace(phone, ' ', ''), '-', ''), '(', ''), ')', '')"


def _placeholders(values) -> str:
    """'?, ?, ?' для SQL-умови IN (...) за кількістю значень (самі значення передаються окремо)."""
    return ", ".join("?" * len(values))


def _like_pattern(text: Optional[str]) -> Optional[str]:
    """Шаблон для LIKE '%текст%' без урахування регістру. Символи %, _ і \\ у тексті
    екрануються, тому шукаються як звичайні. Порожній текст дає None (без умови)."""
    if text is None or not text.strip():
        return None
    folded = text.strip().casefold()
    escaped = folded.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def search_clients(connection: sqlite3.Connection, text: Optional[str] = None,
                   sort: str = "id", descending: bool = False) -> List[Client]:
    """Клієнти, в імені, телефоні або email яких є text (без урахування регістру).
    Телефон шукається і як записано, і без пробілів, дужок та дефісів
    (запит «5011» знайде «+380 50 111 22 33»). Без text повертаються всі."""
    if sort not in CLIENT_SORTS:
        raise ValueError(f"Невідоме поле сортування '{sort}'.")
    pattern = _like_pattern(text)
    digits = _like_pattern("".join(ch for ch in text if ch not in " ()-")) if text else None
    direction = "DESC" if descending else "ASC"
    rows = connection.execute(
        "SELECT id, name, phone, email FROM clients "
        "WHERE (? IS NULL OR ulower(name) LIKE ? ESCAPE '\\' "
        "       OR ulower(phone) LIKE ? ESCAPE '\\' "
        "       OR " + _PHONE_DIGITS + " LIKE ? ESCAPE '\\' "
        "       OR ulower(email) LIKE ? ESCAPE '\\') "
        "ORDER BY " + CLIENT_SORTS[sort] + " " + direction + ", id ASC",
        (pattern, pattern, pattern, digits, pattern),
    ).fetchall()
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

def _now() -> str:
    """Поточний час для запису в історію: РРРР-ММ-ДД ГГ:ХХ:СС."""
    return datetime.now().isoformat(sep=" ", timespec="seconds")


def insert_order(connection: sqlite3.Connection, order: Order) -> int:
    """INSERT замовлення та першого запису історії статусів в одній транзакції.
    Записує згенерований id в об'єкт і повертає його."""
    try:
        with connection:
            cursor = connection.execute(
                "INSERT INTO orders (client_id, created_at, deadline, status, total_price) "
                "VALUES (?, ?, ?, ?, ?)",
                (order.client_id, order.created_at.isoformat(),
                 order.deadline.isoformat(), order.status, order.total_price),
            )
            connection.execute(
                "INSERT INTO order_status_history (order_id, old_status, new_status, changed_at) "
                "VALUES (?, NULL, ?, ?)",
                (cursor.lastrowid, order.status, _now()),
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


# Колонки замовлення в порядку, який очікує _row_to_order (один рядок замість трьох копій).
_ORDER_COLUMNS = "id, client_id, created_at, deadline, status, total_price, closed_at"


def get_order(connection: sqlite3.Connection, order_id: int) -> Optional[Order]:
    """SELECT замовлення разом із його позиціями."""
    row = connection.execute(
        "SELECT " + _ORDER_COLUMNS + " FROM orders WHERE id = ?", (order_id,)
    ).fetchone()
    if row is None:
        return None
    order = _row_to_order(row)
    order.jobs = get_jobs(connection, order.id)
    return order


def get_orders(connection: sqlite3.Connection,
               status: Optional[str] = None) -> List[Order]:
    """SELECT замовлень (усіх або за статусом) разом з позиціями."""
    rows = connection.execute(
        "SELECT " + _ORDER_COLUMNS + " FROM orders "
        "WHERE (? IS NULL OR status = ?) ORDER BY id", (status, status)).fetchall()
    orders = [_row_to_order(row) for row in rows]
    for order in orders:
        order.jobs = get_jobs(connection, order.id)
    return orders


def search_orders(connection: sqlite3.Connection, text: Optional[str] = None,
                  status: Optional[str] = None, sort: str = "id",
                  descending: bool = False) -> List[Order]:
    """Замовлення за текстом, статусом і сортуванням (одним SELECT із JOIN).

    text шукається без урахування регістру в імені клієнта та у видах продукції
    позицій замовлення. status відбирає замовлення за статусом. Умови поєднуються
    через І; порожні умови ігноруються. Позиції завантажуються для кожного
    знайденого замовлення.
    """
    if sort not in ORDER_SORTS:
        raise ValueError(f"Невідоме поле сортування '{sort}'.")
    pattern = _like_pattern(text)
    direction = "DESC" if descending else "ASC"
    rows = connection.execute(
        "SELECT o.id, o.client_id, o.created_at, o.deadline, o.status, "
        "       o.total_price, o.closed_at "
        "FROM orders o JOIN clients c ON c.id = o.client_id "
        "WHERE (? IS NULL OR ulower(c.name) LIKE ? ESCAPE '\\' "
        "       OR EXISTS (SELECT 1 FROM print_jobs j WHERE j.order_id = o.id "
        "                  AND ulower(j.product_type) LIKE ? ESCAPE '\\')) "
        "  AND (? IS NULL OR o.status = ?) "
        "ORDER BY " + ORDER_SORTS[sort] + " " + direction + ", o.id ASC",
        (pattern, pattern, pattern, status, status),
    ).fetchall()
    orders = [_row_to_order(row) for row in rows]
    for order in orders:
        order.jobs = get_jobs(connection, order.id)
    return orders


def get_report(connection: sqlite3.Connection) -> dict:
    """Дані звіту (UC7): кількість замовлень за кожним статусом і виручка.

    Виручка - сума total_price лише за виданими замовленнями; скасовані та
    незавершені до неї не входять. Статуси без замовлень повертаються з нулем.
    """
    counts = {code: 0 for code in STATUS_LABELS}
    for row in connection.execute("SELECT status, COUNT(*) AS n FROM orders GROUP BY status"):
        counts[row["status"]] = row["n"]
    revenue = connection.execute(
        "SELECT COALESCE(SUM(total_price), 0) FROM orders WHERE status = ?",
        (STATUS_DELIVERED,),
    ).fetchone()[0]
    return {"counts": counts, "total": sum(counts.values()), "revenue": round(revenue, 2)}


def get_client_names(connection: sqlite3.Connection) -> Dict[int, str]:
    """Словник {id клієнта: ім'я} для підписів у списках замовлень."""
    rows = connection.execute("SELECT id, name FROM clients")
    return {row["id"]: row["name"] for row in rows}


def get_job(connection: sqlite3.Connection, job_id: int) -> Optional[PrintJob]:
    """SELECT однієї позиції за id."""
    row = connection.execute(
        "SELECT id, order_id, product_type, paper_id, format_id, color_id, "
        "quantity, unit_price, price FROM print_jobs WHERE id = ?", (job_id,)
    ).fetchone()
    return _row_to_job(row) if row else None


# ==========================================================================
# UPDATE та DELETE (етап 8)
#
# Усі запити параметризовані: значення передаються окремим кортежем через
# "?", а не вставляються в текст SQL. Після UPDATE/DELETE перевіряється
# cursor.rowcount: якщо запис не знайдено, змінюється нуль рядків, і функція
# викликає ValueError. Виняток усередині "with connection" скасовує транзакцію.
# ==========================================================================

def _require_one(cursor: sqlite3.Cursor, what: str) -> None:
    if cursor.rowcount != 1:
        raise ValueError(f"{what} не знайдено.")


# --------------------------------------------------------------------------
# clients
# --------------------------------------------------------------------------

def update_client(connection: sqlite3.Connection, client: Client) -> None:
    """UPDATE імені, телефону та email клієнта за id. Дублікат телефону дає ValueError."""
    try:
        with connection:
            cursor = connection.execute(
                "UPDATE clients SET name = ?, phone = ?, email = ? WHERE id = ?",
                (client.name.strip(), client.phone.strip(),
                 client.email.strip() if client.email else None, client.id),
            )
            _require_one(cursor, f"Клієнта {client.id}")
    except sqlite3.IntegrityError:
        raise ValueError(f"Клієнт із телефоном {client.phone} уже існує.") from None


def count_orders_for_client(connection: sqlite3.Connection, client_id: int) -> int:
    return connection.execute(
        "SELECT COUNT(*) FROM orders WHERE client_id = ?", (client_id,)
    ).fetchone()[0]


def delete_client(connection: sqlite3.Connection, client_id: int) -> None:
    """DELETE клієнта. Заборонено, якщо в нього є замовлення (зв'язок orders.client_id)."""
    orders_count = count_orders_for_client(connection, client_id)
    if orders_count > 0:
        raise ValueError(
            f"Клієнта видалити не можна: у нього є замовлення ({orders_count}). "
            "Спочатку видаліть їх."
        )
    try:
        with connection:
            cursor = connection.execute("DELETE FROM clients WHERE id = ?", (client_id,))
            _require_one(cursor, f"Клієнта {client_id}")
    except sqlite3.IntegrityError:
        # Запасний захист: те саме правило гарантує зовнішній ключ ON DELETE RESTRICT.
        raise ValueError("Клієнта видалити не можна: на нього посилаються замовлення.") from None


# --------------------------------------------------------------------------
# orders та print_jobs
# --------------------------------------------------------------------------

def update_order_deadline(connection: sqlite3.Connection, order: Order) -> None:
    """UPDATE терміну виконання замовлення за id."""
    try:
        with connection:
            cursor = connection.execute(
                "UPDATE orders SET deadline = ? WHERE id = ?",
                (order.deadline.isoformat(), order.id),
            )
            _require_one(cursor, f"Замовлення {order.id}")
    except sqlite3.IntegrityError:
        raise ValueError("Термін виконання не може бути раніше дати створення.") from None




def update_order_status(connection: sqlite3.Connection, order_id: int,
                        old_status: str, new_status: str,
                        comment: Optional[str] = None,
                        closed_at: Optional[date] = None) -> None:
    """Зміна статусу замовлення: UPDATE orders і INSERT в order_status_history
    в одній транзакції.

    Для завершальних статусів (видане, скасоване) разом зі статусом
    записується дата закриття orders.closed_at; для решти вона лишається
    порожньою. comment потрапляє в історію (причина скасування, примітка до видачі).

    Обидві зміни взаємозалежні: статус без запису в історії або запис без зміни
    статусу порушили б облік. Тому якщо будь-який із запитів завершиться
    помилкою, скасовується все, і БД лишається такою, якою була.

    Умова `status = old_status` входить у UPDATE: якщо статус у БД уже
    змінився (наприклад, іншим запуском програми), нічого не зміниться, і буде
    помилка. Так процес не може «перестрибнути» етап на застарілих даних.
    """
    check_transition(old_status, new_status)    # правила переходів (models.ALLOWED_TRANSITIONS)
    if new_status in CLOSED_CODES and closed_at is None:
        raise ValueError("Для завершення замовлення потрібна дата закриття.")
    closed_value = closed_at.isoformat() if new_status in CLOSED_CODES else None
    try:
        with connection:
            cursor = connection.execute(
                "UPDATE orders SET status = ?, closed_at = ? WHERE id = ? AND status = ?",
                (new_status, closed_value, order_id, old_status),
            )
            if cursor.rowcount != 1:
                row = connection.execute(
                    "SELECT status FROM orders WHERE id = ?", (order_id,)
                ).fetchone()
                if row is None:
                    raise ValueError(f"Замовлення {order_id} не знайдено.")
                raise ValueError(
                    f"Статус замовлення вже змінився: зараз "
                    f"'{STATUS_LABELS.get(row['status'], row['status'])}'. Оновіть дані."
                )
            connection.execute(
                "INSERT INTO order_status_history "
                "(order_id, old_status, new_status, changed_at, comment) "
                "VALUES (?, ?, ?, ?, ?)",
                (order_id, old_status, new_status, _now(), comment),
            )
    except sqlite3.Error as error:
        raise ValueError(f"Не вдалося змінити статус, зміни скасовано: {error}") from None


def get_status_history(connection: sqlite3.Connection, order_id: int) -> List[StatusChange]:
    """SELECT історії статусів замовлення від найстарішого запису до найновішого."""
    rows = connection.execute(
        "SELECT order_id, old_status, new_status, changed_at, comment FROM order_status_history "
        "WHERE order_id = ? ORDER BY id", (order_id,)
    )
    return [StatusChange(r["order_id"], r["old_status"], r["new_status"], r["changed_at"],
                         r["comment"])
            for r in rows]


def delete_order(connection: sqlite3.Connection, order_id: int) -> None:
    """DELETE замовлення разом з його позиціями (ON DELETE CASCADE).

    Дозволено лише для статусів 'нове' та 'скасоване'. Умова на статус
    входить у сам запит, тому перевірка й видалення виконуються атомарно.
    """
    with connection:
        cursor = connection.execute(
            "DELETE FROM orders WHERE id = ? AND status IN (" + _placeholders(DELETABLE_CODES) + ")",
            (order_id, *DELETABLE_CODES),
        )
        if cursor.rowcount == 1:
            return
    row = connection.execute(
        "SELECT status FROM orders WHERE id = ?", (order_id,)
    ).fetchone()
    if row is None:
        raise ValueError(f"Замовлення {order_id} не знайдено.")
    raise ValueError(
        f"Замовлення зі статусом '{STATUS_LABELS.get(row['status'], row['status'])}' "
        "видалити не можна: видаляти можна лише нові або скасовані."
    )


def _require_editable_order(connection: sqlite3.Connection, order_id: int) -> None:
    row = connection.execute(
        "SELECT status FROM orders WHERE id = ?", (order_id,)
    ).fetchone()
    if row is None:
        raise ValueError(f"Замовлення {order_id} не знайдено.")
    if not state_for(row["status"]).can_edit():
        raise ValueError("Замовлення вже в роботі, змінювати позиції не можна.")


def update_print_job(connection: sqlite3.Connection, order: Order, job: PrintJob) -> None:
    """UPDATE позиції (вид продукції, тираж, вартість) та суми замовлення
    в одній транзакції. Дозволено лише для замовлення зі статусом 'нове'."""
    try:
        with connection:
            _require_editable_order(connection, order.id)
            cursor = connection.execute(
                "UPDATE print_jobs SET product_type = ?, quantity = ?, price = ? "
                "WHERE id = ? AND order_id = ?",
                (job.product_type, job.quantity, job.price, job.id, order.id),
            )
            _require_one(cursor, f"Позицію {job.id} у замовленні {order.id}")
            connection.execute(
                "UPDATE orders SET total_price = ? WHERE id = ?",
                (order.total_price, order.id),
            )
    except sqlite3.IntegrityError as error:
        raise ValueError(f"Не вдалося зберегти зміни: {error}") from None


def delete_print_job(connection: sqlite3.Connection, order: Order, job_id: int) -> None:
    """DELETE позиції та UPDATE суми замовлення в одній транзакції.
    Дозволено лише для замовлення зі статусом 'нове'."""
    with connection:
        _require_editable_order(connection, order.id)
        cursor = connection.execute(
            "DELETE FROM print_jobs WHERE id = ? AND order_id = ?", (job_id, order.id)
        )
        _require_one(cursor, f"Позицію {job_id} у замовленні {order.id}")
        connection.execute(
            "UPDATE orders SET total_price = ? WHERE id = ?",
            (order.total_price, order.id),
        )


# --------------------------------------------------------------------------
# price_items
# --------------------------------------------------------------------------

def insert_price_item(connection: sqlite3.Connection, item: PriceItem) -> int:
    """INSERT рядка прайсу. Дублікат пари (категорія, назва) дає ValueError."""
    try:
        with connection:
            cursor = connection.execute(
                "INSERT INTO price_items (category, name, unit_price) VALUES (?, ?, ?)",
                (item.category, item.name.strip(), item.unit_price),
            )
    except sqlite3.IntegrityError:
        raise ValueError(
            f"у категорії '{CATEGORY_LABELS[item.category]}' уже є позиція '{item.name}'."
        ) from None
    item.id = cursor.lastrowid
    return item.id


def update_price_item(connection: sqlite3.Connection, item: PriceItem) -> None:
    """UPDATE назви та ціни рядка прайсу. Категорію змінювати не можна.

    Нова ціна діє лише для нових позицій: у print_jobs ціни збережені
    на момент оформлення (BR-4).
    """
    try:
        with connection:
            cursor = connection.execute(
                "UPDATE price_items SET name = ?, unit_price = ? WHERE id = ?",
                (item.name.strip(), item.unit_price, item.id),
            )
            _require_one(cursor, f"Рядок прайсу {item.id}")
    except sqlite3.IntegrityError:
        raise ValueError(
            f"у категорії '{CATEGORY_LABELS[item.category]}' уже є позиція '{item.name}'."
        ) from None


def count_jobs_using_price_item(connection: sqlite3.Connection, item_id: int) -> int:
    return connection.execute(
        "SELECT COUNT(*) FROM print_jobs "
        "WHERE paper_id = ? OR format_id = ? OR color_id = ?",
        (item_id, item_id, item_id),
    ).fetchone()[0]


def delete_price_item(connection: sqlite3.Connection, item_id: int) -> None:
    """DELETE рядка прайсу. Заборонено, якщо він використовується в позиціях друку."""
    used = count_jobs_using_price_item(connection, item_id)
    if used > 0:
        raise ValueError(
            f"Рядок прайсу видалити не можна: він використовується в позиціях друку ({used})."
        )
    try:
        with connection:
            cursor = connection.execute("DELETE FROM price_items WHERE id = ?", (item_id,))
            _require_one(cursor, f"Рядок прайсу {item_id}")
    except sqlite3.IntegrityError:
        raise ValueError("Рядок прайсу видалити не можна: він використовується.") from None
