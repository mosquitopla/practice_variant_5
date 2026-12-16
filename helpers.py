"""Спільні допоміжні засоби для тестів.

Тести ніколи не працюють з основною базою програми (data/printshop.db):
змінна PRINTSHOP_DB ще до імпорту database вказує на тимчасовий файл, а кожен
тест SQLite створює власну окрему базу в тимчасовій папці й видаляє її після себе.
"""
import atexit
import os
import shutil
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Страховка: навіть якщо код випадково звернеться до шляху за замовчуванням,
# це буде тимчасовий файл, а не основна база.
_GUARD_DIR = tempfile.mkdtemp(prefix="printshop_guard_")
atexit.register(shutil.rmtree, _GUARD_DIR, ignore_errors=True)
os.environ["PRINTSHOP_DB"] = os.path.join(_GUARD_DIR, "guard.db")

import database  # noqa: E402
from models import Client, Order, PrintJob  # noqa: E402

TODAY = date(2026, 12, 15)    # фіксована дата створення, щоб результати не залежали від дня запуску


def days(count: int) -> date:
    """Дата через count днів після TODAY."""
    return TODAY + timedelta(days=count)


class DatabaseTestCase(unittest.TestCase):
    """Базовий клас: перед кожним тестом створює окрему тестову базу SQLite у
    тимчасовій папці, після тесту закриває й видаляє її."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.mkdtemp(prefix="printshop_test_")
        self.db_path = os.path.join(self.tmp_dir, "test.db")
        self.addCleanup(shutil.rmtree, self.tmp_dir, ignore_errors=True)
        self.connection = database.setup_database(self.db_path)
        self.addCleanup(self.connection.close)

    # ---- зручні створювачі даних ----
    def make_client(self, name="Олена Коваль", phone="+380501112233", email=None) -> Client:
        client = Client(name, phone, email)
        client.validate()
        database.insert_client(self.connection, client)
        return client

    def make_order(self, client_id: int, deadline=None) -> Order:
        order = Order(client_id, deadline or days(10), created_at=TODAY)
        database.insert_order(self.connection, order)
        return order

    def make_job(self, order: Order, quantity=500, paper=1, fmt=3, color=7,
                 product="флаєри") -> PrintJob:
        """Позиція за прайсом: за замовчуванням (2.00 + 0.70 + 3.00) x 500 = 2850.00."""
        job = PrintJob(order.id, product, quantity)
        job.calculate_price(database.get_price_item(self.connection, paper),
                            database.get_price_item(self.connection, fmt),
                            database.get_price_item(self.connection, color))
        order.add_job(job)
        database.insert_print_job(self.connection, order, job)
        return job

    def advance(self, order: Order, new_status: str, comment=None) -> None:
        """Змінює статус так, як це робить програма: модель, потім БД."""
        old = order.status
        order.change_status(new_status)
        database.update_order_status(self.connection, order.id, old, new_status,
                                     comment, order.closed_at)

    def scalar(self, query: str, args=()):
        return self.connection.execute(query, args).fetchone()[0]
