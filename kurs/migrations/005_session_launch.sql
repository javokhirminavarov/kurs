-- A non-credential digest lets an already authenticated browser reuse its live
-- session on reload of the same Mini App launch, after initData's exchange window.
ALTER TABLE sessions ADD COLUMN launch_digest text;
