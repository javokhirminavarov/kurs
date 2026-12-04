-- Preserve existing attribution and metadata; never seed advertising campaigns.
ALTER TABLE campaigns DROP CONSTRAINT campaigns_code_check;
ALTER TABLE campaigns ADD CONSTRAINT campaigns_code_check CHECK(code ~ '^[A-Za-z0-9_-]{1,64}$');
ALTER TABLE campaign_arrivals ADD COLUMN is_returning boolean;
ALTER TABLE analytics_settings ADD COLUMN campaign_metrics_started_at timestamptz NOT NULL DEFAULT now();

-- A conversion is a recorded successful off-to-on transition, not current state.
-- Earlier combined notification events cannot establish which setting was enabled.
CREATE TABLE notification_enablements (
 user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE,
 kind text NOT NULL CHECK(kind IN ('daily','conditional')),
 first_enabled_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(user_id,kind)
);
CREATE INDEX campaign_arrivals_report ON campaign_arrivals(campaign_code,created_at,telegram_id);
