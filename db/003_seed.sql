SET search_path=cinema, public;
INSERT INTO users(name,email,role) VALUES ('Кассир','staff@example.test','staff');
INSERT INTO users(name,email) SELECT 'Зритель '||i,'viewer'||i||'@example.test' FROM generate_series(1,80) i;
INSERT INTO halls(name) VALUES ('Большой зал'),('Малый зал');
INSERT INTO seats(hall_id,row_number,seat_number)
 SELECT h.id,r,n FROM halls h CROSS JOIN generate_series(1,5) r CROSS JOIN generate_series(1,10) n ORDER BY h.id,r,n;
INSERT INTO movies(title,duration_minutes,age_rating) VALUES ('Орбита',100,12),('Северный ветер',95,6),('Ночной рейс',110,16);
INSERT INTO genres(name) VALUES ('Фантастика'),('Приключения'),('Драма');
INSERT INTO movie_genres VALUES (1,1),(1,2),(2,2),(3,3);
INSERT INTO sessions(movie_id,hall_id,start_time,end_time,base_price)
 SELECT 1+i%3,1+i%2,t,t+interval '2 hours',300+50*(i%3)
 FROM generate_series(0,39) i CROSS JOIN LATERAL (SELECT timestamptz '2024-01-01 15:00Z'+i*interval '1 day' AS t) d ORDER BY i;
INSERT INTO sessions(movie_id,hall_id,start_time,end_time,base_price)
 VALUES(1,1,current_date+interval '1 day 18 hours',current_date+interval '1 day 20 hours',350);
INSERT INTO bookings(user_id,session_id,created_at,expires_at,status)
 SELECT 2+(s.id+n)%80,s.id,s.start_time-interval '2 hours',s.start_time-interval '1 hour',
 (CASE WHEN n%5=0 THEN 'expired' ELSE 'paid' END)::booking_status
 FROM sessions s CROSS JOIN generate_series(1,20) n WHERE s.id<=40 ORDER BY s.id,n;
INSERT INTO tickets(booking_id,seat_id,sale_price,status)
 SELECT b.id, (s.hall_id-1)*50+1+(b.id-1)%20,s.base_price,
 (CASE WHEN b.status='expired' THEN 'cancelled' WHEN b.id%7=0 THEN 'sold' ELSE 'used' END)::ticket_status
 FROM bookings b JOIN sessions s ON s.id=b.session_id;
INSERT INTO payments(booking_id,kind,operation_key,amount,status,created_at)
 SELECT b.id,'charge',md5('charge'||b.id)::uuid,t.sale_price,'succeeded',b.created_at+interval '1 minute'
 FROM bookings b JOIN tickets t ON t.booking_id=b.id WHERE b.status='paid';
REFRESH MATERIALIZED VIEW movie_totals;
