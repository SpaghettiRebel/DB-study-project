"""Проверки ограничений и отчётов на реальном PostgreSQL."""

from pathlib import Path
from uuid import uuid4

import psycopg
import pytest


@pytest.fixture
def db():
    """Предоставить соединение и откатить изменения теста."""
    with psycopg.connect() as conn:
        try:
            yield conn
        finally:
            conn.rollback()


def report(db, prefix, where, args):
    """Выполнить SQL-отчёт и выбрать строки контрольного примера."""
    sql = (
        next(Path("queries").glob(prefix + "*.sql"))
        .read_text(encoding="utf-8")
        .strip()
        .rstrip(";")
    )
    return db.execute(
        f"SELECT * FROM ({sql}) r WHERE {where}", args
    ).fetchall()


def test_controlled_reports(db):
    """Сверить афишу, продажи, загрузку зала и истечения с эталоном."""
    hall = db.execute(
        "INSERT INTO halls(name) VALUES (%s) RETURNING id", (str(uuid4()),)
    ).fetchone()[0]
    db.execute(
        """
        INSERT INTO seats(hall_id, row_number, seat_number)
        VALUES (%s, 1, 1), (%s, 1, 2)
        """,
        (hall, hall),
    )
    sid = db.execute(
        """
        INSERT INTO sessions(hall_id, movie_id, start_time, end_time,
            base_price)
        VALUES (%s, 1, now() + interval '1 day',
            now() + interval '2 days', 400)
        RETURNING id
        """,
        (hall,),
    ).fetchone()[0]

    assert report(db, "01", "id=%s", (sid,))[0][1] == "Орбита"
    assert report(db, "04", "id=%s", (sid,))[0][0] == sid

    bid = db.execute(
        """
        INSERT INTO bookings(user_id, session_id, expires_at, status)
        VALUES (2, %s, now() + interval '10 minutes', 'paid')
        RETURNING id
        """,
        (sid,),
    ).fetchone()[0]
    db.execute(
        """
        INSERT INTO tickets(booking_id, seat_id, sale_price, status)
        SELECT %s, id, 400, 'sold' FROM seats
        WHERE hall_id = %s AND seat_number = 1
        """,
        (bid, hall),
    )

    assert not report(db, "04", "id=%s", (sid,))
    assert report(db, "02", "session_id=%s", (sid,))[0][2:5] == (2, 1, 50)
    assert report(db, "06", "id=%s", (hall,))[0][2:] == (1, 0)


def test_refund_ceiling_includes_pending(db):
    """Учесть ожидающий возврат при проверке предельной суммы."""
    charge, bid, amount = db.execute(
        """
        SELECT id, booking_id, amount FROM payments
        WHERE kind = 'charge' AND booking_id = 1
        """
    ).fetchone()

    statement = """
    INSERT INTO payments(
        booking_id, kind, refund_of_payment_id, operation_key, amount, status
    )
    VALUES (%s, 'refund', %s, %s, %s, 'pending')
    """
    db.execute(statement, (bid, charge, uuid4(), amount))

    with pytest.raises(psycopg.errors.CheckViolation), db.transaction():
        db.execute(statement, (bid, charge, uuid4(), 1))


def test_audit_and_role_are_protected(db):
    """Проверить запрет удаления аудита и повышения роли зрителя."""
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.transaction():
        db.execute("DELETE FROM audit_log")
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.transaction():
        db.execute("UPDATE users SET role='staff' WHERE id=2")


def test_other_hall_rejected(db):
    """Отклонить билет на кресло из другого зала."""
    with pytest.raises(psycopg.errors.CheckViolation), db.transaction():
        db.execute(
            """
            INSERT INTO tickets(booking_id, seat_id, sale_price)
            VALUES (1, 51, 100)
            """
        )
