CREATE TABLE collector_reviews (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 source_id text NOT NULL REFERENCES sources, reason text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TRIGGER immutable_record BEFORE UPDATE OR DELETE ON collector_reviews
 FOR EACH ROW EXECUTE FUNCTION reject_mutation();
