WITH capacity AS (
 SELECT hall_id,count(*) AS seats FROM cinema.seats GROUP BY hall_id
), occupancy AS (
 SELECT s.id,s.movie_id,s.start_time,c.seats,coalesce(v.sold,0) AS sold
 FROM cinema.sessions s JOIN capacity c ON c.hall_id=s.hall_id
 LEFT JOIN cinema.session_sales v ON v.session_id=s.id
)
SELECT m.title,o.id AS session_id,seats,sold,round(100.0*sold/seats,2) AS occupied_pct,
 rank() OVER(PARTITION BY movie_id ORDER BY sold::numeric/seats DESC) AS position
FROM occupancy o JOIN cinema.movies m ON m.id=o.movie_id ORDER BY m.id,position,o.id;
