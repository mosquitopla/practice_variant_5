"""Тести класів предметної області (models.py): без бази даних."""
import unittest

import helpers  # noqa: F401  (налаштовує шлях імпорту)
from helpers import TODAY, days
from models import (CATEGORY_COLOR, CATEGORY_FORMAT, CATEGORY_PAPER, STATUS_NEW, Client,
                    Order, PriceItem, PrintJob)

PAPER = PriceItem(CATEGORY_PAPER, "Офсетний 80 г/м2", 2.00, id=1)
FORMAT_A6 = PriceItem(CATEGORY_FORMAT, "A6", 0.70, id=3)
COLOR_4_0 = PriceItem(CATEGORY_COLOR, "Кольоровий 4+0", 3.00, id=7)


class ClientTests(unittest.TestCase):
    def test_client_attributes_and_str(self):
        client = Client("Олена Коваль", "+380501112233", "olena@example.com", id=1)
        client.validate()
        self.assertEqual((client.id, client.name, client.phone, client.email),
                         (1, "Олена Коваль", "+380501112233", "olena@example.com"))
        self.assertEqual(str(client),
                         "Клієнт #1: Олена Коваль, тел. +380501112233, olena@example.com")

    def test_client_without_email_is_valid(self):
        Client("Іван", "0501234567").validate()


class PrintJobTests(unittest.TestCase):
    def test_price_is_sum_of_parameters_times_quantity(self):
        job = PrintJob(1, "флаєри", 500)
        price = job.calculate_price(PAPER, FORMAT_A6, COLOR_4_0)
        self.assertEqual(job.unit_price, 5.70)          # 2.00 + 0.70 + 3.00
        self.assertEqual(price, 2850.00)                # 5.70 x 500
        self.assertEqual((job.paper_id, job.format_id, job.color_id), (1, 3, 7))

    def test_price_rounds_to_kopecks(self):
        job = PrintJob(1, "візитки", 3)
        paper = PriceItem(CATEGORY_PAPER, "P", 0.333, id=1)
        job.calculate_price(paper, FORMAT_A6, COLOR_4_0)
        self.assertEqual(job.unit_price, 4.03)
        self.assertEqual(job.price, 12.09)


class OrderTests(unittest.TestCase):
    def make_order(self):
        return Order(1, days(10), created_at=TODAY, id=1)

    def test_new_order_defaults(self):
        order = self.make_order()
        self.assertEqual(order.status, STATUS_NEW)
        self.assertEqual(order.total_price, 0.0)
        self.assertIsNone(order.closed_at)
        self.assertEqual(order.jobs, [])

    def test_total_is_sum_of_jobs_and_recalculated_on_removal(self):
        order = self.make_order()
        first = PrintJob(None, "флаєри", 500, id=11)
        first.calculate_price(PAPER, FORMAT_A6, COLOR_4_0)     # 2850.00
        second = PrintJob(None, "візитки", 100, id=12)
        second.calculate_price(PAPER, FORMAT_A6, COLOR_4_0)    # 570.00
        order.add_job(first)
        order.add_job(second)
        self.assertEqual(order.total_price, 3420.00)
        order.remove_job(12)
        self.assertEqual(order.total_price, 2850.00)

    def test_order_str_mentions_id_and_status(self):
        text = str(self.make_order())
        self.assertIn("#1", text)
        self.assertIn("нове", text)


if __name__ == "__main__":
    unittest.main()
