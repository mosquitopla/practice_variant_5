"""Тести діалогів services.py на тестовій базі: звіт, розрахунок вартості та
повідомлення про заборонені дії. Ввід підміняється, вивід перехоплюється."""
import contextlib
import io
import unittest
from unittest import mock

import helpers  # noqa: F401
from helpers import DatabaseTestCase
import database
import services


def run_dialog(function, connection, lines):
    feed = iter(lines)

    def fake_input(prompt=""):
        try:
            return next(feed)
        except StopIteration:
            raise EOFError from None

    buffer = io.StringIO()
    with mock.patch("builtins.input", fake_input), contextlib.redirect_stdout(buffer):
        function(connection)
    return buffer.getvalue()


class ReportTests(DatabaseTestCase):
    def build_orders(self):
        client = self.make_client()
        delivered = self.make_order(client.id)            # 2850.00, видане
        self.make_job(delivered)
        for status in ("in_progress", "ready"):
            self.advance(delivered, status)
        delivered.complete()
        database.update_order_status(self.connection, delivered.id, "ready", "delivered",
                                     None, delivered.closed_at)
        cancelled = self.make_order(client.id)            # 570.00, скасоване: не у виручці
        self.make_job(cancelled, quantity=100)
        cancelled.cancel()
        database.update_order_status(self.connection, cancelled.id, "new", "cancelled",
                                     "Причина: тест", cancelled.closed_at)
        pending = self.make_order(client.id)              # 285.00, нове: не у виручці
        self.make_job(pending, quantity=50)

    def test_report_counts_orders_by_status_and_sums_only_delivered(self):
        self.build_orders()
        report = database.get_report(self.connection)
        self.assertEqual(report["counts"], {"new": 1, "in_progress": 0, "ready": 0,
                                            "delivered": 1, "cancelled": 1})
        self.assertEqual(report["total"], 3)
        self.assertEqual(report["revenue"], 2850.00)

    def test_report_on_empty_database_is_zero(self):
        report = database.get_report(self.connection)
        self.assertEqual((report["total"], report["revenue"]), (0, 0))
        self.assertEqual(set(report["counts"].values()), {0})

    def test_report_dialog_prints_revenue(self):
        self.build_orders()
        output = run_dialog(services.show_report, self.connection, [])
        self.assertIn("Усього замовлень: 3", output)
        self.assertIn("Виручка (видані замовлення): 2850.00", output)


class CostCalculationTests(DatabaseTestCase):
    def test_cost_shows_each_job_and_total(self):
        client = self.make_client()
        order = self.make_order(client.id)
        self.make_job(order)                               # 2850.00
        self.make_job(order, quantity=100, product="візитки")   # 570.00
        output = run_dialog(services.calculate_cost, self.connection, [str(order.id)])
        self.assertIn("5.70 за одиницю x 500 шт. = 2850.00", output)
        self.assertIn("5.70 за одиницю x 100 шт. = 570.00", output)
        self.assertIn("Разом по замовленню: 3420.00", output)
        self.assertNotIn("Увага", output)

    def test_order_without_jobs_gets_message(self):
        order = self.make_order(self.make_client().id)
        output = run_dialog(services.calculate_cost, self.connection, [str(order.id)])
        self.assertIn("ще немає позицій", output)

    def test_unknown_order_id_gets_message(self):
        self.make_order(self.make_client().id)
        output = run_dialog(services.calculate_cost, self.connection, ["999"])
        self.assertIn("замовлення з номером 999 не знайдено", output)


class MessageTests(DatabaseTestCase):
    def test_forbidden_deletions_use_consistent_capitalised_messages(self):
        client = self.make_client()
        order = self.make_order(client.id)
        self.make_job(order)
        output = run_dialog(services.delete_client, self.connection, [str(client.id)])
        self.assertIn("Помилка: Клієнта видалити не можна: у нього є замовлення (1).", output)
        self.advance(order, "in_progress")
        output = run_dialog(services.delete_order, self.connection, [str(order.id)])
        self.assertIn("Помилка: Замовлення зі статусом 'у друці' видалити не можна", output)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM orders"), 1)


if __name__ == "__main__":
    unittest.main()
