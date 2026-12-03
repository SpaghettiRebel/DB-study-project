"""Сравнение планов запросов на временном нагрузочном наборе."""

import argparse
from pathlib import Path

import psycopg

WORKLOAD = {
    "Афиша": Path("queries/01_schedule.sql").read_text(encoding="utf-8"),
    "История зрителя": """
    SELECT id, status, created_at FROM bookings WHERE user_id = 2
    ORDER BY created_at DESC LIMIT 50
    """,
    "Брони сеанса": "SELECT id,status FROM bookings WHERE session_id=1",
}


def measure(conn, query):
    """Прогреть кеш и вернуть план с фактическим временем и буферами."""
    sql = "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + query
    conn.execute(sql).fetchone()
    return conn.execute(sql).fetchone()[0][0]


def scans(plan):
    """Собрать способы доступа к данным из дерева плана."""
    result = []
    if "Scan" in plan["Node Type"]:
        result.append(
            plan["Node Type"]
            + " "
            + plan.get("Index Name", plan.get("Relation Name", ""))
        )
    for child in plan.get("Plans", []):
        result.extend(scans(child))
    return result


def main(size):
    """Сравнить запросы до и после индексации и откатить эксперимент."""
    if size < 100000:
        raise ValueError("size must be at least 100000")

    with psycopg.connect() as conn:
        conn.execute("SET search_path=cinema,public")
        hall = conn.execute(
            "INSERT INTO halls(name) VALUES ('Benchmark hall') RETURNING id"
        ).fetchone()[0]
        conn.execute(
            """
            INSERT INTO sessions(movie_id, hall_id, start_time, end_time,
                base_price)
            SELECT 1, %s, t, t + interval '1 hour', 350
            FROM generate_series(1, %s) i
            CROSS JOIN LATERAL (SELECT now() - i * interval '2 hours' AS t) d
            """,
            (hall, size),
        )
        conn.execute(
            """
            INSERT INTO bookings(
                user_id, session_id, created_at, expires_at, status, source
            )
            SELECT 2 + s.id %% 80, s.id, s.start_time - interval '2 hours',
                   s.start_time - interval '1 hour', 'expired', 'import'
            FROM sessions s WHERE hall_id = %s
            """,
            (hall,),
        )

        indexes = [
            "sessions_start_idx",
            "bookings_user_time_idx",
            "bookings_session_idx",
        ]
        definitions = [
            conn.execute(
                "SELECT pg_get_indexdef(%s::regclass)", (idx,)
            ).fetchone()[0]
            for idx in indexes
        ]

        for idx in indexes:
            conn.execute("DROP INDEX " + idx)

        conn.execute("ANALYZE sessions")
        conn.execute("ANALYZE bookings")
        before = {name: measure(conn, sql) for name, sql in WORKLOAD.items()}

        for definition in definitions:
            conn.execute(definition)

        print(
            "| Запрос | План до | мс до | Буферы до | "
            "План после | мс после | Буферы после |"
        )
        print("|---|---|---:|---:|---|---:|---:|")
        for name, sql in WORKLOAD.items():
            cells = []
            for run in (before[name], measure(conn, sql)):
                plan = run["Plan"]
                buffers = (
                    plan["Shared Hit Blocks"] + plan["Shared Read Blocks"]
                )
                cells += [
                    ", ".join(scans(plan)),
                    str(run["Execution Time"]),
                    str(buffers),
                ]

            print("| " + " | ".join([name, *cells]) + " |")

        conn.rollback()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--size", type=int, default=100000)
    main(parser.parse_args().size)
