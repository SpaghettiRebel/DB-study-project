"""HTTP-операции с бронями, билетами и платежами."""

from typing import Literal

from fastapi import APIRouter, Depends

from app.schemas import Id, Operation, Refund, Reservation

from .dependencies import (
    booking_repository,
    booking_service,
    identity,
    page,
    staff,
)

router = APIRouter(tags=["Бронирование"])


@router.get("/sessions/{session_id}/availability")
def availability(
    session_id: Id,
    free_only: bool = True,
    paging=Depends(page),
    repository=Depends(booking_repository),
):
    """Показать места сеанса с учётом срока действия резервов."""
    return repository.availability(session_id, free_only, paging)


@router.post("/bookings", status_code=201)
def reserve(
    payload: Reservation,
    user=Depends(identity),
    service=Depends(booking_service),
):
    """Забронировать выбранные места одной операцией."""
    return service.reserve(user, payload.session_id, payload.seat_ids)


@router.get("/bookings")
def history(
    status: Literal["held", "expired", "cancelled", "paid", "refunded"]
    | None = None,
    newest_first: bool = True,
    user=Depends(identity),
    paging=Depends(page),
    repository=Depends(booking_repository),
):
    """Вернуть страницу истории броней текущего зрителя."""
    return repository.history(user.id, status, newest_first, paging)


@router.get("/bookings/{booking_id}")
def detail(
    booking_id: Id, user=Depends(identity), service=Depends(booking_service)
):
    """Показать бронь вместе с билетами и платежами."""
    return service.detail(booking_id, user)


@router.post("/bookings/{booking_id}/cancel")
def cancel(
    booking_id: Id, user=Depends(identity), service=Depends(booking_service)
):
    """Отменить действующую бронь и освободить места."""
    return service.cancel(booking_id, user)


@router.post("/bookings/{booking_id}/pay")
def pay(
    booking_id: Id,
    payload: Operation,
    user=Depends(identity),
    service=Depends(booking_service),
):
    """Оплатить бронь с возможностью безопасного повтора запроса."""
    return service.pay(booking_id, payload.operation_key, user)


@router.post("/bookings/{booking_id}/refunds")
def refund(
    booking_id: Id,
    payload: Refund,
    user=Depends(identity),
    service=Depends(booking_service),
):
    """Вернуть стоимость выбранных билетов исходной оплаты."""
    return service.refund(
        booking_id, payload.operation_key, payload.ticket_ids, user
    )


@router.post("/tickets/{ticket_id}/admit", dependencies=[Depends(staff)])
def admit(ticket_id: Id, service=Depends(booking_service)):
    """Отметить проход по проданному билету во время сеанса."""
    return service.admit(ticket_id)
