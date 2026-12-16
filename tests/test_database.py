"""Тести SQLite (database.py). Кожен тест працює з окремою тестовою базою
у тимчасовій папці; основна база програми не використовується."""
import sqlite3
import unittest

import helpers  # noqa: F401
from helpers import DatabaseTestCase, TODAY, days
import database
from models import ALLOWED_TRANSITIONS, STATES, Client, Order, PrintJob


class SaveAndReadTests(DatabaseTestCase):
    def test_insert_client_generates_id_and_select_returns_same_data(self):
        client = self.make_client(email="olena@example.com")
        self.assertEqual(client.id, 1)
        saved = database.get_client(self.connection, 1)
        self.assertEqual((saved.name, saved.phone, saved.email),
                         ("Олена Коваль", "+380501112233", "olena@example.com"))

    def test_order_with_job_saved_with_total_and_history(self):
        client = self.make_client()
        order = self.make_order(client.id)
        self.make_job(order)
        saved = database.get_order(self.connection, order.id)
        self.assertEqual((saved.status, saved.total_price, len(saved.jobs)), ("new", 2850.00, 1))
        job = saved.jobs[0]
        self.assertEqual((job.quantity, job.unit_price, job.price), (500, 5.70, 2850.00))
        history = database.get_status_history(self.connection, order.id)
        self.assertEqual([(h.old_status, h.new_status) for h in history], [(None, "new")])

    def test_data_survives_reopening_the_database_file(self):
        client = self.make_client()
        order = self.make_order(client.id)
        self.make_job(order)
        prices_before = self.scalar("SELECT COUNT(*) FROM price_items")
        self.connection.close()
        reopened = database.setup_database(self.db_path)
        self.addCleanup(reopened.close)
        self.assertEqual(len(database.get_clients(reopened)), 1)
        self.assertEqual(database.get_order(reopened, order.id).total_price, 2850.00)
        self.assertEqual(reopened.execute("SELECT COUNT(*) FROM price_items").fetchone()[0],
                         prices_before)       # прайс не задвоюється
        self.connection = reopened

    def test_database_has_five_related_tables(self):
        tables = {row[0] for row in self.connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        self.assertEqual(tables, {"clients", "orders", "print_jobs", "price_items",
                                  "order_status_history"})


class ConstraintTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.client = self.make_client()
        self.order = self.make_order(self.client.id)

    def test_duplicate_phone_rejected_and_nothing_saved(self):
        with self.assertRaisesRegex(ValueError, "уже існує"):
            database.insert_client(self.connection, Client("Інший", "+380501112233"))
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM clients"), 1)

    def test_foreign_key_rejects_order_for_missing_client(self):
        with self.assertRaisesRegex(ValueError, "FOREIGN KEY"):
            database.insert_order(self.connection, Order(999, days(5), created_at=TODAY))
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM orders"), 1)

    def test_check_constraints_reject_direct_bad_inserts(self):
        bad_inserts = [
            ("quantity >= 1", "INSERT INTO print_jobs (order_id, product_type, paper_id, format_id, "
             "color_id, quantity, unit_price, price) VALUES (1, 'x', 1, 3, 7, 0, 1, 0)"),
            ("unit_price >= 0", "INSERT INTO price_items (category, name, unit_price) "
             "VALUES ('paper', 'Тест', -1)"),
            ("deadline >= created_at", "INSERT INTO orders (client_id, created_at, deadline, "
             "status, total_price) VALUES (1, '2026-12-15', '2026-12-14', 'new', 0)"),
        ]
        for fragment, query in bad_inserts:
            with self.subTest(check=fragment):
                with self.assertRaisesRegex(sqlite3.IntegrityError, "CHECK constraint failed"):
                    self.connection.execute(query)

    def test_trigger_blocks_direct_illegal_status_update(self):
        with self.assertRaisesRegex(sqlite3.IntegrityError, "Недозволений перехід"):
            self.connection.execute("UPDATE orders SET status = 'delivered' WHERE id = 1")
        self.assertEqual(self.scalar("SELECT status FROM orders WHERE id = 1"), "new")

    def test_client_with_orders_cannot_be_deleted(self):
        with self.assertRaisesRegex(ValueError, "є замовлення"):
            database.delete_client(self.connection, self.client.id)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM clients"), 1)

    def test_deleting_order_removes_its_jobs_only_when_allowed(self):
        self.make_job(self.order)
        second = self.make_order(self.client.id)
        self.make_job(second)
        self.advance(self.order, "in_progress")
        with self.assertRaisesRegex(ValueError, "видалити не можна"):
            database.delete_order(self.connection, self.order.id)
        database.delete_order(self.connection, second.id)       # нове: дозволено
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM orders"), 1)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM print_jobs"), 1)


class TransactionTests(DatabaseTestCase):
    def test_failed_job_insert_rolls_back_order_total(self):
        client = self.make_client()
        order = self.make_order(client.id)
        bad = PrintJob(order.id, "x", 5, paper_id=99, format_id=3, color_id=7,
                       unit_price=1.0, price=5.0)
        order.add_job(bad)
        with self.assertRaisesRegex(ValueError, "FOREIGN KEY"):
            database.insert_print_job(self.connection, order, bad)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM print_jobs"), 0)
        self.assertEqual(self.scalar("SELECT total_price FROM orders"), 0.0)

    def test_status_change_and_history_saved_together(self):
        client = self.make_client()
        order = self.make_order(client.id)
        self.make_job(order)
        self.advance(order, "in_progress")
        self.advance(order, "ready")
        order.complete()
        database.update_order_status(self.connection, order.id, "ready", "delivered",
                                     "Видано особисто", order.closed_at)
        row = self.connection.execute("SELECT status, closed_at FROM orders").fetchone()
        self.assertEqual((row["status"], row["closed_at"]), ("delivered", order.closed_at.isoformat()))
        history = database.get_status_history(self.connection, order.id)
        self.assertEqual([(h.old_status, h.new_status) for h in history],
                         [(None, "new"), ("new", "in_progress"),
                          ("in_progress", "ready"), ("ready", "delivered")])

    def test_stale_status_is_rejected(self):
        client = self.make_client()
        order = self.make_order(client.id)
        self.make_job(order)
        self.advance(order, "in_progress")
        with self.assertRaises(ValueError):                    # статус у БД уже не 'new'
            database.update_order_status(self.connection, order.id, "new", "cancelled", None, TODAY)
        self.assertEqual(self.scalar("SELECT status FROM orders"), "in_progress")


class TransitionMatrixTests(DatabaseTestCase):
    def test_database_function_and_trigger_agree_with_model_on_all_25_pairs(self):
        trigger_sql = self.scalar("SELECT sql FROM sqlite_master WHERE name = "
                                  "'trg_orders_status_transition'")
        client = self.make_client()
        for source in STATES:
            for target in STATES:
                with self.subTest(pair=f"{source}->{target}"):
                    expected = target in ALLOWED_TRANSITIONS[source]
                    order = self.make_order(client.id)
                    self.connection.execute("DROP TRIGGER trg_orders_status_transition")
                    self.connection.execute("UPDATE orders SET status = ? WHERE id = ?",
                                            (source, order.id))
                    try:
                        database.update_order_status(
                            self.connection, order.id, source, target, None,
                            TODAY if target in ("delivered", "cancelled") else None)
                        by_function = True
                    except ValueError:
                        by_function = False
                    self.connection.execute("UPDATE orders SET status = ? WHERE id = ?",
                                            (source, order.id))
                    self.connection.execute(trigger_sql)
                    try:
                        self.connection.execute("UPDATE orders SET status = ? WHERE id = ?",
                                                (target, order.id))
                        by_trigger = source != target
                    except sqlite3.IntegrityError:
                        by_trigger = False
                    self.assertEqual(by_function, expected)
                    self.assertEqual(by_trigger, expected)
                    self.connection.execute("DELETE FROM orders WHERE id = ?", (order.id,))


class SearchTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        for index, name in enumerate(("Іван Іваненко", "Марія Петренко", "Андрій Іванов",
                                      "Тарас Шевченко", "Єва Ґрунт"), start=1):
            self.make_client(name, f"05010000{index:02d}")

    def test_search_is_case_insensitive_for_cyrillic(self):
        found = database.search_clients(self.connection, "ІВАН")
        self.assertEqual([c.name for c in found], ["Іван Іваненко", "Андрій Іванов"])
        self.assertEqual(database.search_clients(self.connection, "zzz"), [])

    def test_sort_by_name_follows_ukrainian_alphabet(self):
        names = [c.name for c in database.search_clients(self.connection, sort="name")]
        self.assertEqual(names, ["Андрій Іванов", "Єва Ґрунт", "Іван Іваненко",
                                 "Марія Петренко", "Тарас Шевченко"])

    def test_unknown_sort_column_is_rejected_not_injected(self):
        with self.assertRaises(ValueError):
            database.search_clients(self.connection, sort="id; DROP TABLE clients")
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM clients"), 5)

    def test_sql_text_in_name_is_stored_as_plain_text(self):
        evil = "x'); DROP TABLE clients;--"
        self.make_client(evil, "0509999999")
        self.assertEqual(database.search_clients(self.connection, "drop table")[0].name, evil)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM clients"), 6)


if __name__ == "__main__":
    unittest.main()
