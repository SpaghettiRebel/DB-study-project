SELECT u.id,u.name,count(*) AS paid_bookings,sum(m.net) AS net
FROM cinema.users u JOIN cinema.bookings b ON b.user_id=u.id JOIN cinema.booking_money m ON m.booking_id=b.id
WHERE m.net>0 GROUP BY u.id HAVING count(*)>=2 ORDER BY paid_bookings DESC,u.id;
