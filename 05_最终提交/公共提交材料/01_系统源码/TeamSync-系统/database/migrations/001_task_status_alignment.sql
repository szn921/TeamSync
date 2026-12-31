ALTER TABLE tasks ADD COLUMN legacy_status TEXT;

UPDATE tasks
SET legacy_status = status;

UPDATE tasks
SET status = CASE status
    WHEN '未开始' THEN '待开始'
    WHEN '进行中' THEN '进行中'
    WHEN '待验收' THEN '已完成'
    WHEN '已完成' THEN '已完成'
    WHEN '已验收' THEN '已验收'
    WHEN '待修改' THEN '进行中'
    WHEN '已取消' THEN '待开始'
    ELSE status
END;
