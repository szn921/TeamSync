# TeamSync 系统

项目仓库：<https://github.com/szn921/TeamSync>

这是一个课程小组任务与交付协调系统的课程项目原型。系统使用 Flask + SQLite 实现，覆盖任务分配、进度更新、问题反馈、成果提交和验收的核心流程。

## 功能概览

- 登录与会话。
- 组员注册和修改密码。
- 任务创建、分配、编辑、四档状态和进度更新。
- 任务编辑页支持状态、进度和前置任务复选框。
- 任务总览统计与延期风险提示。
- 前置任务标注与循环依赖检查。
- 任务创建者可软撤销任务；无关联业务记录的任务可安全删除。
- 成果提交、交接说明和 AI 生成内容标注。
- 独立成果提交页、问题反馈页、验收管理页。
- 问题处理人、处理状态、处理说明跟踪。
- 四项固定验收检查、验收历史和退回原因。
- 任务附件 / 交付约定说明文字字段。
- 真实文件附件上传、下载和删除。

## 技术栈

| 类型 | 内容 |
|---|---|
| 后端 | Python 3.10+ / Flask 3 |
| 数据库 | SQLite |
| 前端 | HTML / CSS / Jinja2 模板 |
| 存储 | SQLite 数据库 + 本地附件目录 |

## 启动方式

1. 进入 `TeamSync-系统` 目录。
2. 安装依赖：`pip install -r requirements.txt`。
3. 启动系统：`python app.py`。
4. 浏览器打开 `http://127.0.0.1:5000`。

## 目录结构

```text
TeamSync-系统/
├─ app.py
├─ requirements.txt
├─ run.bat
├─ README.md
├─ database/
│  ├─ teamSync.sql
│  ├─ migrations/
│  └─ uploads/                 # 运行时附件，不入库
├─ static/
│  └─ style.css
└─ templates/
   ├─ base.html
   ├─ login.html
   ├─ register.html
   ├─ change_password.html
   ├─ dashboard.html
   ├─ tasks.html
   ├─ task_form.html
   ├─ task_detail.html
   ├─ submissions.html
   ├─ submission_task.html
   ├─ issues.html
   ├─ issue_detail.html
   ├─ acceptance.html
   └─ acceptance_task.html
```

## 环境要求

- Python 3.10 或以上版本。
- 现代浏览器，例如 Chrome、Edge 或 Firefox。
- 不需要单独安装数据库服务。

## 数据库初始化

首次启动会根据 `database/teamSync.sql` 自动创建 `database/teamSync.db`。`teamSync.sql` 是当前版本的初始化基线，包含表结构和少量示例数据。

如需在干净环境重建数据库：

1. 关闭系统。
2. 备份并移除本地 `database/teamSync.db`。
3. 重新执行 `python app.py`。

不要把 `teamSync.db` 或 `database/uploads/` 提交到 Git。

## 数据库迁移

`database/migrations/` 中的脚本记录了后续字段和表结构变化：

```text
001_task_status_alignment.sql
002_submission_handover.sql
003_acceptance_checks.sql
004_issue_tracking.sql
005_task_dependencies.sql
006_ai_annotation.sql
007_task_attachment.sql
008_task_file_attachments.sql
009_task_lifecycle.sql
```

新环境优先使用 `teamSync.sql` 建库。升级已有数据库前必须先备份数据库，再按编号执行迁移脚本。`009_task_lifecycle.sql` 为任务增加软撤销字段和索引，不修改已有业务数据。

## 示例账号

| 用户名 | 学号 | 密码 | 角色 |
|---|---|---|---|
| member1 | 2026001 | 123456 | 任务协调者 |
| member2 | 2026002 | 123456 | 普通成员 |
| member3 | 2026003 | 123456 | 普通成员 |
| member4 | 2026004 | 123456 | 普通成员 |

## 说明

这是一个课程作业原型，界面和权限都保持简化，重点是展示完整业务流程。

### 已知限制

- O-01：创建、分配、编辑、验收和附件删除的细粒度权限规则仍未确认，当前主要校验登录状态。
- O-02：自动提醒暂缓实现，系统只保留延期风险提示。
- P2/P3：仍存在硬编码 `SECRET_KEY`、缺少 CSRF、调试模式开启、部分迁移脚本非幂等等已知问题，详见验收报告。
- 本地附件保存在服务器文件系统中，当前没有云存储和文件版本管理。
- 系统是课程原型，不建议直接用于生产环境。

