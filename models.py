"""Моделі предметної області: Client, PriceItem, PrintJob, Order.

Класи відповідають діаграмі docs/class-diagram.png: ті самі атрибути,
типи й методи. У цьому модулі лише предметна логіка (правила, розрахунки,
відображення). Робота з базою даних винесена в database.py.
"""

import math
import re
from datetime import date, timedelta
from typing import List, NamedTuple, Optional

# Статуси замовлення (docs/requirements.md, BR-5) і правила переходів між ними описані
# патерном State в order_states.py. Тут вони імпортуються й повторно експортуються,
# щоб решта програми брала їх з models.
from order_states import (  # noqa: F401
    ALLOWED_TRANSITIONS, CLOSED_CODES, DELETABLE_CODES, EDITABLE_CODES, STATES,
    STATUS_CANCELLED, STATUS_DELIVERED, STATUS_FLOW, STATUS_IN_PROGRESS, STATUS_LABELS,
    STATUS_NEW, STATUS_READY, check_transition, is_transition_allowed, state_for,
)

# Категорії прайсу
CATEGORY_PAPER = "paper"
CATEGORY_FORMAT = "format"
CATEGORY_COLOR = "color"
PRICE_CATEGORIES = (CATEGORY_PAPER, CATEGORY_FORMAT, CATEGORY_COLOR)

CATEGORY_LABELS = {
    CATEGORY_PAPER: "папір",
    CATEGORY_FORMAT: "формат",
    CATEGORY_COLOR: "кольоровість",
}


# Обмеження на введені дані (docs/validation.md)
NAME_MAX_LENGTH = 100          # ім'я клієнта, назва рядка прайсу, вид продукції
EMAIL_MAX_LENGTH = 100
COMMENT_MAX_LENGTH = 200       # коментар до видачі, причина скасування
PHONE_MIN_DIGITS = 7
PHONE_MAX_DIGITS = 15
QUANTITY_MAX = 1_000_000       # найбільший тираж однієї позиції
PRICE_MAX = 100_000.0          # найбільша ціна одиниці в прайсі
MAX_DEADLINE_DAYS = 730        # термін не далі ніж 2 роки від створення

_PHONE_RE = re.compile(r"\+?[0-9][0-9 ()\-]*")
_EMAIL_RE = re.compile(r"[^@\s]+@[^@\s.]+(\.[^@\s.]+)+")


def check_plain_text(value: str, label: str, max_length: int) -> None:
    """Текст без керівних символів (NUL, Esc, табуляції) і не довший за max_length."""
    if not value.isprintable():
        raise ValueError(f"{label} містить недопустимі (керівні) символи.")
    if len(value) > max_length:
        raise ValueError(f"{label} задовге (не більше {max_length} символів).")


def check_deadline_range(deadline: date, created_at: Optional[date] = None) -> None:
    """Термін не може бути надто далеким: не пізніше MAX_DEADLINE_DAYS від дати створення."""
    created_at = created_at or date.today()
    limit = created_at + timedelta(days=MAX_DEADLINE_DAYS)
    if deadline > limit:
        raise ValueError(
            f"Термін виконання не може бути пізніше {limit.isoformat()} "
            f"(не більше {MAX_DEADLINE_DAYS} днів від дати створення)."
        )


class StatusChange(NamedTuple):
    """Запис історії статусів замовлення (таблиця order_status_history).

    Це простий незмінний запис, а не повноцінний клас предметної області.
    old_status = None означає створення замовлення.
    """

    order_id: int
    old_status: Optional[str]
    new_status: str
    changed_at: str
    comment: Optional[str] = None


class Client:
    """Клієнт друкарні (таблиця clients)."""

    def __init__(self, name: str, phone: str, email: Optional[str] = None,
                 id: Optional[int] = None) -> None:
        self.id: Optional[int] = id
        self.name: str = name
        self.phone: str = phone
        self.email: Optional[str] = email

    def validate(self) -> None:
        """Ім'я та телефон обов'язкові (BR-1); телефон і email мають коректний формат."""
        if not self.name or not self.name.strip():
            raise ValueError("Ім'я клієнта не може бути порожнім.")
        check_plain_text(self.name, "Ім'я клієнта", NAME_MAX_LENGTH)
        if not self.phone or not self.phone.strip():
            raise ValueError("Телефон клієнта не може бути порожнім.")
        digits = sum(ch.isdigit() for ch in self.phone)
        if (not _PHONE_RE.fullmatch(self.phone)
                or not PHONE_MIN_DIGITS <= digits <= PHONE_MAX_DIGITS):
            raise ValueError(
                f"Телефон має містити від {PHONE_MIN_DIGITS} до {PHONE_MAX_DIGITS} цифр; "
                "дозволені також +, пробіл, дужки та дефіс (наприклад, +380 50 111 22 33)."
            )
        if self.email is not None:
            if (not self.email.isprintable() or not _EMAIL_RE.fullmatch(self.email)
                    or len(self.email) > EMAIL_MAX_LENGTH):
                raise ValueError(
                    "Email має вигляд name@domain.com (без пробілів, не довше "
                    f"{EMAIL_MAX_LENGTH} символів)."
                )

    def __str__(self) -> str:
        text = f"Клієнт #{self.id}: {self.name}, тел. {self.phone}"
        if self.email:
            text += f", {self.email}"
        return text

    def __repr__(self) -> str:
        return f"Client(id={self.id!r}, name={self.name!r}, phone={self.phone!r})"


class PriceItem:
    """Рядок прайсу: ціна одиниці паперу, формату або кольоровості (таблиця price_items)."""

    def __init__(self, category: str, name: str, unit_price: float,
                 id: Optional[int] = None) -> None:
        self.id: Optional[int] = id
        self.category: str = category
        self.name: str = name
        self.unit_price: float = unit_price

    def validate(self) -> None:
        """Допустима категорія, непорожня назва, невід'ємна ціна."""
        if self.category not in PRICE_CATEGORIES:
            raise ValueError(
                f"Невідома категорія '{self.category}'. "
                f"Допустимо: {', '.join(PRICE_CATEGORIES)}."
            )
        if not self.name or not self.name.strip():
            raise ValueError("Назва позиції прайсу не може бути порожньою.")
        check_plain_text(self.name, "Назва позиції прайсу", NAME_MAX_LENGTH)
        if (isinstance(self.unit_price, bool) or not isinstance(self.unit_price, (int, float))
                or not math.isfinite(self.unit_price)):
            raise ValueError("Ціна має бути скінченним числом.")
        if self.unit_price < 0:
            raise ValueError("Ціна не може бути від'ємною.")
        if self.unit_price > PRICE_MAX:
            raise ValueError(f"Ціна занадто велика (не більше {PRICE_MAX:.0f}).")

    def __str__(self) -> str:
        return f"{self.name}: {self.unit_price:.2f}"

    def __repr__(self) -> str:
        return (f"PriceItem(id={self.id!r}, category={self.category!r}, "
                f"name={self.name!r}, unit_price={self.unit_price!r})")


class PrintJob:
    """Позиція друку в замовленні (таблиця print_jobs)."""

    def __init__(self, order_id: Optional[int], product_type: str, quantity: int,
                 paper_id: Optional[int] = None, format_id: Optional[int] = None,
                 color_id: Optional[int] = None, unit_price: float = 0.0,
                 price: float = 0.0, id: Optional[int] = None) -> None:
        self.id: Optional[int] = id
        self.order_id: Optional[int] = order_id
        self.product_type: str = product_type
        self.paper_id: Optional[int] = paper_id
        self.format_id: Optional[int] = format_id
        self.color_id: Optional[int] = color_id
        self.quantity: int = quantity
        self.unit_price: float = unit_price
        self.price: float = price

    def validate(self) -> None:
        """Вид продукції обов'язковий; тираж - ціле число від 1 (BR-3)."""
        if not self.product_type or not self.product_type.strip():
            raise ValueError("Вкажіть вид продукції.")
        check_plain_text(self.product_type, "Вид продукції", NAME_MAX_LENGTH)
        if isinstance(self.quantity, bool) or not isinstance(self.quantity, int) \
                or self.quantity < 1:
            raise ValueError("Тираж має бути цілим числом не менше 1.")
        if self.quantity > QUANTITY_MAX:
            raise ValueError(f"Тираж занадто великий (не більше {QUANTITY_MAX}).")

    def calculate_price(self, paper: PriceItem, fmt: PriceItem, color: PriceItem) -> float:
        """Вартість = (папір + формат + кольоровість) x тираж (BR-4)."""
        if (paper.category, fmt.category, color.category) != PRICE_CATEGORIES:
            raise ValueError(
                "Параметри мають бути з категорій: папір, формат, кольоровість (у цьому порядку)."
            )
        self.validate()
        self.paper_id, self.format_id, self.color_id = paper.id, fmt.id, color.id
        self.unit_price = round(paper.unit_price + fmt.unit_price + color.unit_price, 2)
        self.price = round(self.unit_price * self.quantity, 2)
        return self.price

    def update(self, product_type: Optional[str] = None,
               quantity: Optional[int] = None) -> None:
        """Змінює вид продукції та/або тираж і перераховує вартість позиції.

        Ціна за одиницю (unit_price) не змінюється: вона зафіксована на момент
        оформлення (BR-4). Якщо нові значення некоректні, позиція лишається як була.
        """
        old_type, old_quantity, old_price = self.product_type, self.quantity, self.price
        if product_type is not None:
            self.product_type = product_type
        if quantity is not None:
            self.quantity = quantity
        try:
            self.validate()
        except ValueError:
            self.product_type, self.quantity, self.price = old_type, old_quantity, old_price
            raise
        self.product_type = self.product_type.strip()
        self.price = round(self.unit_price * self.quantity, 2)

    def describe(self) -> str:
        """Короткий опис позиції для виводу (UC6)."""
        return (f"{self.product_type}, тираж {self.quantity} шт., "
                f"{self.unit_price:.2f} за одиницю, вартість {self.price:.2f}")

    def __str__(self) -> str:
        return f"Позиція #{self.id}: {self.describe()}"

    def __repr__(self) -> str:
        return (f"PrintJob(id={self.id!r}, order_id={self.order_id!r}, "
                f"product_type={self.product_type!r}, quantity={self.quantity!r})")


class Order:
    """Замовлення клієнта (таблиця orders). Містить позиції друку (композиція)."""

    def __init__(self, client_id: int, deadline: date, created_at: Optional[date] = None,
                 status: str = STATUS_NEW, total_price: float = 0.0,
                 id: Optional[int] = None, closed_at: Optional[date] = None) -> None:
        if created_at is None:
            created_at = date.today()
        if deadline < created_at:
            raise ValueError("Термін виконання не може бути раніше дати створення.")
        self._state = state_for(status)    # поточний стан (патерн State, order_states.py)
        self.id: Optional[int] = id
        self.client_id: int = client_id
        self.created_at: date = created_at
        self.deadline: date = deadline
        self.total_price: float = total_price
        # Дата закриття: ставиться при видачі або скасуванні, до того - None.
        self.closed_at: Optional[date] = closed_at
        # Позиції зберігаються в пам'яті разом із замовленням (у БД - таблиця print_jobs).
        self.jobs: List[PrintJob] = []

    @property
    def status(self) -> str:
        """Код поточного статусу (його зберігає orders.status). Змінюється лише
        переходами: change_status, complete, cancel."""
        return self._state.code

    def can_edit(self) -> bool:
        """Позиції можна додавати лише у статусі 'нове' (BR-2)."""
        return self._state.can_edit()

    def add_job(self, job: PrintJob) -> None:
        """Додає позицію до замовлення й перераховує суму (UC3)."""
        if not self.can_edit():
            raise ValueError("Замовлення вже в роботі, додати позицію не можна.")
        job.order_id = self.id
        self.jobs.append(job)
        self.recalc_total()

    def remove_job(self, job_id: int) -> PrintJob:
        """Прибирає позицію із замовлення (лише у статусі 'нове') і перераховує суму.
        Повертає видалену позицію."""
        if not self.can_edit():
            raise ValueError("Замовлення вже в роботі, змінювати позиції не можна.")
        for job in self.jobs:
            if job.id == job_id:
                self.jobs.remove(job)
                self.recalc_total()
                return job
        raise ValueError(f"Позицію {job_id} не знайдено в замовленні #{self.id}.")

    def change_deadline(self, new_deadline: date) -> None:
        """Змінює термін виконання. Закрите (видане чи скасоване) замовлення
        змінювати не можна; термін не може бути раніше дати створення (BR-5)."""
        if self._state.is_closed():
            raise ValueError(
                f"Замовлення зі статусом '{self._state.label}' змінювати не можна."
            )
        if new_deadline < self.created_at:
            raise ValueError("Термін виконання не може бути раніше дати створення.")
        check_deadline_range(new_deadline, self.created_at)
        self.deadline = new_deadline

    def can_delete(self) -> bool:
        """Видалити можна лише нове або скасоване замовлення. Замовлення в роботі
        та виконані лишаються в обліку (історія, виручка)."""
        return self._state.can_delete()

    def recalc_total(self) -> float:
        """Сума цін усіх позицій (UC4, BR-4)."""
        self.total_price = round(sum(job.price for job in self.jobs), 2)
        return self.total_price

    def change_status(self, new_status: str) -> None:
        """Єдина точка зміни статусу: передає перехід поточному стану, який перевіряє
        таблицю переходів і умови (у друк - лише з позиціями (BR-2), видача - лише
        при збігу суми (BR-4))."""
        self._state.transition_to(self, new_status)

    def allowed_next(self) -> tuple:
        """Статуси, у які замовлення може перейти з поточного."""
        return self._state.allowed_next()

    def _enter_state(self, state) -> None:
        """Викликається станом після успішної перевірки переходу. Для кінцевих
        станів (видане, скасоване) ставить дату закриття."""
        self._state = state
        if state.is_closed():
            self.closed_at = date.today()

    def _check_ready_for_production(self) -> None:
        """Умови запуску замовлення в друк (BR-2, BR-4, BR-5)."""
        if not self.jobs:
            raise ValueError("Не можна передати в друк замовлення без позицій.")
        if self.deadline < date.today():
            raise ValueError(
                f"Термін виконання ({self.deadline.isoformat()}) уже минув. "
                "Змініть термін (розділ «Керування даними») і спробуйте знову."
            )
        self._check_total_matches_jobs()

    def _check_total_matches_jobs(self) -> None:
        """Вартість замовлення має дорівнювати сумі вартостей позицій (BR-4)."""
        jobs_sum = round(sum(job.price for job in self.jobs), 2)
        if abs(jobs_sum - self.total_price) > 0.005:
            raise ValueError(
                f"Сума замовлення ({self.total_price:.2f}) не збігається "
                f"із сумою позицій ({jobs_sum:.2f})."
            )

    def is_closed(self) -> bool:
        """Замовлення закрите: видане клієнту або скасоване. Далі воно не змінюється."""
        return self._state.is_closed()

    def complete(self) -> None:
        """Завершення процесу: видача готового замовлення клієнту (BR-5).
        Правила (повторна видача, видача скасованого чи неготового замовлення
        відхиляються) визначає поточний стан."""
        self._state.deliver(self)

    def cancel(self) -> None:
        """Скасування за бізнес-правилом BR-5: лише замовлення зі статусом 'нове'.
        Після початку друку, а також повторно скасувати не можна (визначає стан)."""
        self._state.cancel(self)

    def __str__(self) -> str:
        return (f"Замовлення #{self.id}: клієнт #{self.client_id}, "
                f"створено {self.created_at.isoformat()}, "
                f"термін {self.deadline.isoformat()}, "
                f"статус '{self._state.label}', "
                f"позицій {len(self.jobs)}, вартість {self.total_price:.2f}"
                + (f", закрито {self.closed_at.isoformat()}" if self.closed_at else ""))

    def __repr__(self) -> str:
        return (f"Order(id={self.id!r}, client_id={self.client_id!r}, "
                f"status={self.status!r}, total_price={self.total_price!r})")
