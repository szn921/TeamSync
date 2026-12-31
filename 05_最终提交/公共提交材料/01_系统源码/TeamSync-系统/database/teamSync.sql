PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    student_id TEXT UNIQUE,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    description TEXT,
    assignee_id INTEGER NOT NULL,
    created_by INTEGER NOT NULL,
    due_date TEXT,
    priority TEXT DEFAULT '中',
    status TEXT DEFAULT '待开始',
    progress INTEGER DEFAULT 0,
    is_revoked INTEGER NOT NULL DEFAULT 0,
    revoked_at TEXT,
    attachment_note TEXT,
    legacy_status TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (assignee_id) REFERENCES users(id),
    FOREIGN KEY (created_by) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS task_updates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    progress INTEGER NOT NULL,
    status TEXT NOT NULL,
    note TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (task_id) REFERENCES tasks(id),
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS task_comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    comment TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (task_id) REFERENCES tasks(id),
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS submissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    link TEXT,
    note TEXT,
    environment_notes TEXT,
    database_notes TEXT,
    change_points TEXT,
    known_issues TEXT,
    is_ai_generated INTEGER,
    created_at TEXT NOT NULL,
    FOREIGN KEY (task_id) REFERENCES tasks(id),
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS acceptances (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    reviewer_id INTEGER NOT NULL,
    result TEXT NOT NULL,
    comment TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (task_id) REFERENCES tasks(id),
    FOREIGN KEY (reviewer_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS issues (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    reporter_id INTEGER NOT NULL,
    handler_id INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT '待处理',
    description TEXT NOT NULL,
    resolution_note TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (task_id) REFERENCES tasks(id),
    FOREIGN KEY (reporter_id) REFERENCES users(id),
    FOREIGN KEY (handler_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS task_dependencies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    predecessor_task_id INTEGER NOT NULL,
    created_by INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(task_id, predecessor_task_id),
    CHECK(task_id <> predecessor_task_id),
    FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE,
    FOREIGN KEY (predecessor_task_id) REFERENCES tasks(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS risk_alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    risk_level TEXT NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (task_id) REFERENCES tasks(id)
);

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

CREATE TABLE IF NOT EXISTS task_attachments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    original_filename TEXT NOT NULL,
    stored_filename TEXT NOT NULL UNIQUE,
    file_size INTEGER NOT NULL,
    file_type TEXT NOT NULL,
    uploader_id INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE,
    FOREIGN KEY (uploader_id) REFERENCES users(id)
);

CREATE INDEX IF NOT EXISTS idx_task_attachments_task_id ON task_attachments(task_id);

INSERT OR IGNORE INTO users (id, name, student_id, username, password_hash, role, created_at) VALUES
    (1, '组员1', '2026001', 'member1', 'scrypt:32768:8:1$Y8MCCj8zmBicQ10c$31d106c84f455a3bd2872d8e569aca0493b7d122d19d642da0dae45a85d4d0cc2ecee17457c739c1947c8c92107f69a4930bd7a2568fc2978948e8ad95ee7a7d', '任务协调者', '2026-11-29 12:00:00'),
    (2, '组员2', '2026002', 'member2', 'scrypt:32768:8:1$Y8MCCj8zmBicQ10c$31d106c84f455a3bd2872d8e569aca0493b7d122d19d642da0dae45a85d4d0cc2ecee17457c739c1947c8c92107f69a4930bd7a2568fc2978948e8ad95ee7a7d', '普通成员', '2026-11-29 12:00:00'),
    (3, '组员3', '2026003', 'member3', 'scrypt:32768:8:1$Y8MCCj8zmBicQ10c$31d106c84f455a3bd2872d8e569aca0493b7d122d19d642da0dae45a85d4d0cc2ecee17457c739c1947c8c92107f69a4930bd7a2568fc2978948e8ad95ee7a7d', '普通成员', '2026-11-29 12:00:00'),
    (4, '组员4', '2026004', 'member4', 'scrypt:32768:8:1$Y8MCCj8zmBicQ10c$31d106c84f455a3bd2872d8e569aca0493b7d122d19d642da0dae45a85d4d0cc2ecee17457c739c1947c8c92107f69a4930bd7a2568fc2978948e8ad95ee7a7d', '普通成员', '2026-11-29 12:00:00');

INSERT OR IGNORE INTO tasks (id, title, description, assignee_id, created_by, due_date, priority, status, progress, created_at, updated_at) VALUES
    (1, '完成需求调研记录', '整理四名组员的访谈记录和真实案例。', 1, 1, '2026-12-01', '高', '进行中', 60, '2026-11-29 12:00:00', '2026-11-29 12:00:00'),
    (2, '准备系统原型界面', '设计任务看板和任务详情页的展示方式。', 2, 1, '2026-12-03', '中', '待开始', 0, '2026-11-29 12:00:00', '2026-11-29 12:00:00'),
    (3, '整理测试用例', '补充任务分配、延期、提交和验收相关测试点。', 3, 1, '2026-12-05', '中', '进行中', 40, '2026-11-29 12:00:00', '2026-11-29 12:00:00'),
    (4, '准备课程展示材料', '整理系统演示顺序和分工说明。', 4, 1, '2026-12-08', '低', '待开始', 0, '2026-11-29 12:00:00', '2026-11-29 12:00:00');

INSERT OR IGNORE INTO task_updates (id, task_id, user_id, progress, status, note, created_at) VALUES
    (1, 1, 1, 60, '进行中', '已整理前两组访谈要点，剩余记录待确认。', '2026-11-29 12:10:00'),
    (2, 3, 3, 40, '进行中', '已补充任务延期和提交相关测试点。', '2026-11-29 12:15:00');

INSERT OR IGNORE INTO task_comments (id, task_id, user_id, comment, created_at) VALUES
    (1, 1, 2, '第二位组员的访谈记录还没有拿到，可能需要今天补一次。', '2026-11-29 12:20:00');
