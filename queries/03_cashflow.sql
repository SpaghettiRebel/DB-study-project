WITH daily AS (
 SELECT (created_at AT TIME ZONE 'UTC')::date AS day,
 sum(amount) FILTER(WHERE kind='charge') AS charges,sum(amount) FILTER(WHERE kind='refund') AS refunds
 FROM cinema.payments WHERE status='succeeded' GROUP BY 1
), totals AS (
 SELECT day,coalesce(charges,0) AS charges,coalesce(refunds,0) AS refunds,
 coalesce(charges,0)-coalesce(refunds,0) AS net FROM daily
)
SELECT *,net-lag(net) OVER(ORDER BY day) AS change_since_previous_day,
 sum(net) OVER(ORDER BY day) AS running_net FROM totals ORDER BY day;
