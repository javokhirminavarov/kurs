CREATE TABLE snapshot_publications (
 snapshot_id uuid PRIMARY KEY REFERENCES snapshots,
 published_at timestamptz NOT NULL DEFAULT now()
);
CREATE TRIGGER immutable_record BEFORE UPDATE OR DELETE ON snapshot_publications
 FOR EACH ROW EXECUTE FUNCTION reject_mutation();
INSERT INTO snapshot_publications(snapshot_id) SELECT id FROM snapshots;
ALTER TABLE latest_snapshots ADD CONSTRAINT published_snapshot_fk
 FOREIGN KEY(snapshot_id) REFERENCES snapshot_publications;
CREATE FUNCTION require_unsealed_snapshot() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF EXISTS (SELECT 1 FROM snapshot_publications WHERE snapshot_id=NEW.snapshot_id) THEN
  RAISE EXCEPTION 'snapshot already sealed';
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER snapshot_sealed BEFORE INSERT ON snapshot_items
 FOR EACH ROW EXECUTE FUNCTION require_unsealed_snapshot();
ALTER TABLE source_policies ADD CONSTRAINT source_policy_pair UNIQUE(id,source_id);
ALTER TABLE sources ADD CONSTRAINT active_policy_source_fk
 FOREIGN KEY(active_policy_id,id) REFERENCES source_policies(id,source_id);
ALTER TABLE ingestion_runs ADD CONSTRAINT run_source_pair UNIQUE(id,source_id);
ALTER TABLE observations ADD CONSTRAINT observation_run_source_fk
 FOREIGN KEY(run_id,source_id) REFERENCES ingestion_runs(id,source_id);
