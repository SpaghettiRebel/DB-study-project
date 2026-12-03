"""Сценарии бронирования, оплаты, возврата и прохода в зал."""

from app.domain.bookings import Actor, Booking, require_before_show
from app.domain.errors import Conflict


class BookingService:
    """Выполняет команды бронирования в транзакции вызывающей стороны."""

    def __init__(self, repository):
        """Сохранить репозиторий текущей транзакции."""
        self.repository = repository

    def _load(self, booking_id, actor: Actor):
        """Проверить доступ и заблокировать сеанс перед чтением брони."""
        header = self.repository.owner_and_session(booking_id)
        actor.require_booking_access(header["user_id"])

        session = self.repository.lock_session(header["session_id"])
        return self.repository.lock_booking(booking_id), session

    def reserve(self, actor, session_id, seat_ids):
        """Зарезервировать все места с ценой выбранного сеанса."""
        session = self.repository.lock_session(session_id)

        require_before_show(session["start_time"], self.repository.now())

        item = self.repository.create_hold(actor.id, session)
        for seat_id in seat_ids:
            self.repository.issue_ticket(
                item["id"], seat_id, session["base_price"]
            )
        return item

    def detail(self, booking_id, actor):
        """Собрать бронь, её билеты и связанные платежи."""
        item, _ = self._load(booking_id, actor)
        return {
            **item,
            "tickets": self.repository.tickets(booking_id),
            "payments": self.repository.payments(booking_id),
        }

    def cancel(self, booking_id, actor):
        """Освободить места или вернуть результат предыдущей отмены."""
        item, _ = self._load(booking_id, actor)
        if not Booking(booking_id, item["status"]).can_cancel():
            return item

        self.repository.set_ticket_status(booking_id, "cancelled")
        return self.repository.set_booking_status(booking_id, "cancelled")

    def _previous_payment(self, booking_id, key, kind):
        """Найти платёж по ключу и проверить соответствие операции."""
        previous = self.repository.find_payment(key)
        if previous and (
            previous["booking_id"] != booking_id or previous["kind"] != kind
        ):
            raise Conflict("Ключ уже использован для другой операции")
        return previous

    def pay(self, booking_id, key, actor):
        """Провести одну оплату и перевести билеты в состояние продажи."""
        item, session = self._load(booking_id, actor)
        previous = self._previous_payment(booking_id, key, "charge")
        if previous:
            return previous

        require_before_show(session["start_time"], self.repository.now())
        Booking(booking_id, item["status"]).require_payable()

        payment = self.repository.charge(booking_id, key)
        self.repository.set_ticket_status(booking_id, "sold")
        self.repository.set_booking_status(booking_id, "paid")
        return payment

    def refund(self, booking_id, key, ticket_ids, actor):
        """Вернуть выбранные билеты и закрыть полностью возвращённую бронь."""
        item, session = self._load(booking_id, actor)
        previous = self._previous_payment(booking_id, key, "refund")
        if previous:
            if self.repository.refunded_tickets(previous["id"]) != ticket_ids:
                raise Conflict("Ключ возврата относится к другим билетам")
            return previous

        require_before_show(session["start_time"], self.repository.now())
        Booking(booking_id, item["status"]).require_refundable()

        total = self.repository.refundable_total(booking_id, ticket_ids)
        if total["n"] != len(ticket_ids):
            raise Conflict(
                "Возврат возможен только для проданных билетов этой брони"
            )

        payment = self.repository.record_refund(
            booking_id, total["amount"], key
        )
        self.repository.return_tickets(ticket_ids, payment["id"])

        if not self.repository.has_valid_tickets(booking_id):
            self.repository.set_booking_status(booking_id, "refunded")
        return payment

    def admit(self, ticket_id):
        """Погасить билет при успешной проверке статуса и времени показа."""
        self.repository.lock_session(self.repository.ticket_session(ticket_id))
        ticket = self.repository.admit_sold_ticket(ticket_id)
        if ticket is None:
            raise Conflict("Билет недействителен для прохода")
        return ticket
