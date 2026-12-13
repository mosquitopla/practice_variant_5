"""Моделі предметної області: Client, Order, PrintJob, PriceItem.

Класи відповідають діаграмі docs/class-diagram.png. Робота з базою даних
буде додана на наступних етапах, тут описані лише дані та поведінка об'єктів.
"""

from dataclasses import dataclass, field
from datetime import date
from typing import List, Optional

# Статуси замовлення (див. docs/requirements.md, BR-5)
STATUS_NEW = "new"
STATUS_IN_PROGRESS = "in_progress"
STATUS_READY = "ready"
STATUS_DELIVERED = "delivered"
STATUS_CANCELLED = "cancelled"

# Допустимий ланцюжок переходів: нове -> у друці -> готове -> видане
STATUS_FLOW = [STATUS_NEW, STATUS_IN_PROGRESS, STATUS_READY, STATUS_DELIVERED]

STATUS_LABELS = {
    STATUS_NEW: "нове",
    STATUS_IN_PROGRESS: "у друці",
    STATUS_READY: "готове",
    STATUS_DELIVERED: "видане",
    STATUS_CANCELLED: "скасоване",
}

# Категорії прайсу
PRICE_CATEGORIES = ("paper", "format", "color")


@dataclass
class Client:
    """Клієнт друкарні."""

    name: str
    phone: str
    email: Optional[str] = None
    id: Optional[int] = None

    def validate(self) -> None:
        """Ім'я та телефон обов'язкові (BR-1)."""
        if not self.name or not self.name.strip():
            raise ValueError("Ім'я клієнта не може бути порожнім.")
        if not self.phone or not self.phone.strip():
            raise ValueError("Телефон клієнта не може бути порожнім.")

    def __str__(self) -> str:
        text = f"#{self.id} {self.name}, тел. {self.phone}"
        if self.email:
            text += f", {self.email}"
        return text


@dataclass
class PriceItem:
    """Рядок прайсу: ціна одиниці паперу, формату або кольоровості."""

    category: str
    name: str
    unit_price: float
    id: Optional[int] = None

    def validate(self) -> None:
        if self.category not in PRICE_CATEGORIES:
            raise ValueError(
                f"Невідома категорія '{self.category}'. Допустимо: {', '.join(PRICE_CATEGORIES)}."
            )
        if not self.name or not self.name.strip():
            raise ValueError("Назва позиції прайсу не може бути порожньою.")
        if self.unit_price < 0:
            raise ValueError("Ціна не може бути від'ємною.")

    def __str__(self) -> str:
        return f"{self.name}: {self.unit_price:.2f}"


@dataclass
class PrintJob:
    """Позиція друку в замовленні (флаєри, візитки тощо)."""

    order_id: Optional[int]
    product_type: str
    quantity: int
    paper_id: Optional[int] = None
    format_id: Optional[int] = None
    color_id: Optional[int] = None
    unit_price: float = 0.0
    price: float = 0.0
    id: Optional[int] = None

    def validate(self) -> None:
        """Тираж — ціле число від 1 (BR-3)."""
        if not self.product_type or not self.product_type.strip():
            raise ValueError("Вкажіть вид продукції.")
        if not isinstance(self.quantity, int) or self.quantity < 1:
            raise ValueError("Тираж має бути цілим числом не менше 1.")

    def calculate_price(self, paper: PriceItem, fmt: PriceItem, color: PriceItem) -> float:
        """(папір + формат + кольоровість) x тираж (BR-4)."""
        if (paper.category, fmt.category, color.category) != PRICE_CATEGORIES:
            raise ValueError("Параметри мають бути з категорій: папір, формат, кольоровість.")
        self.validate()
        self.paper_id, self.format_id, self.color_id = paper.id, fmt.id, color.id
        self.unit_price = round(paper.unit_price + fmt.unit_price + color.unit_price, 2)
        self.price = round(self.unit_price * self.quantity, 2)
        return self.price

    def describe(self) -> str:
        return f"{self.product_type}, тираж {self.quantity}, вартість {self.price:.2f}"


@dataclass
class Order:
    """Замовлення клієнта. Складається з позицій друку (композиція)."""

    client_id: int
    deadline: date
    created_at: date = field(default_factory=date.today)
    status: str = STATUS_NEW
    total_price: float = 0.0
    id: Optional[int] = None
    # Позиції зберігаються в пам'яті разом із замовленням; у БД це таблиця print_jobs.
    jobs: List[PrintJob] = field(default_factory=list, repr=False)

    def __post_init__(self) -> None:
        if self.deadline < self.created_at:
            raise ValueError("Термін виконання не може бути раніше дати створення.")

    def can_edit(self) -> bool:
        """Позиції можна змінювати лише у статусі 'нове' (BR-2)."""
        return self.status == STATUS_NEW

    def add_job(self, job: PrintJob) -> None:
        if not self.can_edit():
            raise ValueError("Замовлення вже в роботі, додати позицію не можна.")
        job.order_id = self.id
        self.jobs.append(job)
        self.recalc_total()

    def recalc_total(self) -> float:
        self.total_price = round(sum(job.price for job in self.jobs), 2)
        return self.total_price

    def change_status(self, new_status: str) -> None:
        """Статуси змінюються послідовно (BR-5); у друк - лише з позиціями (BR-2)."""
        if new_status not in STATUS_FLOW:
            raise ValueError(f"Невідомий статус '{new_status}'.")
        if self.status not in STATUS_FLOW:
            raise ValueError(f"Зі статусу '{STATUS_LABELS[self.status]}' змінити статус не можна.")
        expected_index = STATUS_FLOW.index(self.status) + 1
        if expected_index >= len(STATUS_FLOW) or STATUS_FLOW[expected_index] != new_status:
            allowed = STATUS_FLOW[expected_index] if expected_index < len(STATUS_FLOW) else None
            if allowed is None:
                raise ValueError("Замовлення вже видане, далі змінювати статус не можна.")
            raise ValueError(
                f"Не можна перейти зі '{STATUS_LABELS[self.status]}' у '{STATUS_LABELS[new_status]}'. "
                f"Допустимий наступний статус: '{STATUS_LABELS[allowed]}'."
            )
        if new_status == STATUS_IN_PROGRESS and not self.jobs:
            raise ValueError("Не можна передати в друк замовлення без позицій.")
        self.status = new_status

    def cancel(self) -> None:
        """Скасувати можна лише нове замовлення (BR-5)."""
        if self.status != STATUS_NEW:
            raise ValueError("Скасувати можна лише замовлення зі статусом 'нове'.")
        self.status = STATUS_CANCELLED
