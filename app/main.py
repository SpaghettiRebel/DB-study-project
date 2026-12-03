from datetime import date
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Response
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError

from .bookings import router as bookings
from .catalog import router as catalog
from .db import identity, one, page, rows, staff, transaction
from .schemas import Id, User

app = FastAPI(title="Кинотеатр", version="1.0")
app.include_router(catalog)
app.include_router(bookings)


@app.exception_handler(DBAPIError)
async def database_error(request, exc):
    state = getattr(exc.orig, "sqlstate", "") or ""
    if state == "P0002":
        return JSONResponse(status_code=404, content={"detail": "Связанная запись не найдена"})
    if state.startswith("23") or state in {"40001", "40P01"}:
        return JSONResponse(status_code=409, content={"detail": "Конфликт данных или операции"})
    if state.startswith("22"):
        return JSONResponse(status_code=422, content={"detail": "Недопустимое значение"})
    if exc.connection_invalidated or state.startswith("08"):
        return JSONResponse(status_code=503, content={"detail": "База данных недоступна"})
    raise exc


@app.post("/users", status_code=201)
def register(payload: User, conn=Depends(transaction)):
    return one(conn, "INSERT INTO users(name,email) VALUES (:name,:email) RETURNING *", **payload.model_dump())


@app.get("/users/me")
def profile(user=Depends(identity), conn=Depends(transaction)):
    return one(conn, "SELECT * FROM users WHERE id=:id", id=user["id"])


@app.put("/users/me")
def edit_profile(payload: User, user=Depends(identity), conn=Depends(transaction)):
    return one(conn, "UPDATE users SET name=:name,email=:email WHERE id=:id RETURNING *",
               id=user["id"], **payload.model_dump())


@app.delete("/users/me", status_code=204)
def delete_profile(user=Depends(identity), conn=Depends(transaction)):
    one(conn, "DELETE FROM users WHERE id=:id RETURNING id", id=user["id"])
    return Response(status_code=204)


REPORTS = {p.stem: p.read_text(encoding="utf-8").strip().removesuffix(";")
           for p in (Path(__file__).resolve().parents[1] / "queries").glob("*.sql")}


@app.get("/schedule")
def schedule(day: date | None = None, movie_id: Id | None = None, paging=Depends(page), conn=Depends(transaction)):
    conditions = ["s.start_time > now()"]
    if day is not None:
        conditions.append("(s.start_time AT TIME ZONE 'Europe/Moscow')::date=:day")
    if movie_id is not None:
        conditions.append("s.movie_id=:movie")
    return rows(conn, """SELECT s.id,s.movie_id,m.title,h.name AS hall,s.start_time,s.end_time,s.base_price
                FROM sessions s JOIN movies m ON m.id=s.movie_id JOIN halls h ON h.id=s.hall_id WHERE """
                + " AND ".join(conditions) + " ORDER BY s.start_time,s.id LIMIT :limit OFFSET :offset",
                day=day, movie=movie_id, **paging)


@app.get("/reports/{name}", dependencies=[Depends(staff)])
def report(name: str, paging=Depends(page), conn=Depends(transaction)):
    if name not in REPORTS:
        raise HTTPException(404, "Отчёт не найден")
    return rows(conn, REPORTS[name] + " LIMIT :limit OFFSET :offset", **paging)
