-- Extend the existing durable queue; one notification per saved admin reply.
-- Preserve old read receipts, then track each viewed reply independently so a
-- newer page/scroll position cannot acknowledge unseen earlier replies.
ALTER TABLE support_messages ADD COLUMN user_read_at timestamptz;
UPDATE support_messages m SET user_read_at=now() FROM support_conversations c
 WHERE c.user_id=m.user_id AND m.from_admin AND m.id<=c.user_read_id;
CREATE INDEX support_unread_replies ON support_messages(user_id,id)
 WHERE from_admin AND user_read_at IS NULL;
ALTER TABLE support_messages ADD CONSTRAINT support_message_owner UNIQUE(user_id,id);
ALTER TABLE notification_events ADD COLUMN support_reply_id bigint;
ALTER TABLE notification_events ADD CONSTRAINT support_reply_owner
 FOREIGN KEY(user_id,support_reply_id) REFERENCES support_messages(user_id,id) ON DELETE CASCADE;
CREATE UNIQUE INDEX support_reply_once ON notification_events(support_reply_id)
 WHERE support_reply_id IS NOT NULL;
ALTER TABLE notification_events DROP CONSTRAINT notification_events_kind_check;
ALTER TABLE notification_events DROP CONSTRAINT notification_events_check;
ALTER TABLE notification_events ADD CONSTRAINT notification_events_kind_check
 CHECK(kind IN ('threshold','digest','support_reply'));
ALTER TABLE notification_events ADD CONSTRAINT notification_events_check CHECK (
 (kind='threshold' AND rule_id IS NOT NULL AND rule_version IS NOT NULL AND support_reply_id IS NULL) OR
 (kind='digest' AND local_date IS NOT NULL AND support_reply_id IS NULL) OR
 (kind='support_reply' AND support_reply_id IS NOT NULL AND rule_id IS NULL AND local_date IS NULL)
);
