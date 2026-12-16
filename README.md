# practice_variant_05 — Система обліку замовлень друкарні

Консольна програма на Python з базою даних SQLite для обліку замовлень у друкарні: створення замовлень, вибір параметрів друку, розрахунок вартості, відстеження виконання.

## Мета та призначення

Автоматизувати облік замовлень друкарні замість ручного ведення записів (папір, таблиці). Система призначена для співробітників друкарні:

- **менеджер** оформлює замовлення, підбирає параметри друку, повідомляє клієнту вартість;
- **оператор друку** змінює статус замовлень (у друці, готове);
- **адміністратор** переглядає замовлення й клієнтів, формує звіт.

Рівень складності: базовий (4 сутності, 8 основних функцій), доповнений СУБД SQLite з пов'язаними таблицями, станами замовлення та автотестами.

## Можливості

| Функція | Пункт меню |
|---------|-----------|
| Додати клієнта (унікальний телефон, перевірка полів) | 1 |
| Список і пошук клієнтів (без урахування регістру, сортування за українським алфавітом) | 2 |
| Створити замовлення для клієнта з терміном виконання | 3 |
| Додати позицію друку: продукція, папір, формат, кольоровість, тираж; вартість рахується за прайсом | 4 |
| Розрахунок вартості замовлення: склад суми по позиціях | 5 |
| Виконання замовлення: нове → у друці → готове (з підтвердженням і історією статусів) | 6 |
| Пошук і перегляд замовлень: текст, статус, сортування | 7 |
| Звіт: кількість замовлень за статусами, виручка за видані | 8 |
| Керування даними: редагування й видалення клієнтів, замовлень, позицій, рядків прайсу з контролем зв'язків | 9 |
| Завершення: видача готового замовлення або скасування нового, повторні дії відхиляються | 10 |

**Вартість позиції** = (ціна паперу + ціна формату + ціна кольоровості) × тираж. Вартість замовлення = сума позицій. Виручка у звіті = сума виданих замовлень, скасовані не враховуються.

**Стани замовлення:** нове, у друці, готове, видане, скасоване. Дозволені чотири переходи: нове → у друці, нове → скасоване, у друці → готове, готове → видане. Решту відхиляє модель, функція БД і тригер SQLite (див. `docs/states.md`).

Некоректний ввід (літери, порожній рядок, число поза межами, неіснуючий номер) не перериває програму: виводиться повідомлення й меню показується знову.

## Вимоги до середовища

- Python 3.8 або новіший (код не використовує синтаксису новіших версій; запускався й тестувався на Python 3.13);
- модуль `sqlite3` зі стандартної бібліотеки (зовнішніх бібліотек і `pip install` не потрібно);
- консоль з підтримкою UTF-8 (повідомлення українською).

## Інструкція запуску

1. Завантажте проєкт і перейдіть у його папку:
   ```bash
   cd practice_variant_05
   ```
2. Запустіть програму:
   ```bash
   python main.py
   ```
   (на Linux і macOS може знадобитись `python3 main.py`).
3. Під час першого запуску програма сама створить файл бази `data/printshop.db`, таблиці та початковий прайс. Під час наступних запусків відкривається та сама база з усіма даними.
4. Для швидкого знайомства заповніть базу демонстраційними даними (8 клієнтів, 10 замовлень) і запустіть програму:
   ```bash
   python demo_data.py
   python main.py
   ```
5. Інший файл бази можна вказати змінною середовища `PRINTSHOP_DB`:
   - Linux, macOS: `PRINTSHOP_DB=my.db python main.py`
   - Windows PowerShell: `$env:PRINTSHOP_DB="my.db"; python main.py`

Перевірка класів без бази даних: `python demo_models.py`.

### Швидкий сценарій

Пункт 1 (додати клієнта) → 3 (створити замовлення) → 4 (додати позицію: папір 1, формат 3, кольоровість 7, тираж 500; вартість 2850.00) → 5 (переглянути розрахунок) → 6 двічі (у друці, готове) → 10 (видати) → 8 (звіт). Вийдіть (`0`), запустіть програму знову та перегляньте замовлення пунктом 7: дані збереглися.

## Тестування

Автотести (модуль `unittest`, зовнішніх бібліотек немає) лежать у папці `tests/`. Запуск з кореня проєкту:

```bash
python -m unittest discover -s tests -v
```

Тести SQLite використовують окрему тимчасову базу, яка створюється й видаляється для кожного тесту; основна база `data/printshop.db` не чіпається. Результати: `docs/automated-test-results.md` (57 тестів). Ручне тестування: `docs/test-plan.md`, `docs/test-cases.md`, `docs/manual-test-results.md`, дефекти: `docs/bug-reports.md`.

## Структура бази даних SQLite

Файл `data/printshop.db`, п'ять пов'язаних таблиць (повна схема: `docs/schema.sql`, діаграма: `docs/er-diagram.png`). Таблиці створюються програмно під час запуску (`CREATE TABLE IF NOT EXISTS`), тому повторне відкриття вже створеної бази безпечне.

| Таблиця | Призначення | Ключі та обмеження |
|---------|-------------|--------------------|
| `clients` | клієнти | PK `id`; `phone` UNIQUE NOT NULL |
| `price_items` | прайс: папір, формат, кольоровість | PK `id`; `category` CHECK (paper, format, color); `unit_price` ≥ 0; UNIQUE (category, name) |
| `orders` | замовлення | PK `id`; FK `client_id` → `clients` (RESTRICT); `status` CHECK (5 значень); `deadline` ≥ `created_at`; `total_price` ≥ 0; `closed_at` |
| `print_jobs` | позиції друку | PK `id`; FK `order_id` → `orders` (CASCADE); FK `paper_id`, `format_id`, `color_id` → `price_items` (RESTRICT); `quantity` ≥ 1 |
| `order_status_history` | історія змін статусу | PK `id`; FK `order_id` → `orders` (CASCADE); `old_status`, `new_status`, `changed_at`, `comment` |

Зв'язки: клієнт 1 — N замовлень, замовлення 1 — N позицій і 1 — N записів історії, рядок прайсу 1 — N позицій (у трьох ролях: папір, формат, кольоровість). Тригер `trg_orders_status_transition` забороняє недозволені переходи статусу навіть при прямому `UPDATE`.

### Приклади операцій із базою даних

Запити нижче виконано на демонстраційних даних (`python demo_data.py`). Файл можна відкрити в будь-якому SQLite-клієнті (наприклад, DB Browser for SQLite) або з Python.

```sql
-- SELECT: замовлення зі статусом «готове» разом з іменем клієнта (JOIN)
SELECT o.id, c.name, o.status, o.total_price
FROM orders o JOIN clients c ON c.id = o.client_id
WHERE o.status = 'ready' ORDER BY o.id;
-- (6, 'Олег Шевченко', 'ready', 6000.0), (7, 'Кав''ярня «Смак»', 'ready', 1580.0)

-- SELECT: склад замовлення #2 з назвами параметрів з прайсу
SELECT j.product_type, p.name AS paper, f.name AS format, k.name AS color,
       j.quantity, j.unit_price, j.price
FROM print_jobs j
JOIN price_items p ON p.id = j.paper_id
JOIN price_items f ON f.id = j.format_id
JOIN price_items k ON k.id = j.color_id
WHERE j.order_id = 2;
-- ('Флаєри', 'Офсетний 80 г/м2', 'A5', 'Кольоровий 4+0', 2000, 6.5, 13000.0)
-- ('Плакати', 'Крейдований 130 г/м2', 'A6', 'Кольоровий 4+0', 20, 7.2, 144.0)

-- Звіт: кількість замовлень за статусами та виручка (лише видані)
SELECT status, COUNT(*) FROM orders GROUP BY status;
SELECT SUM(total_price) FROM orders WHERE status = 'delivered';   -- 9950.0

-- Перевірка цілісності: сума замовлення дорівнює сумі його позицій
SELECT o.id, o.total_price, (SELECT SUM(price) FROM print_jobs WHERE order_id = o.id)
FROM orders o WHERE o.id IN (1, 2);                               -- (1, 3750.0, 3750.0), (2, 13144.0, 13144.0)
```

Зміна даних з Python (параметризовані запити, значення передаються окремо від SQL):

```python
import sqlite3
conn = sqlite3.connect("data/printshop.db")
conn.execute("PRAGMA foreign_keys = ON")          # без цього SQLite не перевіряє зовнішні ключі

with conn:                                         # транзакція: або все, або нічого
    conn.execute("INSERT INTO clients (name, phone) VALUES (?, ?)", ("Тест", "0507777777"))
    conn.execute("UPDATE orders SET deadline = ? WHERE id = ?", ("2027-01-10", 1))

conn.execute("DELETE FROM clients WHERE id = 1")
# sqlite3.IntegrityError: FOREIGN KEY constraint failed  (у клієнта є замовлення)
```

Зазвичай такі зміни виконують через меню програми: вона додатково перевіряє бізнес-правила й веде історію статусів.

## Структура проєкту

```
practice_variant_05/
├── main.py          # цикл програми та консольне меню
├── models.py        # класи Client, Order, PrintJob, PriceItem (бізнес-правила, без SQL)
├── order_states.py  # патерн State: стани замовлення й переходи
├── database.py      # уся робота з SQLite: схема, запити, транзакції
├── services.py      # діалоги меню: запитують дані, викликають models і database
├── console_io.py    # введення й розбір значень (числа, дати, підтвердження)
├── demo_data.py     # демонстраційні дані (python demo_data.py)
├── demo_models.py   # приклади об'єктів без БД (python demo_models.py)
├── tests/           # автотести unittest
│   ├── helpers.py
│   ├── test_models.py
│   ├── test_business_rules.py
│   ├── test_errors.py
│   ├── test_database.py
│   ├── test_services.py
│   └── test_menu.py
├── .gitignore
├── README.md
└── docs/            # аналіз, вимоги, діаграми, документація й результати тестування
```

Вміст `docs/`: `analysis.md`, `requirements.md`, `scenarios.md`, `data-model.md`, `crud.md`, `business-process.md`, `business-check.md`, `states.md`, `validation.md`, `search-check.md`, `design-pattern.md`, `integration-check.md`, `test-plan.md`, `test-cases.md`, `manual-test-results.md`, `bug-reports.md`, `automated-test-results.md`, `schema.sql`, діаграми `use-case.png`, `class-diagram.png`, `er-diagram.png`, `state-diagram.png`, `pattern-diagram.png`.

## Архітектура

Шари залежать лише в один бік: `main.py` → `services.py` → `models.py` + `database.py`. Предметна логіка (`models.py`, `order_states.py`) не містить SQL і введення-виведення; SQL зосереджений у `database.py`; діалоги з користувачем у `services.py`. Статуси замовлення реалізовані патерном State (`docs/design-pattern.md`).

## Етапи роботи

- [x] День 1 — підготовка проєкту, аналіз предметної області
- [x] День 2 — вимоги, User Stories, бізнес-правила
- [x] День 3 — Use Case діаграма та сценарії
- [x] День 4 — діаграма класів, ER-діаграма, модель даних
- [x] День 5 — models.py, services.py, консольне меню
- [x] День 6 — класи моделей за UML, підготовка database.py
- [x] День 7 — збереження в SQLite
- [x] День 8 — редагування та видалення (CRUD), `docs/crud.md`
- [x] День 9 — бізнес-процес «виконання замовлення», `docs/business-process.md`
- [x] День 10 — видача й скасування, `docs/business-check.md`
- [x] День 11 — стани замовлення, `docs/states.md`
- [x] День 12 — валідація введення, `docs/validation.md`
- [x] День 13 — пошук, фільтрація, сортування, `docs/search-check.md`
- [x] День 14 — патерн State, `docs/design-pattern.md`
- [x] День 15 — інтеграційна перевірка, `docs/integration-check.md`
- [x] День 16 — тест-план і тест-кейси
- [x] День 17 — ручне тестування, `docs/manual-test-results.md`, `docs/bug-reports.md`
- [x] День 18 — автотести, `docs/automated-test-results.md`
- [x] День 19 — виправлення дефектів (пункти меню 5 і 8, повідомлення), повторне тестування, оновлення документації
