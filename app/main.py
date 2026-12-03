"""Точка входа FastAPI для сервиса кинотеатра."""

from fastapi import FastAPI
from sqlalchemy.exc import DBAPIError

from app.api import bookings, catalog, reports, users
from app.api.errors import database_error, domain_error
from app.domain.errors import DomainError

app = FastAPI(title="Кинотеатр", version="1.0")
app.add_exception_handler(DBAPIError, database_error)
app.add_exception_handler(DomainError, domain_error)

for router in (catalog.router, bookings.router, users.router, reports.router):
    app.include_router(router)
