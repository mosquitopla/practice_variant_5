# Модель даних: система обліку замовлень друкарні

## 1. Класи предметної області

Класи виділені з предметної області друкарні (див. `analysis.md`, `requirements.md`):

| Клас | Що відображає |
|------|---------------|
| `Client` | Замовник друкарської продукції |
| `Order` | Замовлення клієнта з терміном виконання та статусом |
| `PrintJob` | Окрема робота в замовленні (наприклад, флаєри 100 шт.) з параметрами друку |
| `PriceItem` | Рядок прайсу: ціна одиниці паперу, формату або кольоровості |

Діаграма класів: ![Class Diagram](class-diagram.png)

### 1.1. Client (Клієнт)

| Атрибут | Тип Python | Опис та обмеження |
|---------|-----------|-------------------|
| `id` | `int` | Унікальний номер клієнта (генерується БД) |
| `name` | `str` | Ім'я або назва компанії, обов'язкове |
| `phone` | `str` | Телефон, обов'язковий, унікальний (BR-1) |
| `email` | `str \| None` | Електронна пошта, необов'язкова |

| Метод | Призначення |
|-------|-------------|
| `validate() -> None` | Перевіряє, що ім'я та телефон не порожні; інакше генерує помилку (BR-1) |
| `__str__() -> str` | Рядок для виводу у списку клієнтів (UC1, UC2) |

### 1.2. Order (Замовлення)

| Атрибут | Тип Python | Опис та обмеження |
|---------|-----------|-------------------|
| `id` | `int` | Унікальний номер замовлення |
| `client_id` | `int` | Номер клієнта-замовника |
| `created_at` | `date` | Дата створення (ставиться автоматично) |
| `deadline` | `date` | Термін виконання, не раніше `created_at` (BR-5) |
| `status` | `str` | `new`, `in_progress`, `ready`, `delivered` або `cancelled` |
| `total_price` | `float` | Загальна вартість, сума цін усіх позицій (BR-4) |
| `closed_at` | `date \| None` | Дата закриття (видача або скасування, етап 10); для відкритих замовлень `None` |

| Метод | Призначення |
|-------|-------------|
| `add_job(job: PrintJob) -> None` | Додає позицію до замовлення (лише якщо `can_edit()`), після цього викликає `recalc_total()` (UC3) |
| `recalc_total() -> float` | Обчислює суму цін усіх позицій і оновлює `total_price` (UC4) |
| `change_status(new_status: str) -> None` | Змінює статус за правилами послідовності; для `in_progress` перевіряє наявність позицій (UC5, BR-2, BR-5) |
| `can_edit() -> bool` | Повертає `True`, якщо статус `new`, тобто позиції можна додавати (BR-2) |
| `cancel() -> None` | Скасовує замовлення; можливо лише зі статусу `new` (BR-5); встановлює `closed_at` |
| `complete() -> None` | Видає готове замовлення клієнту (`ready → delivered`), встановлює `closed_at`; повторна видача відхиляється (етап 10) |
| `allowed_next() -> tuple` | Статуси, у які можна перейти з поточного (етап 11) |
| `is_closed() -> bool` | `True` для статусів `delivered` і `cancelled` |
| `remove_job(job_id: int) -> PrintJob` | Прибирає позицію із замовлення (лише у статусі `new`) і перераховує суму (етап 8) |
| `change_deadline(d: date) -> None` | Змінює термін виконання; закрите замовлення та дата раніше за створення відхиляються (етап 8) |
| `can_delete() -> bool` | `True` для статусів `new` і `cancelled`: лише такі замовлення можна видалити (етап 8) |

### 1.3. PrintJob (Позиція друку)

| Атрибут | Тип Python | Опис та обмеження |
|---------|-----------|-------------------|
| `id` | `int` | Унікальний номер позиції |
| `order_id` | `int` | Номер замовлення, до якого належить позиція |
| `product_type` | `str` | Вид продукції: візитки, флаєри, буклети тощо |
| `paper_id` | `int` | Тип паперу (посилання на `PriceItem` з категорією `paper`) |
| `format_id` | `int` | Формат (посилання на `PriceItem` з категорією `format`) |
| `color_id` | `int` | Кольоровість (посилання на `PriceItem` з категорією `color`) |
| `quantity` | `int` | Тираж, ціле число не менше 1 (BR-3) |
| `unit_price` | `float` | Ціна однієї одиниці = папір + формат + кольоровість на момент оформлення |
| `price` | `float` | Вартість позиції = `unit_price × quantity` |

| Метод | Призначення |
|-------|-------------|
| `calculate_price(paper, fmt, color) -> float` | Бере ціни трьох `PriceItem`, обчислює `unit_price` та `price` за формулою (UC4, BR-4) |
| `validate() -> None` | Перевіряє тираж ≥ 1 та наявність усіх параметрів (BR-3) |
| `update(product_type, quantity) -> None` | Змінює вид продукції й тираж, перераховує вартість за збереженою `unit_price` (етап 8) |
| `describe() -> str` | Короткий опис позиції для виводу (UC6) |

### 1.4. PriceItem (Рядок прайсу)

| Атрибут | Тип Python | Опис та обмеження |
|---------|-----------|-------------------|
| `id` | `int` | Унікальний номер рядка прайсу |
| `category` | `str` | `paper`, `format` або `color` |
| `name` | `str` | Назва, наприклад «A5» або «Кольоровий 4+0» |
| `unit_price` | `float` | Ціна за одиницю тиражу, не від'ємна |

| Метод | Призначення |
|-------|-------------|
| `validate() -> None` | Перевіряє допустиму категорію та невід'ємну ціну |
| `__str__() -> str` | Рядок «назва: ціна» для списку варіантів при виборі параметрів (UC3) |

Приклад прайсу (умовні ціни, для початкового наповнення БД):

| Категорія | Назва | Ціна |
|-----------|-------|------|
| paper | Офсетний 80 г/м² | 2,00 |
| paper | Крейдований 130 г/м² | 3,50 |
| format | A6 | 0,70 |
| format | A5 | 1,50 |
| format | A4 | 2,50 |
| color | Чорно-білий | 1,00 |
| color | Кольоровий 4+0 | 3,00 |
| color | Кольоровий 4+4 | 5,00 |

## 2. Зв'язки між класами

| Зв'язок | Кратність | Тип | Пояснення |
|---------|-----------|-----|-----------|
| `Client` — `Order` | 1 — 0..* | Асоціація | Клієнт може мати багато замовлень або жодного; кожне замовлення належить рівно одному клієнту. Клієнта з замовленнями видалити не можна. |
| `Order` — `PrintJob` | 1 — 1..* | Композиція | Позиція не існує без замовлення: при видаленні замовлення видаляються і його позиції. Готове до друку замовлення має мати хоча б одну позицію (BR-2). |
| `PrintJob` — `PriceItem` | * — 1 (три ролі) | Асоціація | Кожна позиція посилається на три рядки прайсу: папір (`paper_id`), формат (`format_id`), кольоровість (`color_id`). Один рядок прайсу може використовуватися в багатьох позиціях. Використаний рядок прайсу видалити не можна. |

Чому в `PrintJob` зберігаються `unit_price` і `price`, а не лише посилання на прайс: ціни в прайсі можуть змінитися, але вартість уже оформленого замовлення не повинна змінюватися (BR-4). Тому під час додавання позиції ціни копіюються в `PrintJob`.

## 3. Де і як зберігатимуться об'єкти

- **Сховище:** база даних SQLite, один файл `data/printshop.db` у папці проєкту. SQLite вбудована в Python (модуль `sqlite3`), окремий сервер не потрібен. Файл БД не додається до Git (буде вказано в `.gitignore`).
- **Під час роботи програми** об'єкти `Client`, `Order`, `PrintJob`, `PriceItem` створюються в пам'яті з рядків таблиць і після зміни записуються назад у БД. Кожен клас відповідає одній таблиці, кожен атрибут — одному стовпцю.
- **Доступ до БД** буде зосереджено в окремому модулі (наприклад, `database.py`), щоб решта коду не містила SQL. Під час підключення вмикається `PRAGMA foreign_keys = ON`, інакше SQLite не перевіряє зовнішні ключі.
- **Транзакції:** додавання позиції та оновлення `orders.total_price` виконуються в одній транзакції, щоб сума замовлення завжди відповідала його позиціям.
- **Початкові дані:** таблиця `price_items` заповнюється прайсом при першому створенні БД.

Відповідність типів Python та SQLite:

| Python | SQLite | Примітка |
|--------|--------|----------|
| `int` | `INTEGER` | Ключі та тираж |
| `str` | `TEXT` | Імена, статуси, категорії |
| `float` | `REAL` | Ціни (при виводі округлюються до 2 знаків) |
| `date` | `TEXT` | У форматі `РРРР-ММ-ДД`; такі рядки правильно порівнюються як дати |

## 4. ER-діаграма

![ER Diagram](er-diagram.png)

Назву таблиці `orders` вжито у множині, бо `ORDER` є зарезервованим словом SQL. Решта таблиць названа так само у множині: `clients`, `print_jobs`, `price_items`.

### 4.1. Таблиці та ключі

| Таблиця | Первинний ключ | Зовнішні ключі | Інші обмеження |
|---------|----------------|----------------|----------------|
| `clients` | `id` | — | `phone` UNIQUE, `name` і `phone` NOT NULL |
| `price_items` | `id` | — | UNIQUE (`category`, `name`); `category` ∈ {paper, format, color}; `unit_price` ≥ 0 |
| `orders` | `id` | `client_id` → `clients.id` (ON DELETE RESTRICT) | `status` ∈ допустимих значень; `deadline` ≥ `created_at`; `total_price` ≥ 0 |
| `print_jobs` | `id` | `order_id` → `orders.id` (ON DELETE CASCADE); `paper_id`, `format_id`, `color_id` → `price_items.id` (ON DELETE RESTRICT) | `quantity` ≥ 1; `unit_price` і `price` ≥ 0 |

### 4.2. SQL-схема (проєкт)

Схему перевірено в SQLite у пам'яті (синтаксис, ключі, обмеження); файл БД на цьому етапі не створюється.

```sql
PRAGMA foreign_keys = ON;

CREATE TABLE clients (
    id    INTEGER PRIMARY KEY AUTOINCREMENT,
    name  TEXT NOT NULL,
    phone TEXT NOT NULL UNIQUE,
    email TEXT
);

CREATE TABLE price_items (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    category   TEXT NOT NULL CHECK (category IN ('paper', 'format', 'color')),
    name       TEXT NOT NULL,
    unit_price REAL NOT NULL CHECK (unit_price >= 0),
    UNIQUE (category, name)
);

CREATE TABLE orders (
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

CREATE TABLE print_jobs (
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

CREATE INDEX idx_orders_client_id ON orders (client_id);
CREATE INDEX idx_orders_status    ON orders (status);
CREATE INDEX idx_print_jobs_order ON print_jobs (order_id);
```

### 4.3. Що БД перевіряє сама, а що програма

| Правило | Де забезпечується |
|---------|-------------------|
| BR-1: унікальний телефон, обов'язкові поля | БД (`UNIQUE`, `NOT NULL`) та `Client.validate()` |
| BR-2: позиції лише у статусі `new`; друк лише з позиціями | Програма (`Order.can_edit()`, `Order.change_status()`) |
| BR-3: тираж ≥ 1 | БД (`CHECK`) та `PrintJob.validate()` |
| BR-3: paper/format/color обираються з прайсу із правильною категорією | БД перевіряє існування рядка прайсу (FK); відповідність категорії перевіряє програма |
| BR-4: вартість лише автоматична | Програма (`PrintJob.calculate_price()`, `Order.recalc_total()`) |
| BR-5: допустимі значення статусу, термін ≥ дати створення | БД (`CHECK`); послідовність переходів перевіряє програма (`Order.change_status()`) |

## 5. Відповідність моделі функціям і вимогам

| Функція (UC) | Класи | Таблиці |
|--------------|-------|---------|
| UC1 Зареєструвати клієнта | `Client` | `clients` (INSERT) |
| UC2 Створити замовлення | `Client`, `Order` | `clients` (SELECT), `orders` (INSERT) |
| UC3 Додати позицію друку | `Order`, `PrintJob`, `PriceItem` | `price_items` (SELECT), `print_jobs` (INSERT), `orders` (UPDATE) |
| UC4 Розрахувати вартість | `PrintJob`, `Order`, `PriceItem` | `print_jobs`, `orders`, `price_items` |
| UC5 Змінити статус | `Order` | `orders` (UPDATE), `print_jobs` (перевірка наявності позицій) |
| UC6 Знайти та переглянути замовлення | `Order`, `Client`, `PrintJob` | `orders`, `clients`, `print_jobs` (SELECT з JOIN) |
| UC7 Сформувати звіт | `Order` | `orders` (SELECT з групуванням за статусом, сума `total_price`) |

Усі чотири класи й чотири таблиці прямо випливають із предметної області друкарні (клієнт, замовлення, позиція друку з параметрами, прайс) і покривають усі сім варіантів використання та вісім функцій з першого етапу.

## 6. Уточнення відносно попередніх етапів

На першому етапі в `PrintJob` були текстові поля `format`, `paper_type`, `color_mode`. Під час проєктування БД їх замінено на зовнішні ключі `format_id`, `paper_id`, `color_id` до `price_items`, а також додано `unit_price`. Це усуває дублювання назв і помилки введення, а BR-3 («параметри лише з прайсу») стає частиною структури БД. Файли `analysis.md` та `README.md` оновлено відповідно.

Етап 11: таблиця дозволених переходів статусу `ALLOWED_TRANSITIONS` (`models.py`), метод `Order.allowed_next()` і тригер `trg_orders_status_transition` у SQLite. Опис станів і переходів: `docs/states.md`, `docs/state-diagram.png`.

Етап 10: до `Order` додано атрибут `closed_at` та методи `complete()`, `is_closed()`; до таблиць `orders` (`closed_at`) і `order_status_history` (`comment`) додано по колонці. Старі бази оновлюються автоматично. Опис: `docs/business-check.md`.

Етап 8: до класів `Order` (`remove_job`, `change_deadline`, `can_delete`) і `PrintJob` (`update`) додано методи для редагування та видалення; діаграму класів оновлено. Опис операцій і правил цілісності: `docs/crud.md`.

## 7. Етап 9: історія статусів замовлення

Для основного бізнес-процесу (`docs/business-process.md`) додано таблицю `order_status_history`: кожна зміна статусу замовлення записується окремим рядком. Це реалізує «відстеження виконання» з теми варіанта.

| Поле | Тип | Опис |
|------|-----|------|
| `id` | INTEGER, PK | Номер запису |
| `order_id` | INTEGER, FK → `orders.id`, `ON DELETE CASCADE` | Замовлення; при його видаленні історія видаляється |
| `old_status` | TEXT, NULL | Попередній статус; `NULL` для запису про створення замовлення |
| `new_status` | TEXT NOT NULL | Новий статус, одне з допустимих значень (`CHECK`) |
| `changed_at` | TEXT NOT NULL | Час зміни, `РРРР-ММ-ДД ГГ:ХХ:СС` |
| `comment` | TEXT, NULL | Коментар до зміни: примітка до видачі або причина скасування (етап 10) |

Зв'язок: `orders` 1 — N `order_status_history`. Запис додається в одній транзакції з `UPDATE orders` (зміна статусу) або `INSERT INTO orders` (створення). У коді запис представлено простим незмінним типом `StatusChange` (`NamedTuple` у `models.py`), а не п'ятим повноцінним класом, тому діаграма класів лишається з чотирма класами. Схема: `docs/schema.sql`, діаграма: `docs/er-diagram.png`.
