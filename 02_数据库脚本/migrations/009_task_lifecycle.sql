PRAGMA foreign_keys = ON;

BEGIN TRANSACTION;

ALTER TABLE tasks ADD COLUMN is_revoked INTEGER NOT NULL DEFAULT 0;
ALTER TABLE tasks ADD COLUMN revoked_at TEXT;

CREATE INDEX IF NOT EXISTS idx_tasks_is_revoked ON tasks(is_revoked);

COMMIT;
