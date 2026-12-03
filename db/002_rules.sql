SET search_path = cinema, public;
CREATE FUNCTION audit_change() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=cinema,pg_temp AS $$
BEGIN
 INSERT INTO audit_log(entity,operation,old_data,new_data) VALUES(TG_TABLE_NAME,TG_OP,to_jsonb(OLD),to_jsonb(NEW));
 RETURN NULL;
END $$;
CREATE TRIGGER booking_audit AFTER INSERT OR UPDATE OR DELETE ON bookings FOR EACH ROW EXECUTE FUNCTION audit_change();
CREATE TRIGGER payment_audit AFTER INSERT OR UPDATE OR DELETE ON payments FOR EACH ROW EXECUTE FUNCTION audit_change();

CREATE FUNCTION guard_ticket() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE showing sessions; seat_hall bigint;
BEGIN
 SELECT s.* INTO STRICT showing FROM bookings b JOIN sessions s ON s.id=b.session_id
 WHERE b.id=NEW.booking_id FOR UPDATE OF b FOR SHARE OF s;
 SELECT hall_id INTO STRICT seat_hall FROM seats WHERE id=NEW.seat_id FOR UPDATE;
 IF seat_hall<>showing.hall_id THEN RAISE EXCEPTION 'seat belongs to another hall' USING ERRCODE='23514'; END IF;
 IF NEW.status IN ('held','sold','used') AND EXISTS (
   SELECT FROM tickets t JOIN bookings b ON b.id=t.booking_id
   WHERE t.seat_id=NEW.seat_id AND b.session_id=showing.id AND t.id<>NEW.id AND t.status IN ('held','sold','used')
 ) THEN RAISE EXCEPTION 'seat already reserved' USING ERRCODE='23505'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER check_ticket BEFORE INSERT OR UPDATE ON tickets FOR EACH ROW EXECUTE FUNCTION guard_ticket();

CREATE FUNCTION guard_move() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF TG_TABLE_NAME='sessions' THEN
   IF (NEW.hall_id,NEW.movie_id) IS DISTINCT FROM (OLD.hall_id,OLD.movie_id) AND EXISTS
    (SELECT FROM bookings b JOIN tickets t ON t.booking_id=b.id WHERE b.session_id=OLD.id)
   THEN RAISE EXCEPTION 'reissue tickets before changing hall or movie' USING ERRCODE='23514'; END IF;
 ELSE
   IF EXISTS(SELECT FROM tickets WHERE seat_id=OLD.id) AND NEW IS DISTINCT FROM OLD
   THEN RAISE EXCEPTION 'cannot move a ticketed seat' USING ERRCODE='23514'; END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER guard_session BEFORE UPDATE ON sessions FOR EACH ROW EXECUTE FUNCTION guard_move();
CREATE TRIGGER guard_seat BEFORE UPDATE ON seats FOR EACH ROW EXECUTE FUNCTION guard_move();

CREATE FUNCTION guard_refund() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE charge payments; reserved numeric;
BEGIN
 IF NEW.kind='refund' THEN
   SELECT * INTO charge FROM payments WHERE id=NEW.refund_of_payment_id FOR UPDATE;
   IF NOT FOUND OR charge.booking_id<>NEW.booking_id OR charge.kind<>'charge' OR charge.status<>'succeeded'
   THEN RAISE EXCEPTION 'refund requires a successful charge for this booking' USING ERRCODE='23514'; END IF;
   SELECT coalesce(sum(amount),0) INTO reserved FROM payments WHERE refund_of_payment_id=charge.id AND id<>NEW.id AND status<>'failed';
   IF NEW.status<>'failed' AND reserved+NEW.amount>charge.amount THEN RAISE EXCEPTION 'refund exceeds charge' USING ERRCODE='23514'; END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER check_refund BEFORE INSERT OR UPDATE ON payments FOR EACH ROW EXECUTE FUNCTION guard_refund();

CREATE FUNCTION booking_total(bid bigint) RETURNS numeric LANGUAGE sql STABLE AS $$
 SELECT coalesce(sum(sale_price),0) FROM tickets WHERE booking_id=bid
$$;
CREATE FUNCTION expire_holds(show_id bigint) RETURNS void LANGUAGE plpgsql AS $$
DECLARE bid bigint;
BEGIN
 FOR bid IN SELECT id FROM bookings WHERE session_id=show_id AND status='held' AND expires_at<=clock_timestamp() ORDER BY id FOR UPDATE LOOP
   UPDATE tickets SET status='cancelled' WHERE booking_id=bid AND status='held';
   UPDATE bookings SET status='expired' WHERE id=bid;
 END LOOP;
END $$;
CREATE VIEW session_sales AS
 SELECT b.session_id, count(*) FILTER(WHERE t.status IN ('sold','used')) AS sold,
 coalesce(sum(t.sale_price) FILTER(WHERE t.status IN ('sold','used')),0) AS ticket_revenue
 FROM bookings b JOIN tickets t ON t.booking_id=b.id GROUP BY b.session_id;
CREATE VIEW booking_money AS
 SELECT booking_id, sum(CASE kind WHEN 'charge' THEN amount ELSE -amount END) AS net
 FROM payments WHERE status='succeeded' GROUP BY booking_id;
CREATE MATERIALIZED VIEW movie_totals AS
 SELECT m.id AS movie_id,m.title,coalesce(sum(ss.sold),0) AS sold
 FROM movies m LEFT JOIN sessions s ON s.movie_id=m.id LEFT JOIN session_sales ss ON ss.session_id=s.id
 GROUP BY m.id;
