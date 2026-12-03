CREATE TABLE collection_pilots (
 id text PRIMARY KEY,
 sources text[] NOT NULL,
 cycles integer NOT NULL CHECK (cycles BETWEEN 1 AND 12),
 started_at timestamptz NOT NULL,
 deadline timestamptz NOT NULL,
 finished_at timestamptz,
 status text NOT NULL DEFAULT 'running' CHECK (status IN ('running','complete','expired')),
 heartbeat_at timestamptz NOT NULL,
 service text,
 revision text,
 publication_pending boolean NOT NULL DEFAULT true,
 last_error text
);
CREATE TABLE collection_schedule (
 pilot_id text NOT NULL REFERENCES collection_pilots,
 source_id text NOT NULL REFERENCES sources,
 completed_cycles integer NOT NULL DEFAULT 0,
 interval_seconds integer NOT NULL CHECK (interval_seconds > 0),
 due_at timestamptz NOT NULL,
 last_run_id bigint REFERENCES ingestion_runs,
 last_status text,
 PRIMARY KEY (pilot_id,source_id)
);
