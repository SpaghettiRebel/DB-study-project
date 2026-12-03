"""Сквозные сценарии зрителя и сотрудника через HTTP."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier
from uuid import uuid4

import httpx
import psycopg
import pytest


@pytest.fixture
def api():
    """Открыть HTTP-клиент для работающего экземпляра API."""
    with httpx.Client(base_url=os.environ["API_URL"], timeout=15) as client:
        yield client


STAFF = {"X-User-Id": "1"}


def create(api, path, data, headers=STAFF):
    """Отправить запрос создания и проверить ответ 201."""
    response = api.post(path, json=data, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def viewer(api):
    """Создать зрителя и вернуть заголовок его идентификации."""
    obj = create(
        api,
        "/users",
        {"name": "Зритель", "email": f"{uuid4()}@example.org"},
        {},
    )
    return {"X-User-Id": str(obj["id"])}


@pytest.fixture
def show(api):
    """Подготовить будущий показ в отдельном зале с тремя креслами."""
    hall = create(api, "/halls", {"name": str(uuid4())})["id"]
    seats = [
        create(
            api, "/seats", {"hall_id": hall, "row_number": 1, "seat_number": i}
        )["id"]
        for i in (1, 2, 3)
    ]

    start = datetime.now(timezone.utc) + timedelta(days=1)
    data = {
        "movie_id": 1,
        "hall_id": hall,
        "base_price": "350.00",
        "start_time": start.isoformat(),
        "end_time": (start + timedelta(hours=2)).isoformat(),
    }
    sid = create(api, "/sessions", data)["id"]
    return sid, seats, data


def reserve(api, sid, seats, user):
    """Оформить бронь и вернуть её идентификатор."""
    return create(
        api, "/bookings", {"session_id": sid, "seat_ids": seats}, user
    )["id"]


def test_registration_and_catalog_management(api):
    """Проверить профиль зрителя, права и CRUD каталога."""
    user = viewer(api)
    assert api.get("/users/me", headers=user).status_code == 200
    assert (
        api.put(
            "/users/me",
            headers=user,
            json={"name": "Анна", "email": f"{uuid4()}@example.org"},
        ).json()["name"]
        == "Анна"
    )
    assert (
        api.post("/genres", headers=user, json={"name": "X"}).status_code
        == 403
    )
    assert api.post("/genres", json={"name": "X"}).status_code == 422

    genre = create(api, "/genres", {"name": str(uuid4())})["id"]
    movie = {
        "title": str(uuid4()),
        "duration_minutes": 105,
        "age_rating": 6,
        "genre_ids": [genre],
    }
    mid = create(api, "/movies", movie)["id"]
    assert api.get(f"/movies/{mid}").json()["genre_ids"] == [genre]

    movie["title"] += " II"
    assert (
        api.put(f"/movies/{mid}", headers=STAFF, json=movie).json()["title"]
        == movie["title"]
    )
    assert (
        api.get(
            "/movies",
            params={
                "field": "title",
                "value": movie["title"],
                "sort": "title",
                "limit": 1,
            },
        ).json()[0]["id"]
        == mid
    )

    for route in (f"/movies/{mid}", f"/genres/{genre}"):
        assert api.delete(route, headers=STAFF).status_code == 204
        assert api.get(route).status_code == 404
    assert api.delete("/users/me", headers=user).status_code == 204


def test_cancel_and_expire(api, show):
    """Проверить освобождение мест при отмене и истечении резерва."""
    sid, seats, _ = show
    user = viewer(api)
    bid = reserve(api, sid, seats, user)
    assert api.get(f"/bookings/{bid}", headers=viewer(api)).status_code == 403
    assert (
        api.post(f"/bookings/{bid}/cancel", headers=user).json()["status"]
        == "cancelled"
    )

    with psycopg.connect() as conn:
        old = conn.execute(
            """
            INSERT INTO bookings(user_id, session_id, created_at, expires_at)
            VALUES (%s, %s, now() - interval '2 hours',
                now() - interval '1 hour')
            RETURNING id
            """,
            (int(user["X-User-Id"]), sid),
        ).fetchone()[0]
        conn.execute(
            """
            INSERT INTO tickets(booking_id, seat_id, sale_price)
            VALUES (%s, %s, 350)
            """,
            (old, seats[0]),
        )
    assert len(api.get(f"/sessions/{sid}/availability").json()) == 3
    assert (
        api.post(
            f"/bookings/{old}/pay",
            headers=user,
            json={"operation_key": str(uuid4())},
        ).status_code
        == 409
    )

    reserve(api, sid, seats, user)
    assert (
        api.get(
            "/bookings", headers=user, params={"status": "expired"}
        ).json()[0]["id"]
        == old
    )
    assert (
        api.get(f"/bookings/{old}", headers=user).json()["tickets"][0][
            "status"
        ]
        == "cancelled"
    )


def test_purchase_partial_full_refund_and_retry(api, show):
    """Проверить повтор оплаты, частичный и полный возвраты."""
    sid, seats, _ = show
    assert sid in {
        s["id"]
        for s in api.get(
            "/schedule", params={"movie_id": 1, "limit": 200}
        ).json()
    }
    user = viewer(api)
    bid = reserve(api, sid, seats[:2], user)
    path = f"/bookings/{bid}"

    key = {"operation_key": str(uuid4())}
    charge = api.post(path + "/pay", headers=user, json=key).json()
    assert float(charge["amount"]) == 700
    assert api.post(path + "/pay", headers=user, json=key).json() == charge

    ids = [t["id"] for t in api.get(path, headers=user).json()["tickets"]]
    request = {"operation_key": str(uuid4()), "ticket_ids": ids[:1]}
    refund = api.post(path + "/refunds", headers=user, json=request).json()
    assert (
        refund["refund_of_payment_id"] == charge["id"]
        and float(refund["amount"]) == 350
    )
    assert (
        api.post(path + "/refunds", headers=user, json=request).json()
        == refund
    )

    request["ticket_ids"] = ids[1:]
    assert (
        api.post(path + "/refunds", headers=user, json=request).status_code
        == 409
    )
    request["operation_key"] = str(uuid4())
    assert (
        api.post(path + "/refunds", headers=user, json=request).status_code
        == 200
    )
    assert api.get(path, headers=user).json()["status"] == "refunded"
    assert len(api.get(f"/sessions/{sid}/availability").json()) == 3


def test_reschedule_check_in_and_reports(api, show):
    """Проверить перенос, однократный проход и получение отчётов."""
    sid, seats, schedule = show
    user = viewer(api)
    bid = reserve(api, sid, seats[:1], user)
    assert (
        api.post(
            f"/bookings/{bid}/pay",
            headers=user,
            json={"operation_key": str(uuid4())},
        ).status_code
        == 200
    )
    ticket = api.get(f"/bookings/{bid}", headers=user).json()["tickets"][0][
        "id"
    ]
    assert (
        api.post(f"/tickets/{ticket}/admit", headers=STAFF).status_code == 409
    )
    assert (
        api.post("/sessions", headers=STAFF, json=schedule).status_code == 409
    )
    assert (
        api.put(
            f"/sessions/{sid}", headers=STAFF, json={**schedule, "hall_id": 2}
        ).status_code
        == 409
    )

    now = datetime.now(timezone.utc)
    schedule.update(
        start_time=(now - timedelta(minutes=2)).isoformat(),
        end_time=(now + timedelta(hours=1)).isoformat(),
    )
    assert (
        api.put(f"/sessions/{sid}", headers=STAFF, json=schedule).status_code
        == 200
    )
    assert (
        api.post(f"/tickets/{ticket}/admit", headers=STAFF).json()["status"]
        == "used"
    )
    assert (
        api.post(f"/tickets/{ticket}/admit", headers=STAFF).status_code == 409
    )

    for name in (
        "01_schedule",
        "02_occupancy",
        "03_cashflow",
        "04_unsold_shows",
        "05_repeat_viewers",
        "06_expirations",
        "07_refunds",
        "08_popularity",
    ):
        assert (
            api.get(
                "/reports/" + name, headers=STAFF, params={"limit": 2}
            ).status_code
            == 200
        )


def test_concurrent_seat_and_atomic_rollback(api, show):
    """Проверить единственного победителя и полный откат конфликта."""
    sid, seats, _ = show
    users = [viewer(api), viewer(api)]
    barrier = Barrier(2)

    def attempt(user):
        """Дождаться второго клиента и запросить спорное кресло."""
        with httpx.Client(base_url=os.environ["API_URL"]) as connection:
            barrier.wait(timeout=5)
            return connection.post(
                "/bookings",
                headers=user,
                json={"session_id": sid, "seat_ids": [seats[1]]},
            ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(attempt, users)) == [201, 409]

    before = api.get("/bookings", headers=users[0]).json()
    assert (
        api.post(
            "/bookings",
            headers=users[0],
            json={"session_id": sid, "seat_ids": seats[:2]},
        ).status_code
        == 409
    )
    assert api.get("/bookings", headers=users[0]).json() == before
    assert [
        r["id"] for r in api.get(f"/sessions/{sid}/availability").json()
    ] == [seats[0], seats[2]]


def test_batch_rollback(api):
    """Проверить откат всего пакета при ошибке одного фильма."""
    movie = {"title": str(uuid4()), "age_rating": 0, "duration_minutes": 90}
    assert (
        api.post(
            "/movies/import",
            headers=STAFF,
            json=[movie, {**movie, "genre_ids": [999999999]}],
        ).status_code
        == 409
    )
    assert not api.get(
        "/movies", params={"field": "title", "value": movie["title"]}
    ).json()
    assert len(create(api, "/movies/import", [movie])) == 1
