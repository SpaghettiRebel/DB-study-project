from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text

from .db import identity, one, page, rows, staff, transaction
from .schemas import Id, Operation, Refund, Reservation

router = APIRouter(tags=["Бронирование"])


def conflict(message):
    raise HTTPException(409, message)


def lock_session(conn, session_id):
    # All inventory transitions for one showing share a lock. Other shows proceed independently.
    session = one(conn, "SELECT * FROM sessions WHERE id=:id FOR UPDATE", id=session_id)
    conn.execute(text("SELECT expire_holds(:id)"), {"id": session_id})
    return session


def booking(conn, booking_id, user):
    header = one(conn, "SELECT session_id,user_id FROM bookings WHERE id=:id", id=booking_id)
    if header["user_id"] != user["id"] and user["role"] != "staff":
        raise HTTPException(403, "Чужая бронь")
    session = lock_session(conn, header["session_id"])
    item = one(conn, "SELECT * FROM bookings WHERE id=:id FOR UPDATE", id=booking_id)
    return item, session


def before_show(conn, session):
    if not one(conn, "SELECT clock_timestamp()<:start AS open", start=session["start_time"])["open"]:
        conflict("Сеанс уже начался")


@router.get("/sessions/{session_id}/availability")
def availability(session_id: Id, free_only: bool = True, paging=Depends(page), conn=Depends(transaction)):
    one(conn, "SELECT id FROM sessions WHERE id=:id", id=session_id)
    return rows(conn, """
        WITH inventory AS (
         SELECT seat.id,seat.row_number,seat.seat_number, NOT EXISTS (
          SELECT FROM tickets t JOIN bookings b ON b.id=t.booking_id
          WHERE b.session_id=s.id AND t.seat_id=seat.id AND
           (t.status IN ('sold','used') OR (t.status='held' AND b.expires_at>clock_timestamp()))
         ) AS available
         FROM sessions s JOIN seats seat ON seat.hall_id=s.hall_id WHERE s.id=:id
        ) SELECT * FROM inventory WHERE available OR NOT :free_only
          ORDER BY row_number,seat_number LIMIT :limit OFFSET :offset
    """, id=session_id, free_only=free_only, **paging)


@router.post("/bookings", status_code=201)
def reserve(payload: Reservation, user=Depends(identity), conn=Depends(transaction)):
    session = lock_session(conn, payload.session_id)
    before_show(conn, session)
    item = one(conn, """
        INSERT INTO bookings(user_id,session_id,created_at,expires_at)
        SELECT :uid,:sid,t,least(t+interval '15 minutes',:start) FROM (SELECT clock_timestamp() AS t) n
        RETURNING *
    """, uid=user["id"], sid=payload.session_id, start=session["start_time"])
    for seat in payload.seat_ids:
        one(conn, """INSERT INTO tickets(booking_id,seat_id,sale_price)
                     VALUES (:bid,:seat,:price) RETURNING id""", bid=item["id"], seat=seat, price=session["base_price"])
    return item


@router.get("/bookings")
def history(status: Literal["held","expired","cancelled","paid","refunded"] | None = None,
            newest_first: bool = True, user=Depends(identity), paging=Depends(page), conn=Depends(transaction)):
    direction = "DESC" if newest_first else "ASC"
    return rows(conn, f"""
        WITH history AS (
         SELECT id,session_id,created_at,expires_at,
          CASE WHEN status='held' AND expires_at<=clock_timestamp() THEN 'expired' ELSE status::text END AS status
         FROM bookings WHERE user_id=:uid
        ) SELECT * FROM history WHERE (CAST(:status AS text) IS NULL OR status=:status)
        ORDER BY created_at {direction},id {direction} LIMIT :limit OFFSET :offset
    """, uid=user["id"], status=status, **paging)


@router.get("/bookings/{booking_id}")
def detail(booking_id: Id, user=Depends(identity), conn=Depends(transaction)):
    item, _ = booking(conn, booking_id, user)
    item["tickets"] = rows(conn, "SELECT * FROM tickets WHERE booking_id=:id ORDER BY id", id=booking_id)
    item["payments"] = rows(conn, "SELECT * FROM payments WHERE booking_id=:id ORDER BY id", id=booking_id)
    return item


@router.post("/bookings/{booking_id}/cancel")
def cancel(booking_id: Id, user=Depends(identity), conn=Depends(transaction)):
    item, _ = booking(conn, booking_id, user)
    if item["status"] == "cancelled":
        return item
    if item["status"] != "held":
        conflict("Отменить можно только действующую бронь")
    conn.execute(text("UPDATE tickets SET status='cancelled' WHERE booking_id=:id"), {"id": booking_id})
    return one(conn, "UPDATE bookings SET status='cancelled' WHERE id=:id RETURNING *", id=booking_id)


def previous_payment(conn, booking_id, key, kind):
    existing = rows(conn, "SELECT * FROM payments WHERE operation_key=:key", key=key)
    if existing and (existing[0]["booking_id"] != booking_id or existing[0]["kind"] != kind):
        conflict("Ключ уже использован для другой операции")
    return existing[0] if existing else None


@router.post("/bookings/{booking_id}/pay")
def pay(booking_id: Id, payload: Operation, user=Depends(identity), conn=Depends(transaction)):
    item, session = booking(conn, booking_id, user)
    existing = previous_payment(conn, booking_id, payload.operation_key, "charge")
    if existing:
        return existing
    before_show(conn, session)
    if item["status"] != "held":
        conflict("Бронь недоступна для оплаты")
    payment = one(conn, """INSERT INTO payments(booking_id,kind,amount,status,operation_key)
                VALUES(:id,'charge',booking_total(:id),'succeeded',:key) RETURNING *""",
                  id=booking_id, key=payload.operation_key)
    conn.execute(text("UPDATE tickets SET status='sold' WHERE booking_id=:id"), {"id": booking_id})
    conn.execute(text("UPDATE bookings SET status='paid' WHERE id=:id"), {"id": booking_id})
    return payment


@router.post("/bookings/{booking_id}/refunds")
def refund(booking_id: Id, payload: Refund, user=Depends(identity), conn=Depends(transaction)):
    item, session = booking(conn, booking_id, user)
    existing = previous_payment(conn, booking_id, payload.operation_key, "refund")
    if existing:
        original = rows(conn, "SELECT id FROM tickets WHERE refund_payment_id=:id ORDER BY id", id=existing["id"])
        if [t["id"] for t in original] != payload.ticket_ids:
            conflict("Ключ возврата относится к другим билетам")
        return existing
    before_show(conn, session)
    if item["status"] != "paid":
        conflict("Нет оплаченных билетов")
    parameters = {"bid": booking_id, "ids": payload.ticket_ids}
    total = one(conn, """SELECT count(*) AS n,sum(sale_price) AS amount FROM tickets
                WHERE booking_id=:bid AND id=ANY(:ids) AND status='sold'""", **parameters)
    if total["n"] != len(payload.ticket_ids):
        conflict("Возврат возможен только для проданных билетов этой брони")
    payment = one(conn, """INSERT INTO payments(booking_id,kind,amount,refund_of_payment_id,status,operation_key)
        SELECT :bid,'refund',:amount,id,'succeeded',:key FROM payments
        WHERE booking_id=:bid AND kind='charge' AND status='succeeded' RETURNING *""",
                  bid=booking_id, amount=total["amount"], key=payload.operation_key)
    conn.execute(text("UPDATE tickets SET status='refunded',refund_payment_id=:pid WHERE id=ANY(:ids)"),
                 {"pid": payment["id"], "ids": payload.ticket_ids})
    conn.execute(text("""UPDATE bookings SET status='refunded' WHERE id=:bid AND NOT EXISTS
                      (SELECT FROM tickets WHERE booking_id=:bid AND status IN ('sold','used'))"""), parameters)
    return payment


@router.post("/tickets/{ticket_id}/admit", dependencies=[Depends(staff)])
def admit(ticket_id: Id, conn=Depends(transaction)):
    head = one(conn, """SELECT b.session_id FROM tickets t JOIN bookings b ON b.id=t.booking_id
                        WHERE t.id=:id""", id=ticket_id)
    lock_session(conn, head["session_id"])
    result = rows(conn, """UPDATE tickets t SET status='used' FROM bookings b JOIN sessions s ON s.id=b.session_id
        WHERE t.id=:id AND t.booking_id=b.id AND t.status='sold'
        AND clock_timestamp()>=s.start_time AND clock_timestamp()<s.end_time RETURNING t.*""", id=ticket_id)
    if not result:
        conflict("Билет недействителен для прохода")
    return result[0]
