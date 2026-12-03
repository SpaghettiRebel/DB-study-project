from dataclasses import dataclass

from .errors import Conflict, Forbidden


@dataclass(frozen=True)
class Actor:
    id: int
    role: str

    def require_staff(self):
        if self.role != "staff":
            raise Forbidden("Требуется роль сотрудника")

    def require_booking_access(self, owner_id):
        if self.id != owner_id and self.role != "staff":
            raise Forbidden("Чужая бронь")


@dataclass(frozen=True)
class Booking:
    id: int
    status: str

    def can_cancel(self):
        if self.status == "cancelled":
            return False
        if self.status != "held":
            raise Conflict("Отменить можно только действующую бронь")
        return True

    def require_payable(self):
        if self.status != "held":
            raise Conflict("Бронь недоступна для оплаты")

    def require_refundable(self):
        if self.status != "paid":
            raise Conflict("Нет оплаченных билетов")


def require_before_show(start_time, now):
    if now >= start_time:
        raise Conflict("Сеанс уже начался")
