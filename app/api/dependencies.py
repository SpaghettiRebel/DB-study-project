from fastapi import Depends, Header, Query

from app.application.bookings import BookingService
from app.infrastructure import users
from app.infrastructure.bookings import BookingRepository
from app.infrastructure.database import transaction


def booking_repository(conn=Depends(transaction)):
    return BookingRepository(conn)


def booking_service(repository=Depends(booking_repository)):
    return BookingService(repository)


def identity(x_user_id: int = Header(gt=0, le=9223372036854775807), conn=Depends(transaction)):
    return users.actor(conn, x_user_id)


def staff(user=Depends(identity)):
    user.require_staff()
    return user


def page(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
    return {"limit": limit, "offset": offset}
