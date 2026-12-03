from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import text

from .db import one, page, rows, staff, transaction
from .schemas import Id, Movie, Named, Seat, Showing

router = APIRouter()


def show(conn, table, item_id):
    obj = one(conn, f"SELECT * FROM {table} WHERE id=:id", id=item_id)
    if table == "movies":
        obj["genre_ids"] = [r["genre_id"] for r in rows(conn,
            "SELECT genre_id FROM movie_genres WHERE movie_id=:id ORDER BY genre_id", id=item_id)]
    return obj


def save(conn, table, payload, item_id=None):
    data = payload.model_dump()
    genres = data.pop("genre_ids", None)
    if item_id is None:
        columns = ", ".join(data)
        values = ", ".join(":" + key for key in data)
        item_id = one(conn, f"INSERT INTO {table} ({columns}) VALUES ({values}) RETURNING id", **data)["id"]
    else:
        assignments = ", ".join(f"{key}=:{key}" for key in data)
        one(conn, f"UPDATE {table} SET {assignments} WHERE id=:id RETURNING id", id=item_id, **data)
    if genres is not None:
        conn.execute(text("DELETE FROM movie_genres WHERE movie_id=:id"), {"id": item_id})
        for genre in sorted(set(genres)):
            conn.execute(text("INSERT INTO movie_genres VALUES (:id,:genre)"), {"id": item_id, "genre": genre})
    return show(conn, table, item_id)


def catalog_routes(table, model, fields):
    # Identifiers come exclusively from the registry below. Values are bound parameters.
    group = APIRouter(prefix="/" + table, tags=[table])

    @group.get("")
    def collection(field: str = "id", value: str | None = None, sort: str = "id",
                   descending: bool = False, paging=Depends(page), conn=Depends(transaction)):
        if field not in fields or sort not in fields:
            raise HTTPException(422, "Неизвестное поле фильтра или сортировки")
        direction = "DESC" if descending else "ASC"
        where = f"WHERE CAST({field} AS text)=:value" if value is not None else ""
        return rows(conn, f"SELECT * FROM {table} {where} ORDER BY {sort} {direction},id LIMIT :limit OFFSET :offset",
                    value=value, **paging)

    @group.get("/{item_id}")
    def detail(item_id: Id, conn=Depends(transaction)):
        return show(conn, table, item_id)

    @group.post("", status_code=201, dependencies=[Depends(staff)])
    def create(payload: model, conn=Depends(transaction)):
        return save(conn, table, payload)

    @group.put("/{item_id}", dependencies=[Depends(staff)])
    def replace(item_id: Id, payload: model, conn=Depends(transaction)):
        return save(conn, table, payload, item_id)

    @group.delete("/{item_id}", status_code=204, dependencies=[Depends(staff)])
    def remove(item_id: Id, conn=Depends(transaction)):
        one(conn, f"DELETE FROM {table} WHERE id=:id RETURNING id", id=item_id)
        return Response(status_code=204)

    router.include_router(group)


for table, model in (("movies", Movie), ("genres", Named), ("halls", Named), ("seats", Seat), ("sessions", Showing)):
    catalog_routes(table, model, {"id", *model.model_fields} - {"genre_ids"})


@router.post("/movies/import", status_code=201, dependencies=[Depends(staff)])
def import_movies(payload: list[Movie], conn=Depends(transaction)):
    if not 1 <= len(payload) <= 1000:
        raise HTTPException(422, "Пакет должен содержать от 1 до 1000 фильмов")
    return [save(conn, "movies", movie) for movie in payload]
