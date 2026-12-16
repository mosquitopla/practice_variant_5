"""Тести бізнес-правил BR-1…BR-5 і переходів статусів (models.py, order_states.py)."""
import unittest

import helpers  # noqa: F401
from helpers import TODAY, days
from models import (ALLOWED_TRANSITIONS, CATEGORY_COLOR, CATEGORY_FORMAT, CATEGORY_PAPER,
                    STATES, STATUS_CANCELLED, STATUS_DELIVERED, STATUS_IN_PROGRESS,
                    STATUS_NEW, STATUS_READY, Order, PriceItem, PrintJob,
                    is_transition_allowed)

PAPER = PriceItem(CATEGORY_PAPER, "Офсетний", 2.00, id=1)
FMT = PriceItem(CATEGORY_FORMAT, "A6", 0.70, id=3)
COLOR = PriceItem(CATEGORY_COLOR, "4+0", 3.00, id=7)


def order_with_job(status=STATUS_NEW) -> Order:
    order = Order(1, days(10), created_at=TODAY, id=1)
    job = PrintJob(None, "флаєри", 500, id=1)
    job.calculate_price(PAPER, FMT, COLOR)
    order.add_job(job)
    if status != STATUS_NEW:
        order._state = STATES[status]       # встановлюємо стан напряму для підготовки тесту
    return order


class StatusFlowTests(unittest.TestCase):
    def test_full_cycle_new_to_delivered_sets_closed_at(self):
        order = order_with_job()
        order.change_status(STATUS_IN_PROGRESS)
        order.change_status(STATUS_READY)
        order.complete()
        self.assertEqual(order.status, STATUS_DELIVERED)
        self.assertTrue(order.is_closed())
        self.assertIsNotNone(order.closed_at)

    def test_print_requires_at_least_one_job(self):            # BR-2
        order = Order(1, days(10), created_at=TODAY, id=1)
        with self.assertRaisesRegex(ValueError, "без позицій"):
            order.change_status(STATUS_IN_PROGRESS)
        self.assertEqual(order.status, STATUS_NEW)

    def test_jobs_cannot_be_added_after_print_started(self):   # BR-5
        order = order_with_job(STATUS_IN_PROGRESS)
        job = PrintJob(None, "візитки", 10)
        job.calculate_price(PAPER, FMT, COLOR)
        with self.assertRaisesRegex(ValueError, "додати позицію не можна"):
            order.add_job(job)
        self.assertEqual(len(order.jobs), 1)

    def test_cancel_only_from_new(self):                       # BR-5
        order = order_with_job()
        order.cancel()
        self.assertEqual(order.status, STATUS_CANCELLED)
        self.assertIsNotNone(order.closed_at)
        in_print = order_with_job(STATUS_IN_PROGRESS)
        with self.assertRaisesRegex(ValueError, "Скасувати можна лише"):
            in_print.cancel()
        self.assertEqual(in_print.status, STATUS_IN_PROGRESS)

    def test_deliver_only_from_ready_and_only_once(self):      # BR-5
        with self.assertRaisesRegex(ValueError, "Видати можна лише готове"):
            order_with_job(STATUS_IN_PROGRESS).complete()
        delivered = order_with_job(STATUS_READY)
        delivered.complete()
        with self.assertRaisesRegex(ValueError, "вже видане"):
            delivered.complete()

    def test_skipping_a_stage_is_rejected(self):
        order = order_with_job()
        with self.assertRaisesRegex(ValueError, "заборонений. Дозволено: 'у друці', 'скасоване'"):
            order.change_status(STATUS_READY)

    def test_deadline_not_before_creation_date(self):
        with self.assertRaisesRegex(ValueError, "раніше дати створення"):
            Order(1, days(-1), created_at=TODAY)


class TransitionTableTests(unittest.TestCase):
    def test_exactly_four_of_25_transitions_are_allowed(self):
        codes = list(STATES)
        allowed = {(a, b) for a in codes for b in codes if is_transition_allowed(a, b)}
        self.assertEqual(len(codes) ** 2, 25)
        self.assertEqual(allowed, {
            (STATUS_NEW, STATUS_IN_PROGRESS), (STATUS_NEW, STATUS_CANCELLED),
            (STATUS_IN_PROGRESS, STATUS_READY), (STATUS_READY, STATUS_DELIVERED)})
        self.assertEqual(sum(len(v) for v in ALLOWED_TRANSITIONS.values()), 4)


if __name__ == "__main__":
    unittest.main()
