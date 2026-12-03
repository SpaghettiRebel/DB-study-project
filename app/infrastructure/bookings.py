"""Доступ к броням, местам и платежам в PostgreSQL."""

from sqlalchemy import text

from .database import one, rows


class BookingRepository:
    """Выполняет операции с билетами на одном соединении."""

    def __init__(self, conn):
        """Привязать запросы к переданному соединению."""
        self.conn = conn

    def now(self):
        """Получить текущее время PostgreSQL для проверки сроков."""
        return one(self.conn, "SELECT clock_timestamp() AS now")["now"]

    def lock_session(self, session_id):
        """Заблокировать сеанс и снять его просроченные резервы."""
        session = one(
            self.conn,
            "SELECT * FROM sessions WHERE id=:id FOR UPDATE",
            id=session_id,
        )
        self.conn.execute(text("SELECT expire_holds(:id)"), {"id": session_id})
        return session

    def owner_and_session(self, booking_id):
        """Найти владельца и сеанс перед изменением брони."""
        return one(
            self.conn,
            "SELECT session_id,user_id FROM bookings WHERE id=:id",
            id=booking_id,
        )

    def lock_booking(self, booking_id):
        """Прочитать бронь под блокировкой строки."""
        return one(
            self.conn,
            "SELECT * FROM bookings WHERE id=:id FOR UPDATE",
            id=booking_id,
        )

    def availability(self, session_id, free_only, paging):
        """Вернуть места, учитывая продажи и ещё действующие резервы."""
        one(self.conn, "SELECT id FROM sessions WHERE id=:id", id=session_id)
        return rows(
            self.conn,
            """
            WITH inventory AS (
                SELECT seat.id, seat.row_number, seat.seat_number,
                       NOT EXISTS (
                           SELECT FROM tickets t
                           JOIN bookings b ON b.id = t.booking_id
                           WHERE b.session_id = s.id AND t.seat_id = seat.id
                             AND (t.status IN ('sold', 'used') OR
                                  (t.status = 'held' AND
                                   b.expires_at > clock_timestamp()))
                       ) AS available
                FROM sessions s
                JOIN seats seat ON seat.hall_id = s.hall_id
                WHERE s.id = :id
            )
            SELECT * FROM inventory WHERE available OR NOT :free_only
            ORDER BY row_number, seat_number
            LIMIT :limit OFFSET :offset
            """,
            id=session_id,
            free_only=free_only,
            **paging,
        )

    def history(self, user_id, status, newest_first, paging):
        """Вернуть историю зрителя с учётом истёкших резервов."""
        direction = "DESC" if newest_first else "ASC"
        return rows(
            self.conn,
            f"""
            WITH history AS (
                SELECT id, session_id, created_at, expires_at,
                       CASE
                           WHEN status = 'held'
                            AND expires_at <= clock_timestamp()
                           THEN 'expired'
                           ELSE status::text
                       END AS status
                FROM bookings WHERE user_id = :uid
            )
            SELECT * FROM history
            WHERE CAST(:status AS text) IS NULL OR status = :status
            ORDER BY created_at {direction}, id {direction}
            LIMIT :limit OFFSET :offset
            """,
            uid=user_id,
            status=status,
            **paging,
        )

    def create_hold(self, user_id, session):
        """Создать резерв на 15 минут, ограничив срок началом показа."""
        return one(
            self.conn,
            """
            INSERT INTO bookings(user_id, session_id, created_at, expires_at)
            SELECT :uid, :sid, t, least(t + interval '15 minutes', :start)
            FROM (SELECT clock_timestamp() AS t) n
            RETURNING *
            """,
            uid=user_id,
            sid=session["id"],
            start=session["start_time"],
        )

    def issue_ticket(self, booking_id, seat_id, price):
        """Закрепить кресло за бронью по цене на момент оформления."""
        one(
            self.conn,
            """INSERT INTO tickets(booking_id,seat_id,sale_price)
            VALUES (:bid,:seat,:price) RETURNING id""",
            bid=booking_id,
            seat=seat_id,
            price=price,
        )

    def tickets(self, booking_id):
        """Получить билеты брони в порядке их идентификаторов."""
        return rows(
            self.conn,
            "SELECT * FROM tickets WHERE booking_id=:id ORDER BY id",
            id=booking_id,
        )

    def payments(self, booking_id):
        """Получить платежи и возвраты по брони."""
        return rows(
            self.conn,
            "SELECT * FROM payments WHERE booking_id=:id ORDER BY id",
            id=booking_id,
        )

    def set_ticket_status(self, booking_id, status):
        """Обновить состояние всех билетов указанной брони."""
        self.conn.execute(
            text("UPDATE tickets SET status=:status WHERE booking_id=:id"),
            {"id": booking_id, "status": status},
        )

    def set_booking_status(self, booking_id, status):
        """Изменить состояние брони и вернуть обновлённую запись."""
        return one(
            self.conn,
            "UPDATE bookings SET status=:status WHERE id=:id RETURNING *",
            id=booking_id,
            status=status,
        )

    def find_payment(self, key):
        """Найти прежнюю проводку по ключу операции."""
        payments = rows(
            self.conn,
            "SELECT * FROM payments WHERE operation_key=:key",
            key=key,
        )
        return payments[0] if payments else None

    def charge(self, booking_id, key):
        """Записать оплату на сумму билетов, рассчитанную PostgreSQL."""
        return one(
            self.conn,
            """
            INSERT INTO payments(booking_id, kind, amount, status,
                operation_key)
            VALUES (:id, 'charge', booking_total(:id), 'succeeded', :key)
            RETURNING *
            """,
            id=booking_id,
            key=key,
        )

    def refunded_tickets(self, payment_id):
        """Получить упорядоченные идентификаторы билетов одного возврата."""
        tickets = rows(
            self.conn,
            "SELECT id FROM tickets WHERE refund_payment_id=:id ORDER BY id",
            id=payment_id,
        )
        return [ticket["id"] for ticket in tickets]

    def refundable_total(self, booking_id, ticket_ids):
        """Подсчитать число и стоимость выбранных проданных билетов."""
        return one(
            self.conn,
            """SELECT count(*) AS n,sum(sale_price) AS amount FROM tickets
                   WHERE booking_id=:bid AND id=ANY(:ids) AND status='sold'""",
            bid=booking_id,
            ids=ticket_ids,
        )

    def record_refund(self, booking_id, amount, key):
        """Связать возврат с успешным списанием той же брони."""
        return one(
            self.conn,
            """
            INSERT INTO payments(
                booking_id, kind, amount, refund_of_payment_id, status,
                operation_key
            )
            SELECT :bid, 'refund', :amount, id, 'succeeded', :key
            FROM payments
            WHERE booking_id = :bid AND kind = 'charge'
                AND status = 'succeeded'
            RETURNING *
            """,
            bid=booking_id,
            amount=amount,
            key=key,
        )

    def return_tickets(self, ticket_ids, payment_id):
        """Связать возвращённые билеты с проводкой возврата."""
        self.conn.execute(
            text(
                """
                UPDATE tickets
                SET status = 'refunded', refund_payment_id = :pid
                WHERE id = ANY(:ids)
                """
            ),
            {"pid": payment_id, "ids": ticket_ids},
        )

    def has_valid_tickets(self, booking_id):
        """Проверить, остались ли проданные или использованные билеты."""
        return one(
            self.conn,
            """SELECT EXISTS(SELECT FROM tickets WHERE booking_id=:id
                   AND status IN ('sold','used')) AS remaining""",
            id=booking_id,
        )["remaining"]

    def ticket_session(self, ticket_id):
        """Найти сеанс билета для последующей блокировки."""
        return one(
            self.conn,
            """
            SELECT b.session_id FROM tickets t
            JOIN bookings b ON b.id = t.booking_id
            WHERE t.id = :id
            """,
            id=ticket_id,
        )["session_id"]

    def admit_sold_ticket(self, ticket_id):
        """Погасить проданный билет в интервале времени его сеанса."""
        tickets = rows(
            self.conn,
            """
            UPDATE tickets t SET status = 'used'
            FROM bookings b
            JOIN sessions s ON s.id = b.session_id
            WHERE t.id = :id AND t.booking_id = b.id AND t.status = 'sold'
              AND clock_timestamp() >= s.start_time
              AND clock_timestamp() < s.end_time
            RETURNING t.*
            """,
            id=ticket_id,
        )
        return tickets[0] if tickets else None
