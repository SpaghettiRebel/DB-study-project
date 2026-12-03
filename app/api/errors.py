"""Преобразование доменных ошибок и ошибок PostgreSQL в HTTP-ответы."""

from fastapi.responses import JSONResponse

from app.domain.errors import Conflict, Forbidden, InvalidInput, NotFound


async def domain_error(request, exc):
    """Подобрать HTTP-статус для нарушения правила предметной области."""
    status = {Conflict: 409, Forbidden: 403, InvalidInput: 422, NotFound: 404}
    return JSONResponse(
        status_code=status[type(exc)], content={"detail": str(exc)}
    )


async def database_error(request, exc):
    """Распознать ошибки PostgreSQL по SQLSTATE и состоянию соединения."""
    state = getattr(exc.orig, "sqlstate", "") or ""
    if state == "P0002":
        return JSONResponse(
            status_code=404, content={"detail": "Связанная запись не найдена"}
        )
    if state.startswith("23") or state in {"40001", "40P01"}:
        return JSONResponse(
            status_code=409, content={"detail": "Конфликт данных или операции"}
        )
    if state.startswith("22"):
        return JSONResponse(
            status_code=422, content={"detail": "Недопустимое значение"}
        )
    if exc.connection_invalidated or state.startswith("08"):
        return JSONResponse(
            status_code=503, content={"detail": "База данных недоступна"}
        )
    raise exc
