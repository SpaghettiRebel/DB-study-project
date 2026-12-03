SET search_path=cinema, public;
-- Each returned ticket belongs to exactly one refund. Existing tickets stay valid.
ALTER TABLE tickets ADD COLUMN refund_payment_id bigint REFERENCES payments;
GRANT UPDATE(refund_payment_id) ON tickets TO cinema_app;
