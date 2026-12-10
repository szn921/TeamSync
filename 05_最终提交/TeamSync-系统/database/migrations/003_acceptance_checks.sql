CREATE TABLE IF NOT EXISTS acceptance_checks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    acceptance_id INTEGER NOT NULL,
    task_id INTEGER NOT NULL,
    check_name TEXT NOT NULL,
    passed INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    FOREIGN KEY (acceptance_id) REFERENCES acceptances(id),
    FOREIGN KEY (task_id) REFERENCES tasks(id)
);
