SELECT s.id, m.title, h.name AS hall, s.start_time, s.end_time, s.base_price
FROM cinema.sessions s JOIN cinema.movies m ON m.id=s.movie_id JOIN cinema.halls h ON h.id=s.hall_id
WHERE s.start_time > now() ORDER BY s.start_time,s.id;
