"""Маршруты каталога кинотеатра и публичной афиши."""

from datetime import date

from fastapi import APIRouter, Depends, Response

from app.application import catalog as catalog_service
from app.infrastructure import catalog
from app.infrastructure.database import transaction
from app.schemas import Id, Movie, Named, Seat, Showing

from .dependencies import page, staff

router = APIRouter()


def catalog_routes(table, model):
    """Зарегистрировать CRUD для таблицы с заданной входной моделью."""
    # Имена таблиц задаёт реестр, а значения передаются параметрами.
    group = APIRouter(prefix="/" + table, tags=[table])

    @group.get("")
    def collection(
        field: str = "id",
        value: str | None = None,
        sort: str = "id",
        descending: bool = False,
        paging=Depends(page),
        conn=Depends(transaction),
    ):
        """Получить страницу каталога с фильтрацией и сортировкой."""
        return catalog.collection(
            conn, table, field, value, sort, descending, paging
        )

    @group.get("/{item_id}")
    def detail(item_id: Id, conn=Depends(transaction)):
        """Получить запись каталога по идентификатору."""
        return catalog.show(conn, table, item_id)

    @group.post("", status_code=201, dependencies=[Depends(staff)])
    def create(payload: model, conn=Depends(transaction)):
        """Добавить запись от имени сотрудника."""
        return catalog.save(conn, table, payload.model_dump())

    @group.put("/{item_id}", dependencies=[Depends(staff)])
    def replace(item_id: Id, payload: model, conn=Depends(transaction)):
        """Заменить редактируемые поля записи каталога."""
        return catalog.save(conn, table, payload.model_dump(), item_id)

    @group.delete("/{item_id}", status_code=204, dependencies=[Depends(staff)])
    def remove(item_id: Id, conn=Depends(transaction)):
        """Удалить запись с учётом внешних ключей базы данных."""
        catalog.delete(conn, table, item_id)
        return Response(status_code=204)

    router.include_router(group)


for table, model in (
    ("movies", Movie),
    ("genres", Named),
    ("halls", Named),
    ("seats", Seat),
    ("sessions", Showing),
):
    catalog_routes(table, model)


@router.post("/movies/import", status_code=201, dependencies=[Depends(staff)])
def import_movies(payload: list[Movie], conn=Depends(transaction)):
    """Загрузить пакет фильмов в одной транзакции."""
    return catalog_service.import_movies(
        conn, [movie.model_dump() for movie in payload]
    )


@router.get("/schedule")
def schedule(
    day: date | None = None,
    movie_id: Id | None = None,
    paging=Depends(page),
    conn=Depends(transaction),
):
    """Показать будущие сеансы с фильтрами по фильму и дню."""
    return catalog.schedule(conn, day, movie_id, paging)
