CREATE TABLE analytics_settings (
 singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton),
 tracking_started_at timestamptz NOT NULL DEFAULT now()
);
INSERT INTO analytics_settings DEFAULT VALUES;
CREATE TABLE campaigns (
 code text PRIMARY KEY CHECK(code ~ '^[A-Za-z0-9_-]{1,48}$'),
 name text NOT NULL CHECK(length(name) BETWEEN 1 AND 100),
 spend numeric(16,2) CHECK(spend >= 0), currency text CHECK(currency ~ '^[A-Z]{3}$'),
 created_at timestamptz NOT NULL DEFAULT now(),
 CHECK((spend IS NULL) = (currency IS NULL))
);
CREATE TABLE acquisition_sources (
 telegram_id bigint PRIMARY KEY,
 campaign_code text REFERENCES campaigns,
 source text NOT NULL CHECK(source IN ('bot','app','existing')),
 first_seen_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE campaign_arrivals (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 telegram_id bigint NOT NULL, campaign_code text NOT NULL REFERENCES campaigns,
 channel text NOT NULL CHECK(channel IN ('bot','app')), dedup_key text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(channel,dedup_key)
);
CREATE INDEX arrivals_period ON campaign_arrivals(created_at,campaign_code,channel);
CREATE INDEX arrivals_identity ON campaign_arrivals(telegram_id,created_at DESC);
CREATE TABLE interaction_events (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE,
 kind text NOT NULL CHECK(kind IN ('app_open','interaction','bank_open','calculation','map_open','directions','notification_enabled','support_sent')),
 dedup_key uuid NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(user_id,kind,dedup_key)
);
CREATE INDEX interactions_period ON interaction_events(created_at,user_id,kind);
CREATE INDEX interactions_user ON interaction_events(user_id,created_at,kind);
CREATE INDEX users_registered ON users(created_at);
CREATE INDEX acquisitions_campaign ON acquisition_sources(campaign_code,telegram_id);
ALTER TABLE telegram_updates ADD COLUMN telegram_id bigint;
ALTER TABLE telegram_updates ADD COLUMN interaction text CHECK(interaction IN ('start','block','unblock'));
ALTER TABLE telegram_updates ADD COLUMN campaign_code text REFERENCES campaigns;
CREATE INDEX telegram_updates_period ON telegram_updates(received_at,interaction,telegram_id);
CREATE INDEX telegram_starts_identity ON telegram_updates(telegram_id,received_at DESC,update_id DESC) WHERE interaction='start';
CREATE INDEX delivery_attempts_period ON delivery_attempts(started_at,outcome);
CREATE TABLE support_conversations (
 user_id uuid PRIMARY KEY REFERENCES users ON DELETE CASCADE,
 resolved boolean NOT NULL DEFAULT false,
 updated_at timestamptz NOT NULL DEFAULT now(),
 user_read_id bigint NOT NULL DEFAULT 0, admin_read_id bigint NOT NULL DEFAULT 0
);
CREATE INDEX support_latest ON support_conversations(updated_at DESC,user_id);
CREATE TABLE support_messages (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 user_id uuid NOT NULL REFERENCES support_conversations ON DELETE CASCADE,
 sender_id uuid NOT NULL REFERENCES users,
 from_admin boolean NOT NULL,
 body text NOT NULL CHECK(length(body) BETWEEN 1 AND 2000),
 request_key uuid NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(sender_id,request_key)
);
CREATE INDEX support_thread ON support_messages(user_id,id DESC);
CREATE INDEX support_rate ON support_messages(sender_id,created_at DESC);
