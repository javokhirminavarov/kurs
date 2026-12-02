ALTER TABLE alert_rules ADD COLUMN evaluation_version integer NOT NULL DEFAULT 1;
ALTER TABLE alert_rules ADD COLUMN armed boolean NOT NULL DEFAULT true;
ALTER TABLE alert_rules ADD COLUMN baseline_required boolean NOT NULL DEFAULT false;
ALTER TABLE alert_rules ADD COLUMN evidence jsonb NOT NULL DEFAULT '{}';
ALTER TABLE alert_rules ADD COLUMN last_event_at timestamptz;
ALTER TABLE alert_rules ADD COLUMN completed_at timestamptz;

-- Independent of accounts: a private bot interaction may precede Mini App login.
CREATE TABLE bot_destinations (
 telegram_id bigint PRIMARY KEY CHECK (telegram_id > 0),
 chat_id bigint NOT NULL UNIQUE CHECK (chat_id = telegram_id),
 status text NOT NULL CHECK (status IN ('available','blocked','unreachable')),
 evidence text NOT NULL, evidence_at timestamptz NOT NULL,
 update_id bigint NOT NULL, updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE telegram_updates (
 update_id bigint PRIMARY KEY, received_at timestamptz NOT NULL DEFAULT now(), outcome text NOT NULL
);
CREATE TABLE notification_events (
 id uuid PRIMARY KEY, user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE,
 kind text NOT NULL CHECK (kind IN ('threshold','digest')),
 logical_key text NOT NULL UNIQUE, rule_id uuid, rule_version integer,
 local_date date, preference_fingerprint text,
 data_mode text NOT NULL CHECK (data_mode IN ('public','synthetic')),
 payload jsonb NOT NULL, created_at timestamptz NOT NULL, expires_at timestamptz NOT NULL,
 status text NOT NULL CHECK (status IN ('pending','delivered','cancelled','skipped','failed','uncertain')),
 reason text, delivered_at timestamptz,
 CHECK ((kind='threshold' AND rule_id IS NOT NULL AND rule_version IS NOT NULL) OR
        (kind='digest' AND local_date IS NOT NULL))
);
CREATE UNIQUE INDEX digest_once_per_date ON notification_events(user_id,local_date) WHERE kind='digest';
CREATE UNIQUE INDEX threshold_one_outstanding ON notification_events(rule_id,rule_version)
 WHERE kind='threshold' AND status IN ('pending','uncertain');
CREATE TABLE notification_outbox (
 id uuid PRIMARY KEY REFERENCES notification_events ON DELETE CASCADE,
 status text NOT NULL CHECK (status IN ('pending','claimed','sending','retry','delivered','cancelled','failed','uncertain')),
 available_at timestamptz NOT NULL, lease_until timestamptz, claim_token uuid,
 worker_id uuid, attempts integer NOT NULL DEFAULT 0, message_id bigint,
 last_reason text, dry_run_at timestamptz
);
CREATE INDEX outbox_due ON notification_outbox(available_at) WHERE status IN ('pending','retry');
CREATE TABLE delivery_attempts (
 id uuid PRIMARY KEY, event_id uuid NOT NULL REFERENCES notification_events ON DELETE CASCADE,
 worker_id uuid NOT NULL, started_at timestamptz NOT NULL, finished_at timestamptz,
 outcome text NOT NULL CHECK (outcome IN ('sending','delivered','retry','failed','uncertain','dry_run')),
 reason text, message_id bigint, retry_after integer
);
CREATE TABLE worker_heartbeats (
 id uuid PRIMARY KEY, started_at timestamptz NOT NULL, heartbeat_at timestamptz NOT NULL,
 status text NOT NULL, delivery_mode text NOT NULL, last_error text
);

-- Applies to API edits and administrative SQL alike. Sending is already committed:
-- it cannot be recalled; ack still records what actually happened.
CREATE FUNCTION cancel_rule_jobs() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF TG_OP='DELETE' OR NEW.paused OR
    ROW(NEW.currency,NEW.direction,NEW.bank_id,NEW.operator,NEW.target,NEW.recurring)
      IS DISTINCT FROM ROW(OLD.currency,OLD.direction,OLD.bank_id,OLD.operator,OLD.target,OLD.recurring)
    OR (OLD.paused AND NOT NEW.paused) THEN
   UPDATE notification_events SET status='cancelled',reason='rule_changed'
    WHERE rule_id=OLD.id AND status='pending' AND id IN
      (SELECT id FROM notification_outbox WHERE status IN ('pending','retry','claimed'));
   UPDATE notification_outbox SET status='cancelled',last_reason='rule_changed'
    WHERE id IN (SELECT id FROM notification_events WHERE rule_id=OLD.id AND status='cancelled')
      AND status IN ('pending','retry','claimed');
 END IF;
 IF TG_OP='DELETE' THEN RETURN OLD; END IF;
 IF ROW(NEW.currency,NEW.direction,NEW.bank_id,NEW.operator,NEW.target,NEW.recurring)
      IS DISTINCT FROM ROW(OLD.currency,OLD.direction,OLD.bank_id,OLD.operator,OLD.target,OLD.recurring)
    OR (OLD.paused AND NOT NEW.paused) THEN
   NEW.evaluation_version := OLD.evaluation_version+1;
   NEW.armed := true; NEW.baseline_required := false; NEW.evidence := '{}';
   NEW.completed_at := NULL;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER rule_delivery_changes BEFORE UPDATE OR DELETE ON alert_rules
 FOR EACH ROW EXECUTE FUNCTION cancel_rule_jobs();

CREATE FUNCTION preference_delivery_changes() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF OLD.conditional_enabled IS DISTINCT FROM NEW.conditional_enabled THEN
   UPDATE alert_rules SET baseline_required=true WHERE user_id=NEW.user_id;
 END IF;
 UPDATE notification_events SET status='cancelled',reason='preferences_changed'
 WHERE user_id=NEW.user_id AND status='pending' AND
  ((kind='threshold' AND NOT NEW.conditional_enabled) OR
   (kind='digest' AND (NOT NEW.daily_enabled OR
    ROW(OLD.digest_currencies,OLD.delivery_time,OLD.timezone) IS DISTINCT FROM
    ROW(NEW.digest_currencies,NEW.delivery_time,NEW.timezone))))
  AND id IN (SELECT id FROM notification_outbox WHERE status IN ('pending','retry','claimed'));
 UPDATE notification_outbox SET status='cancelled',last_reason='preferences_changed'
 WHERE id IN (SELECT id FROM notification_events WHERE user_id=NEW.user_id AND status='cancelled')
 AND status IN ('pending','retry','claimed');
 RETURN NEW;
END $$;
CREATE TRIGGER preference_delivery_changes BEFORE UPDATE ON notification_preferences
 FOR EACH ROW EXECUTE FUNCTION preference_delivery_changes();
