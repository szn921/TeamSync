# Git 版本控制与 GitHub 提交报告

处理时间：2026-12-10  
项目目录：`D:\Projects\TeamSync\课程小组任务与交付协调系统`  
本阶段只处理 Git 和 GitHub，不修改业务代码。

## 一、Git 初始化情况

| 检查项 | 结果 |
|---|---|
| 处理前是否已有 Git 仓库 | 否，`git rev-parse --show-toplevel` 提示 `not a git repository` |
| 是否存在历史提交 | 否 |
| 是否存在远程仓库 | 否，`git remote -v` 为空 |
| 是否删除或覆盖 `.git` | 否，本项目处理前不存在 `.git` |
| 本轮操作 | 在项目目录执行 `git init` |
| 初始化后仓库路径 | `D:\Projects\TeamSync\课程小组任务与交付协调系统\.git` |
| 当前分支 | `master` |

## 二、`.gitignore` 配置

已在项目根目录新增 `.gitignore`，覆盖以下内容：

| 类别 | 处理方式 |
|---|---|
| Python 缓存 | 忽略 `__pycache__/`、`*.py[cod]`、`.pytest_cache/` |
| 虚拟环境 | 忽略 `.venv/`、`venv/`、`env/` |
| IDE / 系统文件 | 忽略 `.idea/`、`.vscode/`、`.DS_Store`、`Thumbs.db` |
| 日志 / 临时文件 | 忽略 `*.log`、`logs/`、`tmp/`、`*.tmp`、`debug_pages/` |
| 本地运行数据库 | 忽略 `*.db`、`*.sqlite`、`*.sqlite3` 及 journal 文件 |
| 用户上传附件 | 忽略 `**/database/uploads/` |
| 开发备份目录 | 忽略 `**/*备份*/` |
| 密钥和敏感配置 | 忽略 `.env`、`.env.*`、`*.env`、`*.pem`、`*.key`、`*.p12`、`*.pfx` |
| 本地压缩包 | 忽略 `*.zip`、`*.rar`、`*.7z` |

保留提交的内容包括：

- `app.py`
- `templates/`
- `static/`
- `requirements.txt`
- `README.md`
- `run.bat`
- `database/teamSync.sql`
- `database/migrations/001` 至 `008`
- 项目需求、设计、测试、验收和 AI 使用材料

`database/teamSync.db`、`database/uploads/` 和开发备份目录已验证被忽略。

## 三、README 完善情况

已修订 `05_最终提交/TeamSync-系统/README.md`，补充：

1. 功能概览。
2. 技术栈。
3. 目录结构。
4. 环境要求。
5. 数据库初始化方法。
6. 迁移脚本说明。
7. 示例账号。
8. 已知限制。

内容与当前真实系统一致，未把暂缓功能描述为已实现。

## 四、提交文件统计

| 项目 | 数量 |
|---|---|
| 首次提交文件数 | 157 |
| 首次提交新增行数 | 19509 |
| 敏感路径匹配文件数 | 0 |

已检查暂存区中不存在：

- `*.db` / `*.sqlite`
- `database/uploads/`
- `__pycache__/`
- `备份` 目录
- `.env` 或密钥文件
- `.zip` / `.rar` / `.7z`

## 五、Git 提交结果

| 项目 | 结果 |
|---|---|
| 首次提交哈希 | `752db27c55859e71e78da841cb3464f4b0d2a74d` |
| 提交说明 | 初始化 TeamSync 课程项目版本控制 |
| 提交人 | 尚子诺 `<SA26225271@team-sync.local>` |
| 提交时间 | 2026-12-10 20:42:19 +08:00 |

本地提交身份使用学号形式邮箱作为占位邮箱。若之后需要匹配 GitHub 账号身份，可由本人确认后修改本地 `user.email` 并再提交后续记录；本轮没有重写已创建的 Git 历史。

## 六、GitHub 远程提交状态

| 检查项 | 结果 |
|---|---|
| GitHub CLI | 未安装，`gh` 命令不可用 |
| GitHub 登录状态 | 通过 Git Credential Manager 浏览器授权完成 |
| 已配置远程仓库 | `origin` |
| 远程仓库地址 | `https://github.com/szn921/TeamSync.git` |
| 远程仓库初始状态 | 空仓库，未覆盖远程已有提交 |
| 推送命令 | `git push -u origin master` |
| 推送结果 | 成功 |
| 远程分支 | `origin/master` |
| 本地分支跟踪 | `master` 跟踪 `origin/master` |
| 仓库访问地址 | <https://github.com/szn921/TeamSync> |

## 七、未完成事项

1. 本地提交作者邮箱仍是学号占位邮箱；如需要与 GitHub 账号一致，可由本人确认后调整后续提交作者。
2. 仍需补充真实运行截图和演示视频，当前材料尚未达到最终提交状态。

## 八、最终验证结果

| 检查项 | 结果 |
|---|---|
| 首次提交哈希 | `752db27c55859e71e78da841cb3464f4b0d2a74d` |
| 推送前最新提交 | `b645ee0d50c28b96dbe469a0ab3a0fb9aadb6883` |
| 远程分支 | `origin/master` |
| 推送方式 | 普通 HTTPS 推送 |
| 是否使用强推 | 否 |
| 是否覆盖远程历史 | 否 |

未执行强推、未删除历史、未覆盖远程仓库。
