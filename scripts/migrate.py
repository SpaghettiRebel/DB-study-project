"""Применение версионированных SQL-миграций кинотеатра."""

import os
from pathlib import Path

import psycopg
from psycopg import sql


def migrate():
    """Применить новые SQL-файлы под общей транзакционной блокировкой."""
    with psycopg.connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(4835071)")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS public.schema_versions (
                name text PRIMARY KEY
            )
            """
        )

        if not conn.execute(
            "SELECT 1 FROM pg_roles WHERE rolname='cinema_app'"
        ).fetchone():
            conn.execute(
                sql.SQL("CREATE ROLE cinema_app LOGIN PASSWORD {}").format(
                    sql.Literal(os.environ["APP_PASSWORD"])
                )
            )

        for file in sorted(Path("db").glob("*.sql")):
            if conn.execute(
                "SELECT 1 FROM public.schema_versions WHERE name=%s",
                (file.name,),
            ).fetchone():
                continue

            conn.execute(file.read_text(encoding="utf-8"))
            conn.execute(
                "INSERT INTO public.schema_versions VALUES (%s)", (file.name,)
            )


if __name__ == "__main__":
    migrate()
