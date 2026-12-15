"""Патерн State для замовлення: поведінка залежить від поточного статусу.

Кожен статус замовлення (нове, у друці, готове, видане, скасоване) - окремий клас
із власними правилами: що можна робити, куди можна перейти й що відповісти, якщо дія
недозволена. Клас Order (контекст) не перевіряє статус умовами `if status == ...`, а
передає виклик поточному об'єкту-стану. Опис і діаграма: docs/design-pattern.md.

Модуль не залежить від models.py: стани працюють із замовленням лише через його
методи (_check_ready_for_production, _check_total_matches_jobs, _enter_state).
"""

from typing import Dict, Tuple

# Коди статусів (зберігаються в orders.status у SQLite)
STATUS_NEW = "new"
STATUS_IN_PROGRESS = "in_progress"
STATUS_READY = "ready"
STATUS_DELIVERED = "delivered"
STATUS_CANCELLED = "cancelled"

# Основний ланцюжок виконання: нове -> у друці -> готове -> видане
STATUS_FLOW = [STATUS_NEW, STATUS_IN_PROGRESS, STATUS_READY, STATUS_DELIVERED]


class OrderState:
    """Базовий стан. Значення за замовчуванням описують «найобмеженіший» стан:
    нічого не можна, усі дії відхиляються. Конкретні стани перевизначають лише те,
    що в них дозволено."""

    code: str = ""
    label: str = ""
    next_codes: Tuple[str, ...] = ()      # дозволені переходи (стрілки діаграми станів)

    # ---- запити: що можна робити в цьому стані ----

    def can_edit(self) -> bool:
        """Чи можна додавати, змінювати й прибирати позиції (BR-2)."""
        return False

    def can_delete(self) -> bool:
        """Чи можна видалити замовлення (історія й виручка не видаляються)."""
        return False

    def is_closed(self) -> bool:
        """Кінцевий стан: далі замовлення не змінюється."""
        return False

    def allowed_next(self) -> Tuple[str, ...]:
        return self.next_codes

    # ---- дії: за замовчуванням недозволені ----

    def deliver(self, order) -> None:
        """Видача клієнту."""
        raise ValueError(
            f"Видати можна лише готове замовлення. Зараз статус: '{self.label}'."
        )

    def cancel(self, order) -> None:
        """Скасування (BR-5)."""
        raise ValueError(
            f"Скасувати можна лише замовлення зі статусом 'нове'. "
            f"Зараз статус: '{self.label}' (друк уже розпочато)."
        )

    # ---- перехід ----

    def guard(self, order, new_code: str) -> None:
        """Додаткові умови переходу в new_code (бізнес-правила); за замовчуванням немає."""

    def transition_to(self, order, new_code: str) -> None:
        """Перехід у стан new_code: перевірка таблиці переходів, потім умов guard,
        потім зміна стану замовлення. Недозволений перехід кидає ValueError."""
        check_transition(self.code, new_code)
        self.guard(order, new_code)
        order._enter_state(STATES[new_code])

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self.code!r}>"


class NewState(OrderState):
    code, label = STATUS_NEW, "нове"
    next_codes = (STATUS_IN_PROGRESS, STATUS_CANCELLED)

    def can_edit(self) -> bool:
        return True

    def can_delete(self) -> bool:
        return True

    def guard(self, order, new_code: str) -> None:
        if new_code == STATUS_IN_PROGRESS:
            order._check_ready_for_production()      # BR-2, BR-4, термін

    def cancel(self, order) -> None:
        self.transition_to(order, STATUS_CANCELLED)


class InProgressState(OrderState):
    code, label = STATUS_IN_PROGRESS, "у друці"
    next_codes = (STATUS_READY,)


class ReadyState(OrderState):
    code, label = STATUS_READY, "готове"
    next_codes = (STATUS_DELIVERED,)

    def guard(self, order, new_code: str) -> None:
        if new_code == STATUS_DELIVERED:
            order._check_total_matches_jobs()        # BR-4

    def deliver(self, order) -> None:
        self.transition_to(order, STATUS_DELIVERED)


class DeliveredState(OrderState):
    code, label = STATUS_DELIVERED, "видане"

    def is_closed(self) -> bool:
        return True

    def deliver(self, order) -> None:
        raise ValueError("Замовлення вже видане, повторно завершити його не можна.")

    def cancel(self, order) -> None:
        raise ValueError("Замовлення вже видане, скасувати його не можна.")


class CancelledState(OrderState):
    code, label = STATUS_CANCELLED, "скасоване"

    def can_delete(self) -> bool:
        return True

    def is_closed(self) -> bool:
        return True

    def deliver(self, order) -> None:
        raise ValueError("Замовлення скасоване, видати його не можна.")

    def cancel(self, order) -> None:
        raise ValueError("Замовлення вже скасоване, повторно скасувати його не можна.")


# Стани не мають власних даних, тому кожен існує в одному екземплярі й
# використовується всіма замовленнями (легковаговик).
STATES: Dict[str, OrderState] = {
    state.code: state
    for state in (NewState(), InProgressState(), ReadyState(),
                  DeliveredState(), CancelledState())
}

STATUS_LABELS = {code: state.label for code, state in STATES.items()}

# Таблиця переходів будується зі станів, а не пишеться вдруге вручну.
# Тригер у SQLite (database.SCHEMA) повторює її мовою SQL.
ALLOWED_TRANSITIONS = {code: state.next_codes for code, state in STATES.items()}


def codes_where(predicate) -> Tuple[str, ...]:
    """Коди статусів, стани яких задовольняють умову (наприклад, can_delete)."""
    return tuple(code for code, state in STATES.items() if predicate(state))


# Групи статусів для SQL-запитів. Вони виводяться зі станів, тому правила
# («що можна видаляти», «що закрите») записані лише в одному місці.
EDITABLE_CODES = codes_where(lambda state: state.can_edit())
DELETABLE_CODES = codes_where(lambda state: state.can_delete())
CLOSED_CODES = codes_where(lambda state: state.is_closed())


def state_for(code: str) -> OrderState:
    """Об'єкт-стан за кодом статусу. Невідомий код дає ValueError."""
    try:
        return STATES[code]
    except (KeyError, TypeError):
        raise ValueError(f"Невідомий статус '{code}'.") from None


def is_transition_allowed(old_status: str, new_status: str) -> bool:
    """True, якщо перехід old_status -> new_status дозволений."""
    state = STATES.get(old_status)
    return state is not None and new_status in state.next_codes


def check_transition(old_status: str, new_status: str) -> None:
    """Кидає ValueError з поясненням, якщо перехід недозволений."""
    old, new = state_for(old_status), state_for(new_status)
    if old is new:
        raise ValueError(f"Замовлення вже має статус '{old.label}'.")
    if new.code in old.next_codes:
        return
    if not old.next_codes:
        raise ValueError(
            f"Статус '{old.label}' кінцевий: перехід у '{new.label}' заборонений."
        )
    allowed = ", ".join(f"'{STATES[code].label}'" for code in old.next_codes)
    raise ValueError(
        f"Перехід зі '{old.label}' у '{new.label}' заборонений. Дозволено: {allowed}."
    )
