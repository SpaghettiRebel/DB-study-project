"""HTTP-доступ сотрудника к аналитическим отчётам."""

from fastapi import APIRouter, Depends

from app.infrastructure import reports
from app.infrastructure.database import transaction

from .dependencies import page, staff

router = APIRouter()


@router.get("/reports/{name}", dependencies=[Depends(staff)])
def report(name: str, paging=Depends(page), conn=Depends(transaction)):
    """Получить страницу именованного SQL-отчёта."""
    return reports.report(conn, name, paging)
