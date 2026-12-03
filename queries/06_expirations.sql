SELECT h.id,h.name,count(b.id) AS reservations,count(b.id) FILTER(WHERE b.status='expired'
 OR (b.status='held' AND b.expires_at<=now())) AS expired
FROM cinema.halls h LEFT JOIN cinema.sessions s ON s.hall_id=h.id LEFT JOIN cinema.bookings b ON b.session_id=s.id
GROUP BY h.id ORDER BY expired DESC,h.id;
