"""Прикладные операции пакетной загрузки каталога."""

from app.domain.errors import InvalidInput
from app.infrastructure import catalog


def import_movies(conn, movies):
    """Проверить размер пакета и сохранить фильмы в общей транзакции."""
    if not 1 <= len(movies) <= 1000:
        raise InvalidInput("Пакет должен содержать от 1 до 1000 фильмов")
    return [catalog.save(conn, "movies", movie) for movie in movies]
