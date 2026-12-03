"""Проверки моделей ввода без HTTP и базы данных."""

import pytest
from pydantic import ValidationError

from app.schemas import Movie, Refund, Reservation, Showing, User


def test_registration_normalizes():
    """Проверить нормализацию имени и адреса электронной почты."""
    user = User(name=" Анна ", email="ANNA@example.org")
    assert (user.name, user.email) == ("Анна", "anna@example.org")


@pytest.mark.parametrize(
    "data",
    [
        {"name": "", "email": "a@example.org"},
        {"name": "Анна", "email": "broken"},
        {"name": "Анна", "email": "a@example.org", "role": "staff"},
    ],
)
def test_registration_rejects(data):
    """Отклонить некорректные данные профиля и назначение роли."""
    with pytest.raises(ValidationError):
        User(**data)


@pytest.mark.parametrize("ids", [[], [0], [1, 1]])
def test_invalid_reservation(ids):
    """Отклонить пустой список мест и некорректные идентификаторы."""
    with pytest.raises(ValidationError):
        Reservation(session_id=1, seat_ids=ids)


def test_refund_has_stable_ticket_order():
    """Проверить единый порядок билетов для повторного возврата."""
    assert Refund(
        operation_key="00000000-0000-0000-0000-000000000001", ticket_ids=[4, 2]
    ).ticket_ids == [2, 4]


def test_schedule_validates_interval():
    """Отклонить сеанс с окончанием раньше начала."""
    with pytest.raises(ValidationError):
        Showing(
            movie_id=1,
            hall_id=1,
            start_time="2030-01-01T10:00Z",
            end_time="2030-01-01T09:00Z",
            base_price="300",
        )


def test_movie_validates_age():
    """Отклонить неподдерживаемый возрастной рейтинг."""
    with pytest.raises(ValidationError):
        Movie(title="Фильм", duration_minutes=120, age_rating=11)
