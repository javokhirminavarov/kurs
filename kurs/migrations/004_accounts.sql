CREATE TABLE users (
 id uuid PRIMARY KEY, telegram_id bigint NOT NULL UNIQUE CHECK (telegram_id > 0),
 first_name text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE sessions (
 token_hash text PRIMARY KEY, user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE,
 created_at timestamptz NOT NULL DEFAULT now(), expires_at timestamptz NOT NULL,
 revoked_at timestamptz
);
CREATE INDEX sessions_user_idx ON sessions(user_id);
CREATE TABLE notification_preferences (
 user_id uuid PRIMARY KEY REFERENCES users ON DELETE CASCADE,
 daily_enabled boolean NOT NULL DEFAULT false,
 digest_currencies text[] NOT NULL DEFAULT '{USD}',
 delivery_time time NOT NULL DEFAULT '09:00', timezone text NOT NULL DEFAULT 'Asia/Tashkent',
 conditional_enabled boolean NOT NULL DEFAULT false,
 updated_at timestamptz NOT NULL DEFAULT now(),
 CHECK (cardinality(digest_currencies) BETWEEN 1 AND 8)
);
CREATE TABLE alert_rules (
 id uuid PRIMARY KEY, user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE,
 currency text NOT NULL CHECK (currency IN ('USD','EUR','RUB','GBP','CHF','JPY','KZT','CNY')),
 direction text NOT NULL CHECK (direction IN ('Sotaman','Sotib olaman')),
 bank_id text REFERENCES banks, operator text NOT NULL CHECK (operator IN ('gte','lte')),
 target numeric(38,18) NOT NULL CHECK (target > 0 AND target < 'Infinity'::numeric),
 recurring boolean NOT NULL, paused boolean NOT NULL DEFAULT false,
 created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX alert_rules_user_idx ON alert_rules(user_id);
-- Retain receipts after rule deletion: retrying an old create must never resurrect it.
CREATE TABLE rule_save_receipts (
 user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE, key uuid NOT NULL,
 request_hash text NOT NULL, rule_id uuid NOT NULL,
 PRIMARY KEY(user_id,key)
);
