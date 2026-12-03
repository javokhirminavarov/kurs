CREATE TABLE branch_refresh_attempts (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 bank_id text NOT NULL REFERENCES banks,
 source_url text NOT NULL,
 retrieved_at timestamptz NOT NULL,
 status text NOT NULL CHECK (status IN ('success','failed')),
 record_count integer NOT NULL DEFAULT 0,
 error text,
 body_hash text REFERENCES raw_bodies
);
CREATE INDEX branch_refresh_latest ON branch_refresh_attempts(bank_id,retrieved_at DESC);
