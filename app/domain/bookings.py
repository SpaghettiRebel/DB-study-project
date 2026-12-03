"""Правила доступа к броням и переходов между их состояниями."""

from dataclasses import dataclass

from .errors import Conflict, Forbidden


@dataclass(frozen=True)
class Actor:
    """Пользователь, от имени которого выполняется операция."""

    id: int
    role: str

    def require_staff(self):
        """Разрешить действие только сотруднику кинотеатра."""
        if self.role != "staff":
            raise Forbidden("Требуется роль сотрудника")

    def require_booking_access(self, owner_id):
        """Разрешить доступ владельцу брони или сотруднику."""
        if self.id != owner_id and self.role != "staff":
            raise Forbidden("Чужая бронь")


@dataclass(frozen=True)
class Booking:
    """Состояние брони для проверки допустимости следующей операции."""

    id: int
    status: str

    def can_cancel(self):
        """Определить, требуется ли отмена, и отклонить недопустимый статус."""
        if self.status == "cancelled":
            return False
        if self.status != "held":
            raise Conflict("Отменить можно только действующую бронь")
        return True

    def require_payable(self):
        """Разрешить оплату только удерживаемой брони."""
        if self.status != "held":
            raise Conflict("Бронь недоступна для оплаты")

    def require_refundable(self):
        """Разрешить возврат только для оплаченной брони."""
        if self.status != "paid":
            raise Conflict("Нет оплаченных билетов")


def require_before_show(start_time, now):
    """Отклонить операцию с момента начала сеанса."""
    if now >= start_time:
        raise Conflict("Сеанс уже начался")
