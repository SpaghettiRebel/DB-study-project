from fastapi import Depends, Header, HTTPException, Query
from sqlalchemy import create_engine, text

engine = create_engine("postgresql+psycopg://", pool_pre_ping=True)


def transaction():
    with engine.begin() as conn:
        yield conn


def rows(conn, stmt, **params):
    return [dict(row) for row in conn.execute(text(stmt), params).mappings()]


def one(conn, stmt, **params):
    result = rows(conn, stmt, **params)
    if not result:
        raise HTTPException(404, "Запись не найдена")
    return result[0]


def identity(x_user_id: int = Header(gt=0, le=9223372036854775807), conn=Depends(transaction)):
    return one(conn, "SELECT id,role FROM users WHERE id=:uid", uid=x_user_id)


def staff(user=Depends(identity)):
    if user["role"] != "staff":
        raise HTTPException(403, "Требуется роль сотрудника")
    return user


def page(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
    return {"limit": limit, "offset": offset}
