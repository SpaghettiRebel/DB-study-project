SELECT s.id,m.title,s.start_time FROM cinema.sessions s JOIN cinema.movies m ON m.id=s.movie_id
WHERE s.start_time>now() AND NOT EXISTS (
 SELECT FROM cinema.bookings b JOIN cinema.tickets t ON t.booking_id=b.id
 WHERE b.session_id=s.id AND t.status IN ('sold','used')
) ORDER BY s.start_time,s.id;
