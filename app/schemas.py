"""Входные модели API и общие ограничения значений."""

from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=250)
]
Id = Annotated[int, Field(gt=0, le=9223372036854775807)]
Small = Annotated[int, Field(gt=0, le=32767)]
Price = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]


class Input(BaseModel):
    """Базовая модель запроса, отклоняющая неизвестные поля."""

    model_config = ConfigDict(extra="forbid")


class User(Input):
    """Данные для создания или изменения профиля зрителя."""

    name: Name
    email: EmailStr

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value):
        """Привести адрес к единому регистру перед сохранением."""
        return value.lower()


class Named(Input):
    """Имя зала или жанра."""

    name: Name


class Movie(Input):
    """Описание фильма и его жанровых связей."""

    title: Name
    duration_minutes: Small
    age_rating: Literal[0, 6, 12, 16, 18]
    genre_ids: list[Id] = Field(default_factory=list, max_length=100)


class Seat(Input):
    """Координаты кресла в конкретном зале."""

    hall_id: Id
    row_number: Small
    seat_number: Small


class Showing(Input):
    """Время, зал и базовая стоимость показа."""

    movie_id: Id
    hall_id: Id
    start_time: AwareDatetime
    end_time: AwareDatetime
    base_price: Price

    @model_validator(mode="after")
    def ordered(self):
        """Проверить, что показ заканчивается после начала."""
        if self.end_time <= self.start_time:
            raise ValueError("end_time must follow start_time")
        return self


class Reservation(Input):
    """Места, резервируемые вместе на одном сеансе."""

    session_id: Id
    seat_ids: list[Id] = Field(min_length=1, max_length=100)

    @field_validator("seat_ids")
    @classmethod
    def distinct(cls, values):
        """Проверить уникальность выбранных кресел."""
        return distinct_ids(values)


def distinct_ids(values):
    """Отклонить повторы и вернуть стабильный порядок идентификаторов."""
    if len(set(values)) != len(values):
        raise ValueError("duplicate IDs")
    return sorted(values)


class Operation(Input):
    """Ключ для повторного запроса финансовой операции."""

    operation_key: UUID


class Refund(Operation):
    """Билеты, возвращаемые одной финансовой операцией."""

    ticket_ids: list[Id] = Field(min_length=1, max_length=100)
    _distinct = field_validator("ticket_ids")(distinct_ids)
