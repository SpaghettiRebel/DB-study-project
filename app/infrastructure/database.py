from sqlalchemy import create_engine, text

from app.domain.errors import NotFound

engine = create_engine("postgresql+psycopg://", pool_pre_ping=True)


def transaction():
    with engine.begin() as conn:
        yield conn


def rows(conn, stmt, **params):
    return [dict(row) for row in conn.execute(text(stmt), params).mappings()]


def one(conn, stmt, **params):
    result = rows(conn, stmt, **params)
    if not result:
        raise NotFound("Запись не найдена")
    return result[0]
