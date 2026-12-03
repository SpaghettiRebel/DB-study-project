SELECT c.id AS charge_id,c.booking_id,c.amount AS charged,sum(r.amount) AS refunded,
 c.amount-sum(r.amount) AS remaining
FROM cinema.payments c JOIN cinema.payments r ON r.refund_of_payment_id=c.id AND r.status='succeeded'
WHERE c.kind='charge' GROUP BY c.id ORDER BY c.id;
