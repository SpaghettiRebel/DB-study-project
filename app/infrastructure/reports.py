"""Выполнение аналитических запросов из каталога queries."""

from pathlib import Path

from app.domain.errors import NotFound

from .database import rows

REPORTS = {
    p.stem: p.read_text(encoding="utf-8").strip().removesuffix(";")
    for p in (Path(__file__).resolve().parents[2] / "queries").glob("*.sql")
}


def report(conn, name, paging):
    """Выполнить известный SQL-отчёт с заданными границами страницы."""
    if name not in REPORTS:
        raise NotFound("Отчёт не найден")
    return rows(conn, REPORTS[name] + " LIMIT :limit OFFSET :offset", **paging)
