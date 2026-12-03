from app.domain.bookings import Actor
from .database import one


def actor(conn, user_id):
    return Actor(**one(conn, "SELECT id,role FROM users WHERE id=:uid", uid=user_id))


def register(conn, data):
    return one(conn, "INSERT INTO users(name,email) VALUES (:name,:email) RETURNING *", **data)


def profile(conn, user_id):
    return one(conn, "SELECT * FROM users WHERE id=:id", id=user_id)


def update(conn, user_id, data):
    return one(conn, "UPDATE users SET name=:name,email=:email WHERE id=:id RETURNING *", id=user_id, **data)


def delete(conn, user_id):
    one(conn, "DELETE FROM users WHERE id=:id RETURNING id", id=user_id)
