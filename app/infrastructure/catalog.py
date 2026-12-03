"""Запросы к каталогу фильмов, залов, кресел и сеансов."""

from sqlalchemy import text

from app.domain.errors import InvalidInput

from .database import one, rows

FIELDS = {
    "movies": {"id", "title", "duration_minutes", "age_rating"},
    "genres": {"id", "name"},
    "halls": {"id", "name"},
    "seats": {"id", "hall_id", "row_number", "seat_number"},
    "sessions": {
        "id",
        "movie_id",
        "hall_id",
        "start_time",
        "end_time",
        "base_price",
    },
}


def collection(conn, table, field, value, sort, descending, paging):
    """Отобрать и отсортировать страницу по разрешённым полям."""
    if field not in FIELDS[table] or sort not in FIELDS[table]:
        raise InvalidInput("Неизвестное поле фильтра или сортировки")

    direction = "DESC" if descending else "ASC"
    where = f"WHERE CAST({field} AS text)=:value" if value is not None else ""
    return rows(
        conn,
        f"""
        SELECT * FROM {table} {where}
        ORDER BY {sort} {direction}, id
        LIMIT :limit OFFSET :offset
        """,
        value=value,
        **paging,
    )


def show(conn, table, item_id):
    """Вернуть запись каталога, дополнив фильм его жанрами."""
    obj = one(conn, f"SELECT * FROM {table} WHERE id=:id", id=item_id)
    if table == "movies":
        obj["genre_ids"] = [
            r["genre_id"]
            for r in rows(
                conn,
                """
                SELECT genre_id FROM movie_genres
                WHERE movie_id = :id ORDER BY genre_id
                """,
                id=item_id,
            )
        ]
    return obj


def save(conn, table, fields, item_id=None):
    """Сохранить поля записи и обновить связи фильма с жанрами."""
    data = fields.copy()
    genres = data.pop("genre_ids", None)

    if item_id is None:
        columns = ", ".join(data)
        values = ", ".join(":" + key for key in data)
        item_id = one(
            conn,
            f"INSERT INTO {table} ({columns}) VALUES ({values}) RETURNING id",
            **data,
        )["id"]
    else:
        assignments = ", ".join(f"{key}=:{key}" for key in data)
        one(
            conn,
            f"UPDATE {table} SET {assignments} WHERE id=:id RETURNING id",
            id=item_id,
            **data,
        )

    if genres is not None:
        conn.execute(
            text("DELETE FROM movie_genres WHERE movie_id=:id"),
            {"id": item_id},
        )
        for genre in sorted(set(genres)):
            conn.execute(
                text("INSERT INTO movie_genres VALUES (:id,:genre)"),
                {"id": item_id, "genre": genre},
            )

    return show(conn, table, item_id)


def delete(conn, table, item_id):
    """Удалить запись каталога по идентификатору."""
    one(conn, f"DELETE FROM {table} WHERE id=:id RETURNING id", id=item_id)


def schedule(conn, day, movie_id, paging):
    """Найти будущие показы по фильму и московской календарной дате."""
    conditions = ["s.start_time > now()"]
    if day is not None:
        conditions.append(
            "(s.start_time AT TIME ZONE 'Europe/Moscow')::date=:day"
        )
    if movie_id is not None:
        conditions.append("s.movie_id=:movie")
    return rows(
        conn,
        """
        SELECT s.id, s.movie_id, m.title, h.name AS hall,
               s.start_time, s.end_time, s.base_price
        FROM sessions s
        JOIN movies m ON m.id = s.movie_id
        JOIN halls h ON h.id = s.hall_id
        WHERE
        """
        + " AND ".join(conditions)
        + " ORDER BY s.start_time,s.id LIMIT :limit OFFSET :offset",
        day=day,
        movie=movie_id,
        **paging,
    )
