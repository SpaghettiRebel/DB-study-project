"""Соединения SQLAlchemy и чтение результатов SQL-запросов."""

from sqlalchemy import create_engine, text

from app.domain.errors import NotFound

engine = create_engine("postgresql+psycopg://", pool_pre_ping=True)


def transaction():
    """Открыть транзакцию на запрос и откатить её при исключении."""
    with engine.begin() as conn:
        yield conn


def rows(conn, stmt, **params):
    """Вернуть строки запроса в виде словарей по именам столбцов."""
    return [dict(row) for row in conn.execute(text(stmt), params).mappings()]


def one(conn, stmt, **params):
    """Вернуть первую строку или сообщить об отсутствии записи."""
    result = rows(conn, stmt, **params)
    if not result:
        raise NotFound("Запись не найдена")
    return result[0]
