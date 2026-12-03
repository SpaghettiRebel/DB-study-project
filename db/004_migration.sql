SET search_path=cinema,public;
-- Existing bookings receive the original sales channel during the upgrade.
ALTER TABLE bookings ADD COLUMN source text NOT NULL DEFAULT 'api' CHECK(source IN ('api','import'));
CREATE INDEX bookings_session_idx ON bookings(session_id);
CREATE INDEX tickets_seat_idx ON tickets(seat_id);
CREATE INDEX sessions_start_idx ON sessions(start_time);
CREATE INDEX bookings_user_time_idx ON bookings(user_id,created_at DESC);
CREATE INDEX payments_refund_idx ON payments(refund_of_payment_id) WHERE refund_of_payment_id IS NOT NULL;
GRANT USAGE ON SCHEMA cinema TO cinema_app;
GRANT SELECT ON users,genres,movies,movie_genres,halls,seats,sessions,bookings,tickets,payments,session_sales,booking_money,movie_totals TO cinema_app;
GRANT INSERT(name,email),UPDATE(name,email),DELETE ON users TO cinema_app;
GRANT INSERT,UPDATE,DELETE ON genres,movies,movie_genres,halls,seats,sessions TO cinema_app;
GRANT INSERT,UPDATE(status) ON bookings,tickets TO cinema_app;
GRANT INSERT ON payments TO cinema_app;
-- FOR UPDATE in the refund guard requires UPDATE on at least one column.
GRANT UPDATE(status) ON payments TO cinema_app;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA cinema TO cinema_app;
REVOKE ALL ON SEQUENCE audit_log_id_seq FROM cinema_app;
REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA cinema FROM PUBLIC;
GRANT EXECUTE ON FUNCTION booking_total(bigint),expire_holds(bigint) TO cinema_app;
