"""Операции с профилями зрителей в PostgreSQL."""

from app.domain.bookings import Actor

from .database import one


def actor(conn, user_id):
    """Получить идентификатор и роль для проверки доступа."""
    return Actor(
        **one(conn, "SELECT id,role FROM users WHERE id=:uid", uid=user_id)
    )


def register(conn, data):
    """Создать профиль с ролью зрителя по умолчанию."""
    return one(
        conn,
        "INSERT INTO users(name,email) VALUES (:name,:email) RETURNING *",
        **data,
    )


def profile(conn, user_id):
    """Прочитать профиль по идентификатору пользователя."""
    return one(conn, "SELECT * FROM users WHERE id=:id", id=user_id)


def update(conn, user_id, data):
    """Сохранить новое имя и адрес электронной почты."""
    return one(
        conn,
        "UPDATE users SET name=:name,email=:email WHERE id=:id RETURNING *",
        id=user_id,
        **data,
    )


def delete(conn, user_id):
    """Удалить профиль с проверкой существующих ссылок в базе."""
    one(conn, "DELETE FROM users WHERE id=:id RETURNING id", id=user_id)
