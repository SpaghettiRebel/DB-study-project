SELECT movie_id,title,sold,dense_rank() OVER(ORDER BY sold DESC) AS popularity
FROM cinema.movie_totals ORDER BY popularity,movie_id;
