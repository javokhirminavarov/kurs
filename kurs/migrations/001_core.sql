CREATE TABLE banks (
 id text PRIMARY KEY, name text NOT NULL, registry jsonb NOT NULL,
 synthetic boolean NOT NULL DEFAULT false
);
CREATE TABLE sources (
 id text PRIMARY KEY, bank_id text REFERENCES banks, url text NOT NULL,
 kind text NOT NULL CHECK (kind IN ('commercial','reference')),
 synthetic boolean NOT NULL DEFAULT false,
 active_policy_id bigint,
 last_attempt timestamptz, last_http_success timestamptz, last_parse_success timestamptz,
 last_rate_change timestamptz, last_source_time text,
 failure_reason text, quarantine_reasons jsonb NOT NULL DEFAULT '[]',
 suspended boolean NOT NULL DEFAULT false, next_allowed_at timestamptz
);
CREATE TABLE source_policies (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 source_id text NOT NULL REFERENCES sources,
 version text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 decision_reason text NOT NULL,
 rules jsonb NOT NULL,
 UNIQUE (source_id, version)
);
ALTER TABLE sources ADD CONSTRAINT sources_policy_fk FOREIGN KEY (active_policy_id) REFERENCES source_policies;
CREATE TABLE raw_bodies (
 hash text PRIMARY KEY CHECK (length(hash)=64), body bytea NOT NULL
);
CREATE TABLE ingestion_runs (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 source_id text NOT NULL REFERENCES sources,
 idempotency_key text NOT NULL, input_identity text NOT NULL,
 started_at timestamptz NOT NULL, finished_at timestamptz,
 retrieved_at timestamptz, mode text NOT NULL CHECK (mode IN ('fixture','live','synthetic')),
 status text NOT NULL CHECK (status IN ('running','success','failed')),
 failure_reason text, body_hash text REFERENCES raw_bodies,
 price_hash text, observation_count integer NOT NULL DEFAULT 0,
 recovery_count integer NOT NULL DEFAULT 0,
 UNIQUE (source_id,idempotency_key)
);
CREATE TABLE ingestion_attempts (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 run_id bigint NOT NULL REFERENCES ingestion_runs,
 attempted_at timestamptz NOT NULL, http_status integer, error text,
 body_hash text REFERENCES raw_bodies, origin text NOT NULL,
 retrieved_at timestamptz
);
CREATE TABLE observations (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 run_id bigint NOT NULL REFERENCES ingestion_runs,
 source_id text NOT NULL REFERENCES sources, currency text NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
 buy numeric(38,18), sell numeric(38,18), reference numeric(38,18),
 nominal numeric(38,18), retrieved_at timestamptz NOT NULL,
 payload jsonb NOT NULL,
 UNIQUE (run_id,currency), UNIQUE (id,source_id),
 CHECK (buy > 0 AND buy < 'Infinity'::numeric),
 CHECK (sell > 0 AND sell < 'Infinity'::numeric),
 CHECK (reference > 0 AND reference < 'Infinity'::numeric),
 CHECK (nominal > 0 AND nominal < 'Infinity'::numeric)
);
CREATE INDEX observation_source_idx ON observations (source_id,run_id);
CREATE TABLE price_changes (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 source_id text NOT NULL REFERENCES sources, run_id bigint NOT NULL UNIQUE REFERENCES ingestion_runs,
 observed_at timestamptz NOT NULL, price_hash text NOT NULL
);
CREATE TABLE snapshots (
 id uuid PRIMARY KEY, mode text NOT NULL CHECK (mode IN ('public','research','synthetic')),
 created_at timestamptz NOT NULL, policy_version text NOT NULL,
 source_policies jsonb NOT NULL
);
CREATE TABLE snapshot_items (
 snapshot_id uuid NOT NULL REFERENCES snapshots,
 source_id text NOT NULL REFERENCES sources, observation_id bigint NOT NULL,
 expires_at timestamptz NOT NULL, frozen_reasons jsonb NOT NULL,
 PRIMARY KEY(snapshot_id,observation_id),
 FOREIGN KEY(observation_id,source_id) REFERENCES observations(id,source_id)
);
CREATE TABLE latest_snapshots (
 mode text PRIMARY KEY, snapshot_id uuid NOT NULL REFERENCES snapshots
);
CREATE TABLE branches (
 id text PRIMARY KEY, bank_id text NOT NULL REFERENCES banks,
 source_branch_id text, identity_basis text NOT NULL,
 city_id text, current_revision_id bigint
);
CREATE TABLE branch_revisions (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 branch_id text NOT NULL REFERENCES branches,
 fingerprint text NOT NULL, source_url text NOT NULL,
 body_hash text NOT NULL REFERENCES raw_bodies, retrieved_at timestamptz NOT NULL,
 imported_at timestamptz NOT NULL DEFAULT now(), payload jsonb NOT NULL,
 UNIQUE(branch_id,fingerprint)
);
ALTER TABLE branches ADD CONSTRAINT branches_revision_fk FOREIGN KEY (current_revision_id) REFERENCES branch_revisions;
CREATE FUNCTION reject_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'immutable % record', TG_TABLE_NAME; END $$;
DO $$ DECLARE name text; BEGIN
 FOREACH name IN ARRAY ARRAY['observations','raw_bodies','ingestion_attempts','price_changes',
                             'source_policies','snapshots','snapshot_items','branch_revisions'] LOOP
  EXECUTE format('CREATE TRIGGER immutable_record BEFORE UPDATE OR DELETE ON %I FOR EACH ROW EXECUTE FUNCTION reject_mutation()',name);
 END LOOP;
END $$;
