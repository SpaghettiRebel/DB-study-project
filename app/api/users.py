"""Регистрация зрителя и операции с собственным профилем."""

from fastapi import APIRouter, Depends, Response

from app.infrastructure import users
from app.infrastructure.database import transaction
from app.schemas import User

from .dependencies import identity

router = APIRouter()


@router.post("/users", status_code=201)
def register(payload: User, conn=Depends(transaction)):
    """Создать зрителя без подтверждения адреса почты."""
    return users.register(conn, payload.model_dump())


@router.get("/users/me")
def profile(user=Depends(identity), conn=Depends(transaction)):
    """Показать профиль пользователя из заголовка запроса."""
    return users.profile(conn, user.id)


@router.put("/users/me")
def edit_profile(
    payload: User, user=Depends(identity), conn=Depends(transaction)
):
    """Обновить имя и адрес почты текущего пользователя."""
    return users.update(conn, user.id, payload.model_dump())


@router.delete("/users/me", status_code=204)
def delete_profile(user=Depends(identity), conn=Depends(transaction)):
    """Удалить текущий профиль с учётом его истории броней."""
    users.delete(conn, user.id)
    return Response(status_code=204)
