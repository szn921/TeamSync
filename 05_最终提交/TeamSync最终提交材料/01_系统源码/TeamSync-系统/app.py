from datetime import date, timedelta
from functools import wraps
from pathlib import Path
import uuid
import os
import sqlite3

from flask import (
    Flask,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    send_file,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "database", "teamSync.db")
SCHEMA_PATH = os.path.join(BASE_DIR, "database", "teamSync.sql")
UPLOAD_ROOT = os.path.join(BASE_DIR, "database", "uploads")

app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, "templates"),
    static_folder=os.path.join(BASE_DIR, "static"),
)
app.secret_key = "team-sync-course-project-key"
app.config["MAX_CONTENT_LENGTH"] = 32 * 1024 * 1024
TASK_STATUSES = ("待开始", "进行中", "已完成", "已验收")
TASK_STATUS_PROGRESS_RULES = {
    "待开始": (0, 0),
    "进行中": (1, 99),
    "已完成": (100, 100),
    "已验收": (100, 100),
}
ACCEPTANCE_CHECKS = ("能否运行", "能否部署", "数据是否正确", "安全性检查")
ISSUE_STATUSES = ("待处理", "处理中", "已解决")
ALLOWED_ATTACHMENT_EXTENSIONS = {".pdf", ".doc", ".docx", ".txt"}
MAX_ATTACHMENT_SIZE = 10 * 1024 * 1024


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_error):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def query_db(query, args=(), one=False):
    cursor = get_db().execute(query, args)
    rows = cursor.fetchall()
    cursor.close()
    if one:
        return rows[0] if rows else None
    return rows


def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    if os.path.exists(DB_PATH):
        return
    with open(SCHEMA_PATH, "r", encoding="utf-8") as file:
        script = file.read()
    connection = sqlite3.connect(DB_PATH)
    connection.executescript(script)
    connection.commit()
    connection.close()


def login_required(view):
    @wraps(view)
    def wrapped_view(**kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return view(**kwargs)

    return wrapped_view


def current_user():
    if "user_id" not in session:
        return None
    return query_db("SELECT * FROM users WHERE id = ?", (session["user_id"],), one=True)


def refresh_risk_alerts():
    today = date.today()
    two_days_later = (today + timedelta(days=2)).isoformat()
    five_days_later = (today + timedelta(days=5)).isoformat()
    today_text = today.isoformat()
    tasks = query_db(
        """
        SELECT * FROM tasks
        WHERE status NOT IN ('已完成', '已验收') AND is_revoked = 0
        """
    )
    connection = get_db()
    connection.execute("DELETE FROM risk_alerts")
    for task in tasks:
        due_date = task["due_date"] or ""
        progress = task["progress"] or 0
        if due_date and due_date < today_text:
            risk_level = "高"
            reason = f"任务已延期，截止日期为 {due_date}"
        elif due_date and due_date <= two_days_later and progress < 80:
            risk_level = "中"
            reason = f"距截止日期不足 2 天，当前进度 {progress}%"
        elif due_date and due_date <= five_days_later and progress < 50:
            risk_level = "低"
            reason = f"距截止日期不足 5 天，当前进度 {progress}%"
        else:
            continue
        connection.execute(
            "INSERT INTO risk_alerts (task_id, risk_level, reason, created_at) VALUES (?, ?, ?, ?)",
            (task["id"], risk_level, reason, datetime_now()),
        )
    connection.commit()
    return query_db(
        """
        SELECT ra.id, ra.task_id, ra.risk_level, ra.reason, t.title
        FROM risk_alerts ra
        LEFT JOIN tasks t ON t.id = ra.task_id
        ORDER BY CASE ra.risk_level WHEN '高' THEN 1 WHEN '中' THEN 2 ELSE 3 END,
                 t.due_date
        """
    )


def datetime_now():
    from datetime import datetime

    return datetime.now().isoformat(timespec="seconds")


def task_status_progress_error(status, raw_progress):
    if status not in TASK_STATUSES:
        return "任务状态无效。"
    try:
        progress = int(raw_progress)
    except (TypeError, ValueError):
        return "任务进度必须是 0 到 100 的整数。"
    if progress < 0 or progress > 100:
        return "任务进度必须在 0 到 100 之间。"
    minimum, maximum = TASK_STATUS_PROGRESS_RULES[status]
    if progress < minimum or progress > maximum:
        if status == "待开始":
            return "待开始任务的进度必须为 0%。"
        if status == "进行中":
            return "进行中任务的进度必须在 1% 到 99% 之间。"
        return "已完成或已验收任务的进度必须为 100%。"
    return None


def task_related_counts(task_id):
    counts = {}
    queries = {
        "成果提交": "SELECT COUNT(*) FROM submissions WHERE task_id = ?",
        "问题反馈": "SELECT COUNT(*) FROM issues WHERE task_id = ?",
        "验收记录": "SELECT COUNT(*) FROM acceptances WHERE task_id = ?",
        "附件": "SELECT COUNT(*) FROM task_attachments WHERE task_id = ?",
        "进度记录": "SELECT COUNT(*) FROM task_updates WHERE task_id = ?",
        "评论": "SELECT COUNT(*) FROM task_comments WHERE task_id = ?",
        "依赖关系": """
            SELECT COUNT(*) FROM task_dependencies
            WHERE task_id = ? OR predecessor_task_id = ?
        """,
    }
    for label, query in queries.items():
        args = (task_id, task_id) if "predecessor_task_id" in query else (task_id,)
        counts[label] = query_db(query, args, one=True)[0]
    return counts


def parse_predecessor_ids(raw_ids):
    ids = []
    for raw_id in raw_ids:
        try:
            predecessor_id = int(raw_id)
        except (TypeError, ValueError):
            continue
        if predecessor_id > 0 and predecessor_id not in ids:
            ids.append(predecessor_id)
    return ids


def predecessor_ids_error(task_id, predecessor_ids):
    if not predecessor_ids:
        return None
    if task_id is not None and task_id in predecessor_ids:
        return "不能将任务自身设置为前置任务。"
    placeholders = ",".join("?" for _ in predecessor_ids)
    rows = query_db(
        f"SELECT id FROM tasks WHERE id IN ({placeholders})",
        tuple(predecessor_ids),
    )
    existing_ids = {row["id"] for row in rows}
    if set(predecessor_ids) != existing_ids:
        return "前置任务不存在，不能保存。"
    if task_id is not None and dependency_cycle_exists(task_id, predecessor_ids):
        return "不能形成直接或间接循环依赖。"
    return None


def dependency_cycle_exists(task_id, predecessor_ids):
    rows = query_db(
        """
        SELECT task_id, predecessor_task_id
        FROM task_dependencies
        """
    )
    graph = {}
    for row in rows:
        graph.setdefault(row["task_id"], set()).add(row["predecessor_task_id"])
    for predecessor_id in predecessor_ids:
        visited = set()
        stack = [predecessor_id]
        while stack:
            current_id = stack.pop()
            if current_id == task_id:
                return True
            if current_id in visited:
                continue
            visited.add(current_id)
            stack.extend(graph.get(current_id, ()))
    return False


def replace_task_dependencies(db, task_id, predecessor_ids, user_id):
    db.execute("DELETE FROM task_dependencies WHERE task_id = ?", (task_id,))
    for predecessor_id in predecessor_ids:
        db.execute(
            """
            INSERT INTO task_dependencies (
                task_id, predecessor_task_id, created_by, created_at
            )
            VALUES (?, ?, ?, ?)
            """,
            (task_id, predecessor_id, user_id, datetime_now()),
        )


def attachment_path(attachment):
    stored_filename = attachment["stored_filename"]
    if not stored_filename or os.path.basename(stored_filename) != stored_filename:
        abort(404)
    return os.path.join(
        UPLOAD_ROOT,
        str(attachment["task_id"]),
        stored_filename,
    )


@app.route("/")
def index():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        identifier = request.form.get("identifier", "").strip()
        password = request.form.get("password", "")
        user = query_db(
            "SELECT * FROM users WHERE username = ? OR student_id = ?",
            (identifier, identifier),
            one=True,
        )
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            session["user_role"] = user["role"]
            return redirect(url_for("dashboard"))
        error = "用户名/学号或密码不正确。"
    return render_template("login.html", error=error)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    error = None
    form_values = {"username": "", "name": ""}
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        name = request.form.get("name", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        form_values = {"username": username, "name": name}
        if not username:
            error = "请填写用户名。"
        elif len(username) < 3 or len(username) > 32:
            error = "用户名长度应为 3 到 32 个字符。"
        elif not name:
            error = "请填写姓名。"
        elif not password:
            error = "请填写密码。"
        elif len(password) < 6:
            error = "密码长度不能少于 6 位。"
        elif password != confirm_password:
            error = "两次输入的密码不一致。"
        elif query_db(
            "SELECT id FROM users WHERE username = ?",
            (username,),
            one=True,
        ):
            error = "用户名已存在。"
        else:
            db = get_db()
            db.execute(
                """
                INSERT INTO users (name, student_id, username, password_hash, role, created_at)
                VALUES (?, NULL, ?, ?, '普通成员', ?)
                """,
                (name, username, generate_password_hash(password), datetime_now()),
            )
            db.commit()
            flash("注册成功，请使用新账号登录。")
            return redirect(url_for("login"))
    return render_template(
        "register.html",
        error=error,
        form_values=form_values,
    )


@app.route("/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    error = None
    if request.method == "POST":
        current_password = request.form.get("current_password", "")
        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")
        user = query_db(
            "SELECT * FROM users WHERE id = ?",
            (session["user_id"],),
            one=True,
        )
        if not user or not check_password_hash(user["password_hash"], current_password):
            error = "当前密码不正确。"
        elif not new_password:
            error = "请填写新密码。"
        elif len(new_password) < 6:
            error = "新密码长度不能少于 6 位。"
        elif new_password != confirm_password:
            error = "两次输入的新密码不一致。"
        elif new_password == current_password:
            error = "新密码不能与当前密码相同。"
        else:
            db = get_db()
            db.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (generate_password_hash(new_password), session["user_id"]),
            )
            db.commit()
            flash("密码修改成功。")
            return redirect(url_for("dashboard"))
    return render_template("change_password.html", error=error)


@app.route("/dashboard")
@login_required
def dashboard():
    user = current_user()
    assignee = request.args.get("assignee", "")
    tasks = query_db(
        """
        SELECT t.*, u.name AS assignee_name
        FROM tasks t
        LEFT JOIN users u ON u.id = t.assignee_id
        WHERE t.is_revoked = 0
        ORDER BY t.due_date, t.id
        """
    )
    if assignee:
        tasks = [task for task in tasks if str(task["assignee_id"]) == assignee]
    my_tasks = [task for task in tasks if task["assignee_id"] == user["id"]]
    total_tasks = len(tasks)
    status_counts = {status: 0 for status in TASK_STATUSES}
    for task in tasks:
        if task["status"] in status_counts:
            status_counts[task["status"]] += 1
    overdue = sum(
        1
        for task in tasks
        if task["due_date"]
        and task["due_date"] < date.today().isoformat()
        and task["status"] not in ("已完成", "已验收")
    )
    alerts = refresh_risk_alerts()
    recent_submissions = query_db(
        """
        SELECT s.*, t.title AS task_title, u.name AS submitter_name
        FROM submissions s
        LEFT JOIN tasks t ON t.id = s.task_id
        LEFT JOIN users u ON u.id = s.user_id
        ORDER BY s.created_at DESC
        LIMIT 5
        """
    )
    users = query_db("SELECT id, name FROM users ORDER BY id")
    return render_template(
        "dashboard.html",
        user=user,
        tasks=tasks,
        my_tasks=my_tasks,
        total_tasks=total_tasks,
        status_counts=status_counts,
        overdue=overdue,
        assignee=assignee,
        users=users,
        alerts=alerts,
        recent_submissions=recent_submissions,
    )


@app.route("/tasks")
@login_required
def tasks():
    status = request.args.get("status", "")
    assignee = request.args.get("assignee", "")
    view = request.args.get("view", "")
    sql = """
        SELECT t.*, u.name AS assignee_name, c.name AS creator_name
        FROM tasks t
        LEFT JOIN users u ON u.id = t.assignee_id
        LEFT JOIN users c ON c.id = t.created_by
    """
    conditions = []
    params = []
    if view == "revoked":
        conditions.append("t.is_revoked = 1")
    else:
        conditions.append("t.is_revoked = 0")
    if status:
        conditions.append("t.status = ?")
        params.append(status)
    if assignee:
        conditions.append("t.assignee_id = ?")
        params.append(assignee)
    if conditions:
        sql += " WHERE " + " AND ".join(conditions)
    sql += " ORDER BY t.due_date, t.id"
    task_rows = query_db(sql, tuple(params))
    users = query_db("SELECT id, name FROM users ORDER BY id")
    return render_template(
        "tasks.html",
        tasks=task_rows,
        users=users,
        status=status,
        assignee=assignee,
        view=view,
    )


@app.route("/tasks/new", methods=["GET", "POST"])
@login_required
def task_new():
    users = query_db("SELECT id, name FROM users ORDER BY id")
    available_tasks = query_db(
        """
        SELECT id, title, status, due_date FROM tasks
        WHERE is_revoked = 0
        ORDER BY due_date, id
        """
    )
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        assignee_id = request.form.get("assignee_id", "")
        due_date = request.form.get("due_date", "")
        priority = request.form.get("priority", "中")
        attachment_note = request.form.get("attachment_note", "").strip() or None
        predecessor_ids = parse_predecessor_ids(request.form.getlist("predecessor_ids"))
        error = None
        assignee_id_value = None
        if not title:
            error = "请填写任务名称。"
        elif not assignee_id:
            error = "请选择任务负责人。"
        elif not assignee_id.isdigit() or int(assignee_id) <= 0:
            error = "任务负责人无效。"
        elif not due_date:
            error = "请选择截止日期。"
        else:
            assignee_id_value = int(assignee_id)
            error = predecessor_ids_error(None, predecessor_ids)
        if error is None:
            try:
                date.fromisoformat(due_date)
            except ValueError:
                error = "截止日期格式无效。"
        if error is None:
            assignee = query_db(
                "SELECT id FROM users WHERE id = ?",
                (assignee_id_value,),
                one=True,
            )
            if assignee is None:
                error = "任务负责人无效。"
        if error:
            flash(error)
            form_task = {
                "title": title,
                "description": description,
                "assignee_id": assignee_id_value or assignee_id,
                "due_date": due_date,
                "priority": priority,
                "attachment_note": attachment_note or "",
            }
            return render_template(
                "task_form.html",
                task=form_task,
                users=users,
                available_tasks=available_tasks,
                selected_predecessor_ids=predecessor_ids,
            )
        else:
            db = get_db()
            cursor = db.execute(
                """
                INSERT INTO tasks
                    (title, description, assignee_id, created_by, due_date, priority,
                     status, progress, attachment_note, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, '待开始', 0, ?, ?, ?)
                """,
                (
                    title,
                    description,
                    assignee_id_value,
                    session["user_id"],
                    due_date,
                    priority,
                    attachment_note,
                    datetime_now(),
                    datetime_now(),
                ),
            )
            task_id = cursor.lastrowid
            replace_task_dependencies(db, task_id, predecessor_ids, session["user_id"])
            db.commit()
            flash("任务已创建。")
            return redirect(url_for("task_detail", task_id=task_id))
    return render_template(
        "task_form.html",
        task=None,
        users=users,
        available_tasks=available_tasks,
        selected_predecessor_ids=[],
    )


@app.route("/tasks/<int:task_id>")
@login_required
def task_detail(task_id):
    task = query_db(
        """
        SELECT t.*, u.name AS assignee_name, c.name AS creator_name
        FROM tasks t
        LEFT JOIN users u ON u.id = t.assignee_id
        LEFT JOIN users c ON c.id = t.created_by
        WHERE t.id = ?
        """,
        (task_id,),
        one=True,
    )
    if task is None:
        abort(404)
    can_update_status = (
        task["assignee_id"] == session["user_id"]
        and not task["is_revoked"]
        and task["status"] != "已验收"
    )
    can_manage_task = task["created_by"] == session["user_id"]
    can_accept_task = (
        task["status"] == "已完成"
        and not task["is_revoked"]
    )
    predecessors = query_db(
        """
        SELECT td.id,
               p.id AS predecessor_id,
               p.title,
               p.status,
               p.due_date
        FROM task_dependencies td
        LEFT JOIN tasks p ON p.id = td.predecessor_task_id
        WHERE td.task_id = ?
        ORDER BY p.due_date, p.id
        """,
        (task_id,),
    )
    # 模板中的 urlize 过滤器会转义用户输入，仅为 http/https 等安全协议生成链接。
    updates = query_db(
        """
        SELECT tu.*, u.name AS user_name
        FROM task_updates tu
        LEFT JOIN users u ON u.id = tu.user_id
        WHERE tu.task_id = ?
        ORDER BY tu.created_at DESC
        """,
        (task_id,),
    )
    comments = query_db(
        """
        SELECT tc.*, u.name AS user_name
        FROM task_comments tc
        LEFT JOIN users u ON u.id = tc.user_id
        WHERE tc.task_id = ?
        ORDER BY tc.created_at DESC
        """,
        (task_id,),
    )
    issues = query_db(
        """
        SELECT i.*,
               r.name AS reporter_name,
               h.name AS handler_name
        FROM issues i
        LEFT JOIN users r ON r.id = i.reporter_id
        LEFT JOIN users h ON h.id = i.handler_id
        WHERE i.task_id = ?
        ORDER BY i.created_at DESC, i.id DESC
        """,
        (task_id,),
    )
    users = query_db("SELECT id, name FROM users ORDER BY id")
    submissions = query_db(
        """
        SELECT s.*, u.name AS user_name
        FROM submissions s
        LEFT JOIN users u ON u.id = s.user_id
        WHERE s.task_id = ?
        ORDER BY s.created_at DESC
        """,
        (task_id,),
    )
    acceptances = query_db(
        """
        SELECT a.*, u.name AS reviewer_name
        FROM acceptances a
        LEFT JOIN users u ON u.id = a.reviewer_id
        WHERE a.task_id = ?
        ORDER BY a.created_at DESC
        """,
        (task_id,),
    )
    acceptance_check_rows = query_db(
        """
        SELECT *
        FROM acceptance_checks
        WHERE task_id = ?
        ORDER BY acceptance_id, id
        """,
        (task_id,),
    )
    acceptance_checks_by_id = {}
    for check in acceptance_check_rows:
        acceptance_checks_by_id.setdefault(check["acceptance_id"], []).append(check)
    available_tasks = query_db(
        "SELECT id, title, status, due_date FROM tasks WHERE id != ? ORDER BY due_date, id",
        (task_id,),
    )
    selected_predecessor_rows = query_db(
        "SELECT predecessor_task_id FROM task_dependencies WHERE task_id = ?",
        (task_id,),
    )
    selected_predecessor_ids = [row["predecessor_task_id"] for row in selected_predecessor_rows]
    attachments = query_db(
        """
        SELECT a.*, u.name AS uploader_name
        FROM task_attachments a
        LEFT JOIN users u ON u.id = a.uploader_id
        WHERE a.task_id = ?
        ORDER BY a.created_at DESC, a.id DESC
        """,
        (task_id,),
    )
    return render_template(
        "task_detail.html",
        task=task,
        can_update_status=can_update_status,
        can_manage_task=can_manage_task,
        can_accept_task=can_accept_task,
        predecessors=predecessors,
        updates=updates,
        comments=comments,
        issues=issues,
        users=users,
        available_tasks=available_tasks,
        selected_predecessor_ids=selected_predecessor_ids,
        submissions=submissions,
        acceptances=acceptances,
        acceptance_checks_by_id=acceptance_checks_by_id,
        attachments=attachments,
    )


@app.route("/tasks/<int:task_id>/attachments/upload", methods=["POST"])
@login_required
def attachment_upload(task_id):
    task = query_db("SELECT id FROM tasks WHERE id = ?", (task_id,), one=True)
    if task is None:
        abort(404)
    if request.form.get("source") == "submissions":
        return_target = url_for("submission_task", task_id=task_id) + "#attachments"
    else:
        return_target = url_for("task_detail", task_id=task_id) + "#attachments"

    files = [file for file in request.files.getlist("attachments") if file and file.filename]
    if not files:
        flash("请选择至少一个要上传的附件。")
        return redirect(return_target)

    uploaded_count = 0
    for file in files:
        original_filename = os.path.basename(file.filename).replace("\x00", "").strip()
        extension = os.path.splitext(original_filename)[1].lower()
        if not original_filename:
            flash("附件文件名无效。")
            continue
        if extension not in ALLOWED_ATTACHMENT_EXTENSIONS:
            flash(f"不支持的附件类型：{original_filename}。仅支持 PDF、DOC、DOCX、TXT。")
            continue
        file.seek(0, os.SEEK_END)
        file_size = file.tell()
        file.seek(0)
        if file_size <= 0:
            flash(f"附件内容为空：{original_filename}。")
            continue
        if file_size > MAX_ATTACHMENT_SIZE:
            flash(f"附件超过 10MB 大小限制：{original_filename}。")
            continue

        stored_filename = f"{uuid.uuid4().hex}{extension}"
        upload_dir = os.path.join(UPLOAD_ROOT, str(task_id))
        os.makedirs(upload_dir, exist_ok=True)
        stored_path = os.path.join(upload_dir, stored_filename)
        try:
            file.save(stored_path)
        except OSError:
            flash(f"附件保存失败：{original_filename}。")
            continue

        db = get_db()
        db.execute(
            """
            INSERT INTO task_attachments (
                task_id, original_filename, stored_filename, file_size,
                file_type, uploader_id, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                task_id,
                original_filename,
                stored_filename,
                file_size,
                extension.lstrip("."),
                session["user_id"],
                datetime_now(),
            ),
        )
        uploaded_count += 1

    if uploaded_count:
        get_db().commit()
        flash(f"成功上传 {uploaded_count} 个附件。")
    return redirect(return_target)


@app.route("/attachments/<int:attachment_id>/download")
@login_required
def attachment_download(attachment_id):
    attachment = query_db("SELECT * FROM task_attachments WHERE id = ?", (attachment_id,), one=True)
    if attachment is None:
        abort(404)
    file_path = attachment_path(attachment)
    if not os.path.isfile(file_path):
        flash("附件文件不存在或已被移动。")
        return redirect(url_for("task_detail", task_id=attachment["task_id"]) + "#attachments")
    return send_file(file_path, as_attachment=True, download_name=attachment["original_filename"])


@app.route("/attachments/<int:attachment_id>/delete", methods=["POST"])
@login_required
def attachment_delete(attachment_id):
    attachment = query_db("SELECT * FROM task_attachments WHERE id = ?", (attachment_id,), one=True)
    if attachment is None:
        abort(404)
    if request.form.get("source") == "submissions":
        return_target = url_for("submission_task", task_id=attachment["task_id"]) + "#attachments"
    else:
        return_target = url_for("task_detail", task_id=attachment["task_id"]) + "#attachments"
    file_path = attachment_path(attachment)
    try:
        if os.path.isfile(file_path):
            os.remove(file_path)
        task_upload_dir = os.path.dirname(file_path)
        if os.path.isdir(task_upload_dir) and not os.listdir(task_upload_dir):
            os.rmdir(task_upload_dir)
    except OSError:
        flash("附件删除失败，请稍后重试。")
        return redirect(return_target)

    db = get_db()
    db.execute("DELETE FROM task_attachments WHERE id = ?", (attachment_id,))
    db.commit()
    flash("附件已删除。")
    return redirect(return_target)


@app.route("/submissions")
@login_required
def submissions():
    tasks = query_db(
        """
        SELECT t.id, t.title, t.status, t.due_date, u.name AS assignee_name,
               COUNT(s.id) AS submission_count,
               MAX(s.created_at) AS latest_submission_at
        FROM tasks t
        LEFT JOIN users u ON u.id = t.assignee_id
        LEFT JOIN submissions s ON s.task_id = t.id
        WHERE t.is_revoked = 0
        GROUP BY t.id, t.title, t.status, t.due_date, u.name
        ORDER BY t.due_date, t.id
        """
    )
    recent_submissions = query_db(
        """
        SELECT s.id, s.title, s.created_at, t.id AS task_id, t.title AS task_title,
               u.name AS submitter_name
        FROM submissions s
        LEFT JOIN tasks t ON t.id = s.task_id
        LEFT JOIN users u ON u.id = s.user_id
        ORDER BY s.created_at DESC
        LIMIT 10
        """
    )
    return render_template("submissions.html", tasks=tasks, recent_submissions=recent_submissions)


@app.route("/submissions/<int:task_id>")
@login_required
def submission_task(task_id):
    task = query_db(
        """
        SELECT t.*, u.name AS assignee_name, c.name AS creator_name
        FROM tasks t
        LEFT JOIN users u ON u.id = t.assignee_id
        LEFT JOIN users c ON c.id = t.created_by
        WHERE t.id = ?
        """,
        (task_id,),
        one=True,
    )
    if task is None:
        abort(404)
    submissions = query_db(
        """
        SELECT s.*, u.name AS user_name
        FROM submissions s
        LEFT JOIN users u ON u.id = s.user_id
        WHERE s.task_id = ?
        ORDER BY s.created_at DESC
        """,
        (task_id,),
    )
    attachments = query_db(
        """
        SELECT a.*, u.name AS uploader_name
        FROM task_attachments a
        LEFT JOIN users u ON u.id = a.uploader_id
        WHERE a.task_id = ?
        ORDER BY a.created_at DESC, a.id DESC
        """,
        (task_id,),
    )
    return render_template(
        "submission_task.html",
        task=task,
        submissions=submissions,
        attachments=attachments,
    )


@app.route("/tasks/<int:task_id>/edit", methods=["GET", "POST"])
@login_required
def task_edit(task_id):
    task = query_db("SELECT * FROM tasks WHERE id = ?", (task_id,), one=True)
    if task is None:
        abort(404)
    users = query_db("SELECT id, name FROM users ORDER BY id")
    available_tasks = query_db(
        """
        SELECT id, title, status, due_date FROM tasks
        WHERE id != ? AND is_revoked = 0
        ORDER BY due_date, id
        """,
        (task_id,),
    )
    selected_predecessor_rows = query_db(
        "SELECT predecessor_task_id FROM task_dependencies WHERE task_id = ?",
        (task_id,),
    )
    selected_predecessor_ids = [row["predecessor_task_id"] for row in selected_predecessor_rows]
    if request.method == "POST":
        if task["is_revoked"]:
            flash("已撤销任务不能编辑。")
            return redirect(url_for("task_detail", task_id=task_id))
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        assignee_id = request.form.get("assignee_id", "")
        due_date = request.form.get("due_date", "")
        priority = request.form.get("priority", "中")
        attachment_note = request.form.get("attachment_note", "").strip() or None
        predecessor_ids = parse_predecessor_ids(request.form.getlist("predecessor_ids"))
        if task["status"] == "已验收":
            status = task["status"]
            progress = task["progress"]
        else:
            status = request.form.get("status", task["status"]).strip()
            progress = request.form.get("progress", task["progress"]).strip()
        error = None
        if not title:
            error = "请填写任务名称。"
        elif not assignee_id:
            error = "请选择任务负责人。"
        elif not assignee_id.isdigit() or int(assignee_id) <= 0:
            error = "任务负责人无效。"
        elif not due_date:
            error = "请选择截止日期。"
        elif task["status"] != "已验收" and status == "已验收":
            error = "已验收状态只能由验收通过产生。"
        else:
            try:
                date.fromisoformat(due_date)
            except ValueError:
                error = "截止日期格式无效。"
            if error is None:
                assignee = query_db(
                    "SELECT id FROM users WHERE id = ?",
                    (int(assignee_id),),
                    one=True,
                )
                if assignee is None:
                    error = "任务负责人无效。"
            if error is None:
                error = task_status_progress_error(status, progress)
            if error is None:
                error = predecessor_ids_error(task_id, predecessor_ids)
        if error:
            flash(error)
        else:
            status_changed = status != task["status"] or int(progress) != task["progress"]
            db = get_db()
            db.execute(
                """
                UPDATE tasks
                SET title = ?, description = ?, assignee_id = ?, due_date = ?,
                    priority = ?, attachment_note = ?, status = ?, progress = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    title,
                    description,
                    int(assignee_id),
                    due_date,
                    priority,
                    attachment_note,
                    status,
                    int(progress),
                    datetime_now(),
                    task_id,
                ),
            )
            replace_task_dependencies(db, task_id, predecessor_ids, session["user_id"])
            if status_changed:
                db.execute(
                    """
                    INSERT INTO task_updates (task_id, user_id, progress, status, note, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        task_id,
                        session["user_id"],
                        int(progress),
                        status,
                        "通过编辑任务更新状态和进度。",
                        datetime_now(),
                    ),
                )
            db.commit()
            flash("任务信息已更新。")
            return redirect(url_for("task_detail", task_id=task_id))
    return render_template(
        "task_form.html",
        task=task,
        users=users,
        available_tasks=available_tasks,
        selected_predecessor_ids=selected_predecessor_ids,
    )


@app.route("/tasks/<int:task_id>/revoke", methods=["POST"])
@login_required
def task_revoke(task_id):
    task = query_db("SELECT * FROM tasks WHERE id = ?", (task_id,), one=True)
    if task is None:
        abort(404)
    if task["created_by"] != session["user_id"]:
        flash("只有任务发布者可以撤销任务。")
        return redirect(url_for("task_detail", task_id=task_id))
    if task["is_revoked"]:
        flash("该任务已经是撤销状态。")
        return redirect(url_for("task_detail", task_id=task_id))
    db = get_db()
    db.execute(
        """
        UPDATE tasks
        SET is_revoked = 1, revoked_at = ?, updated_at = ?
        WHERE id = ?
        """,
        (datetime_now(), datetime_now(), task_id),
    )
    db.execute("DELETE FROM risk_alerts WHERE task_id = ?", (task_id,))
    db.commit()
    flash("任务已撤销；历史记录保留，普通任务列表不再展示。")
    return redirect(url_for("task_detail", task_id=task_id))


@app.route("/tasks/<int:task_id>/delete", methods=["POST"])
@login_required
def task_delete(task_id):
    task = query_db("SELECT * FROM tasks WHERE id = ?", (task_id,), one=True)
    if task is None:
        abort(404)
    if task["created_by"] != session["user_id"]:
        flash("只有任务发布者可以删除任务。")
        return redirect(url_for("task_detail", task_id=task_id))
    related_counts = task_related_counts(task_id)
    blocked_items = [f"{label} {count} 条" for label, count in related_counts.items() if count]
    if blocked_items:
        flash(
            "任务存在关联业务记录，为保护历史数据不能删除："
            + "、".join(blocked_items)
            + "。请改用撤销任务。"
        )
        return redirect(url_for("task_detail", task_id=task_id))
    db = get_db()
    db.execute("DELETE FROM risk_alerts WHERE task_id = ?", (task_id,))
    db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    db.commit()
    flash("任务及其无关联业务数据已删除。")
    return redirect(url_for("tasks"))


@app.route("/tasks/<int:task_id>/progress", methods=["POST"])
@login_required
def task_progress(task_id):
    task = query_db("SELECT * FROM tasks WHERE id = ?", (task_id,), one=True)
    if task is None:
        abort(404)
    if task["is_revoked"]:
        flash("已撤销任务不能更新进度。")
        return redirect(url_for("task_detail", task_id=task_id))
    if task["assignee_id"] != session["user_id"]:
        flash("只有任务负责人可以更新任务状态。")
        return redirect(url_for("task_detail", task_id=task_id))
    try:
        progress = int(request.form.get("progress", 0))
    except (TypeError, ValueError):
        flash("任务进度必须是 0 到 100 的整数。")
        return redirect(url_for("task_detail", task_id=task_id))
    status = request.form.get("status", "进行中")
    note = request.form.get("note", "").strip()
    if status == "已验收":
        flash("已验收状态只能由验收通过产生。")
        return redirect(url_for("task_detail", task_id=task_id))
    status_progress_error = task_status_progress_error(status, progress)
    if status_progress_error:
        flash(status_progress_error)
        return redirect(url_for("task_detail", task_id=task_id))
    db = get_db()
    db.execute(
        """
        INSERT INTO task_updates (task_id, user_id, progress, status, note, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (task_id, session["user_id"], progress, status, note, datetime_now()),
    )
    db.execute(
        "UPDATE tasks SET progress = ?, status = ?, updated_at = ? WHERE id = ?",
        (progress, status, datetime_now(), task_id),
    )
    db.commit()
    flash("进度已更新。")
    return redirect(url_for("task_detail", task_id=task_id))


@app.route("/tasks/<int:task_id>/comment", methods=["POST"])
@login_required
def task_comment(task_id):
    task = query_db("SELECT is_revoked FROM tasks WHERE id = ?", (task_id,), one=True)
    if task is None:
        abort(404)
    if task["is_revoked"]:
        flash("已撤销任务不能继续提交反馈。")
        return redirect(url_for("task_detail", task_id=task_id))
    comment = request.form.get("comment", "").strip()
    if comment:
        db = get_db()
        db.execute(
            """
            INSERT INTO task_comments (task_id, user_id, comment, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (task_id, session["user_id"], comment, datetime_now()),
        )
        db.commit()
        flash("问题反馈已提交。")
    return redirect(url_for("task_detail", task_id=task_id))


@app.route("/tasks/<int:task_id>/issues", methods=["POST"])
@login_required
def issue_create(task_id):
    task = query_db("SELECT * FROM tasks WHERE id = ?", (task_id,), one=True)
    if task is None:
        abort(404)
    if task["is_revoked"]:
        flash("已撤销任务不能继续新增问题。")
        return redirect(url_for("task_detail", task_id=task_id))
    description = request.form.get("description", "").strip()
    handler_id = request.form.get("handler_id", "")
    if not description:
        flash("请填写问题描述。")
        return redirect(url_for("task_detail", task_id=task_id))
    handler = query_db("SELECT id FROM users WHERE id = ?", (handler_id,), one=True)
    if handler is None:
        flash("请选择有效的问题处理人。")
        return redirect(url_for("task_detail", task_id=task_id))
    db = get_db()
    cursor = db.execute(
        """
        INSERT INTO issues (
            task_id, reporter_id, handler_id, status, description,
            resolution_note, created_at, updated_at
        )
        VALUES (?, ?, ?, '待处理', ?, NULL, ?, ?)
        """,
        (
            task_id,
            session["user_id"],
            int(handler["id"]),
            description,
            datetime_now(),
            datetime_now(),
        ),
    )
    issue_id = cursor.lastrowid
    db.commit()
    flash("问题记录已提交。")
    if request.form.get("source") == "issues":
        return redirect(url_for("issue_detail", issue_id=issue_id))
    return redirect(url_for("task_detail", task_id=task_id))


@app.route("/issues")
@login_required
def issues():
    status = request.args.get("status", "")
    sql = """
        SELECT i.*, t.title AS task_title, r.name AS reporter_name, h.name AS handler_name
        FROM issues i
        LEFT JOIN tasks t ON t.id = i.task_id
        LEFT JOIN users r ON r.id = i.reporter_id
        LEFT JOIN users h ON h.id = i.handler_id
    """
    params = []
    if status:
        sql += " WHERE i.status = ?"
        params.append(status)
    sql += " ORDER BY i.created_at DESC, i.id DESC"
    issue_rows = query_db(sql, tuple(params))
    tasks = query_db(
        """
        SELECT t.id, t.title, t.status, t.due_date, u.name AS assignee_name
        FROM tasks t
        LEFT JOIN users u ON u.id = t.assignee_id
        WHERE t.is_revoked = 0
        ORDER BY t.due_date, t.id
        """
    )
    users = query_db("SELECT id, name FROM users ORDER BY id")
    return render_template(
        "issues.html",
        issues=issue_rows,
        tasks=tasks,
        users=users,
        status=status,
    )


@app.route("/issues/create", methods=["POST"])
@login_required
def issues_create():
    task_id = request.form.get("task_id", "")
    description = request.form.get("description", "").strip()
    handler_id = request.form.get("handler_id", "")
    if not task_id or not task_id.isdigit() or int(task_id) <= 0:
        flash("请选择关联任务。")
        return redirect(url_for("issues"))
    task = query_db("SELECT * FROM tasks WHERE id = ?", (int(task_id),), one=True)
    if task is None:
        flash("关联任务不存在。")
        return redirect(url_for("issues"))
    if task["is_revoked"]:
        flash("已撤销任务不能继续新增问题。")
        return redirect(url_for("issues"))
    if not description:
        flash("请填写问题描述。")
        return redirect(url_for("issues"))
    handler = query_db("SELECT id FROM users WHERE id = ?", (handler_id,), one=True)
    if handler is None:
        flash("请选择有效的问题处理人。")
        return redirect(url_for("issues"))

    db = get_db()
    cursor = db.execute(
        """
        INSERT INTO issues (
            task_id, reporter_id, handler_id, status, description,
            resolution_note, created_at, updated_at
        )
        VALUES (?, ?, ?, '待处理', ?, NULL, ?, ?)
        """,
        (
            int(task_id),
            session["user_id"],
            int(handler["id"]),
            description,
            datetime_now(),
            datetime_now(),
        ),
    )
    issue_id = cursor.lastrowid
    db.commit()
    flash("问题记录已提交。")
    return redirect(url_for("issue_detail", issue_id=issue_id))


@app.route("/issues/<int:issue_id>", methods=["GET", "POST"])
@login_required
def issue_detail(issue_id):
    issue = query_db(
        """
        SELECT i.*, t.title AS task_title, r.name AS reporter_name, h.name AS handler_name
        FROM issues i
        LEFT JOIN tasks t ON t.id = i.task_id
        LEFT JOIN users r ON r.id = i.reporter_id
        LEFT JOIN users h ON h.id = i.handler_id
        WHERE i.id = ?
        """,
        (issue_id,),
        one=True,
    )
    if issue is None:
        abort(404)
    if request.method == "GET":
        return render_template("issue_detail.html", issue=issue)

    if issue["handler_id"] != session["user_id"]:
        flash("只有问题处理人可以更新问题状态。")
        return redirect(issue_return_url(issue))
    status = request.form.get("status", "").strip()
    resolution_note = request.form.get("resolution_note", "").strip() or None
    if status not in ISSUE_STATUSES:
        flash("问题状态无效。")
        return redirect(issue_return_url(issue))
    if status == "已解决" and not resolution_note:
        flash("问题标记为已解决时必须填写处理说明。")
        return redirect(issue_return_url(issue))
    db = get_db()
    db.execute(
        """
        UPDATE issues
        SET status = ?, resolution_note = ?, updated_at = ?
        WHERE id = ?
        """,
        (status, resolution_note, datetime_now(), issue_id),
    )
    db.commit()
    flash("问题处理状态已更新。")
    return redirect(issue_return_url(issue))


def issue_return_url(issue):
    if request.form.get("source") == "issues":
        return url_for("issue_detail", issue_id=issue["id"])
    return url_for("task_detail", task_id=issue["task_id"])


@app.route("/tasks/<int:task_id>/submit", methods=["POST"])
@login_required
def task_submit(task_id):
    if request.form.get("source") == "submissions":
        redirect_target = url_for("submission_task", task_id=task_id)
    else:
        redirect_target = url_for("task_detail", task_id=task_id)
    task = query_db("SELECT is_revoked FROM tasks WHERE id = ?", (task_id,), one=True)
    if task is None:
        abort(404)
    if task["is_revoked"]:
        flash("已撤销任务不能继续提交成果。")
        return redirect(redirect_target)
    title = request.form.get("title", "").strip()
    link = request.form.get("link", "").strip()
    note = request.form.get("note", "").strip()
    environment_notes = request.form.get("environment_notes", "").strip()
    database_notes = request.form.get("database_notes", "").strip() or None
    change_points = request.form.get("change_points", "").strip()
    known_issues = request.form.get("known_issues", "").strip() or None
    is_ai_generated = request.form.get("is_ai_generated", "").strip()
    if not title:
        flash("请填写提交内容标题。")
    elif not environment_notes:
        flash("请填写环境与版本说明。")
    elif not change_points:
        flash("请填写改动点。")
    elif is_ai_generated not in ("1", "0"):
        flash("请选择是否含 AI 生成内容。")
    else:
        db = get_db()
        db.execute(
            """
            INSERT INTO submissions (
                task_id, user_id, title, link, note, environment_notes,
                database_notes, change_points, known_issues, is_ai_generated, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                task_id,
                session["user_id"],
                title,
                link,
                note,
                environment_notes,
                database_notes,
                change_points,
                known_issues,
                int(is_ai_generated),
                datetime_now(),
            ),
        )
        db.execute(
            "UPDATE tasks SET status = '已完成', progress = 100, updated_at = ? WHERE id = ?",
            (datetime_now(), task_id),
        )
        db.commit()
        flash("成果已提交，等待验收。")
    return redirect(redirect_target)


@app.route("/acceptance")
@login_required
def acceptance():
    tasks = query_db(
        """
        SELECT t.id, t.title, t.status, t.due_date, u.name AS assignee_name,
               (SELECT COUNT(*) FROM submissions s WHERE s.task_id = t.id) AS submission_count,
               (SELECT COUNT(*) FROM acceptances a WHERE a.task_id = t.id) AS acceptance_count,
               (SELECT a.result FROM acceptances a WHERE a.task_id = t.id ORDER BY a.created_at DESC LIMIT 1) AS latest_result
        FROM tasks t
        LEFT JOIN users u ON u.id = t.assignee_id
        WHERE t.is_revoked = 0
        ORDER BY t.due_date, t.id
        """
    )
    recent_acceptances = query_db(
        """
        SELECT a.id, a.result, a.comment, a.created_at, t.id AS task_id,
               t.title AS task_title, u.name AS reviewer_name
        FROM acceptances a
        LEFT JOIN tasks t ON t.id = a.task_id
        LEFT JOIN users u ON u.id = a.reviewer_id
        ORDER BY a.created_at DESC
        LIMIT 10
        """
    )
    return render_template("acceptance.html", tasks=tasks, recent_acceptances=recent_acceptances)


@app.route("/acceptance/<int:task_id>")
@login_required
def acceptance_task(task_id):
    task = query_db(
        """
        SELECT t.*, u.name AS assignee_name, c.name AS creator_name
        FROM tasks t
        LEFT JOIN users u ON u.id = t.assignee_id
        LEFT JOIN users c ON c.id = t.created_by
        WHERE t.id = ?
        """,
        (task_id,),
        one=True,
    )
    if task is None:
        abort(404)
    if task["is_revoked"] or task["status"] != "已完成":
        flash("只有已完成且未撤销的任务才能进入验收。")
        return redirect(url_for("acceptance"))
    submissions = query_db(
        """
        SELECT s.*, u.name AS user_name
        FROM submissions s
        LEFT JOIN users u ON u.id = s.user_id
        WHERE s.task_id = ?
        ORDER BY s.created_at DESC
        """,
        (task_id,),
    )
    acceptances = query_db(
        """
        SELECT a.*, u.name AS reviewer_name
        FROM acceptances a
        LEFT JOIN users u ON u.id = a.reviewer_id
        WHERE a.task_id = ?
        ORDER BY a.created_at DESC
        """,
        (task_id,),
    )
    acceptance_check_rows = query_db(
        """
        SELECT *
        FROM acceptance_checks
        WHERE task_id = ?
        ORDER BY acceptance_id, id
        """,
        (task_id,),
    )
    acceptance_checks_by_id = {}
    for check in acceptance_check_rows:
        acceptance_checks_by_id.setdefault(check["acceptance_id"], []).append(check)
    return render_template(
        "acceptance_task.html",
        task=task,
        submissions=submissions,
        acceptances=acceptances,
        acceptance_checks_by_id=acceptance_checks_by_id,
    )


@app.route("/tasks/<int:task_id>/accept", methods=["POST"])
@login_required
def task_accept(task_id):
    task = query_db("SELECT * FROM tasks WHERE id = ?", (task_id,), one=True)
    if task is None:
        abort(404)
    if request.form.get("source") == "acceptance":
        redirect_target = url_for("acceptance_task", task_id=task_id)
    else:
        redirect_target = url_for("task_detail", task_id=task_id)
    if task["is_revoked"] or task["status"] != "已完成":
        flash("只有已完成且未撤销的任务才能提交验收。")
        return redirect(redirect_target)
    result = request.form.get("result", "").strip()
    comment = request.form.get("comment", "").strip()
    passed_checks = request.form.getlist("passed_checks")
    if result not in ("通过", "不通过"):
        flash("验收结果无效。")
    elif result == "通过" and set(passed_checks) != set(ACCEPTANCE_CHECKS):
        flash("四项验收检查全部通过后才能验收通过。")
    elif result == "不通过" and not comment:
        flash("验收不通过时必须填写退回原因。")
    else:
        db = get_db()
        cursor = db.execute(
            """
            INSERT INTO acceptances (task_id, reviewer_id, result, comment, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (task_id, session["user_id"], result, comment, datetime_now()),
        )
        acceptance_id = cursor.lastrowid
        for check_name in ACCEPTANCE_CHECKS:
            db.execute(
                """
                INSERT INTO acceptance_checks (
                    acceptance_id, task_id, check_name, passed, created_at
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    acceptance_id,
                    task_id,
                    check_name,
                    1 if check_name in passed_checks else 0,
                    datetime_now(),
                ),
            )
        if result == "通过":
            db.execute(
                "UPDATE tasks SET status = '已验收', progress = 100, updated_at = ? WHERE id = ?",
                (datetime_now(), task_id),
            )
        else:
            db.execute(
                "UPDATE tasks SET status = '进行中', updated_at = ? WHERE id = ?",
                (datetime_now(), task_id),
            )
        db.commit()
        flash("验收记录已保存。")
    return redirect(redirect_target)


init_db()

if __name__ == "__main__":
    app.run(debug=True)
