# CouldTalk

CouldTalk 是一个基于 Flask 的中文即时聊天应用，使用 MySQL 保存账号、好友和聊天记录，通过 Flask-SocketIO 实时推送消息。项目包含普通用户聊天界面、管理员后台和集成在应用内的请求过滤规则。

## 功能

- 注册、邮箱验证码、登录和单账号单会话管理
- 搜索用户、发送/处理好友请求、删除好友
- 好友间实时文字消息，以及图片和音频文件消息
- 在聊天窗口录制并发送语音消息；单条录音最长 60 秒
- 修改头像、用户名和密码
- 管理员查看用户、禁言/封号、管理聊天记录、导出聊天记录及行为日志
- 可选的 OpenAI Chat Completions 兼容 AI 内容审核
- 本地辱骂语境过滤始终启用；关闭 AI 审核不会关闭这部分规则
- 应用内集成 `waf/flask-waf` 请求过滤和速率限制

## 环境要求

- Windows 10/11
- Python 3.10 或更新版本
- MySQL 兼容数据库
- 可用的 SMTP 邮箱配置（注册验证码通过邮件发送）

仓库若已包含 `venv`，直接使用项目虚拟环境即可。不要把 `.env`、数据库密码或邮箱授权码提交到公开仓库。

## 安装与配置

### 1. 创建数据库

在 MySQL 中创建数据库；应用启动时会用 SQLAlchemy 创建缺少的数据表，不会自动迁移已有表结构。

```sql
CREATE DATABASE CouldTalk CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

### 2. 安装依赖

在项目根目录的 PowerShell 中运行：

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

如果项目没有 `venv`，先创建虚拟环境，再安装依赖：

```powershell
py -3.10 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

依赖清单包含本地 WAF 包 `waf/flask-waf`，安装时请保留该目录。

### 3. 创建 `.env`

在项目根目录创建 `.env`，按你的 MySQL 和 SMTP 信息填写：

```dotenv
SECRET_KEY=替换为随机长密钥
INIT_ADMIN_SECRET=替换为独立的管理员初始化密钥

DB_USER=CouldTalk
DB_PASSWORD=替换为MySQL密码
DB_HOST=127.0.0.1
DB_PORT=3306
DB_NAME=CouldTalk

MAIL_SERVER=smtp.example.com
MAIL_PORT=587
MAIL_USE_TLS=true
MAIL_USERNAME=your-email@example.com
MAIL_PASSWORD=邮箱SMTP授权码

SESSION_COOKIE_SECURE=false

# AI审核是可选项，默认关闭
AI_MODERATION_ENABLED=false
AI_API_BASE_URL=
AI_API_KEY=
AI_MODEL=
AI_MODERATION_TIMEOUT=15
```

`SECRET_KEY`、`INIT_ADMIN_SECRET` 应使用随机、彼此不同的值。可以用下面的命令分别生成：

```powershell
.\venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
```

复制命令输出到 `.env` 对应项。AI 审核启用时，`AI_API_BASE_URL` 填兼容接口的基础地址（例如 `https://api.example.com`），`AI_MODEL` 填模型名称；不要把模型名称和 API 地址填反。只关闭 AI 时保留 `AI_MODERATION_ENABLED=false` 即可，代码中的本地辱骂过滤仍会运行。

本地 HTTP 测试使用 `SESSION_COOKIE_SECURE=false`。部署到 HTTPS 站点时应设为 `true`。手机浏览器录制语音也要求 HTTPS 安全上下文；普通 HTTP 局域网地址通常无法申请麦克风权限。

## 启动

使用 Windows 启动脚本（固定使用项目 `venv`，端口 8000）：

```powershell
.\run.bat
```

也可以直接启动：

```powershell
.\venv\Scripts\python.exe .\app.py 8000
```

浏览器打开 <http://127.0.0.1:8000/>。同一局域网内的其他设备可访问运行服务器电脑的局域网 IP 和端口；在手机上使用录音功能时仍需通过 HTTPS 访问。

首次部署请访问 <http://127.0.0.1:8000/init_admin/> 创建管理员，并输入 `.env` 中的 `INIT_ADMIN_SECRET`。数据库已有管理员后，该入口会拒绝再次初始化。之后可通过注册页面创建普通账号；注册需要 SMTP 邮件验证码。

## WAF 检查

应用启动后，集成 WAF 会随 Flask 应用一起处理请求。`Test_WAF.py` 是针对本地服务的基础安全回归脚本，不需要单独启动 WAF：

```powershell
.\venv\Scripts\python.exe .\Test_WAF.py
```

默认目标为 `http://127.0.0.1:8000`。如需测试其他地址：

```powershell
.\venv\Scripts\python.exe .\Test_WAF.py --url http://127.0.0.1:8000
```

测试前先启动应用。该脚本只检查应用的常见安全响应，不等于完整渗透测试，也不能证明应用不会被绕过。

## 项目结构

```text
CouldTalk/
├── app.py                 # Flask 应用、数据库模型、路由、Socket.IO 和 WAF 配置
├── requirements.txt       # Python 依赖（含本地 WAF 包）
├── run.bat                # Windows 启动脚本，使用 venv 并监听 8000 端口
├── Test_WAF.py            # 本地安全响应检查
├── templates/             # 用户端和管理员页面
├── static/                # 静态资源和上传文件
└── waf/
    ├── flask-waf/         # 集成的本地 WAF 包
    └── pycoraza/          # 保留的上游源码副本，当前应用不依赖它
```

## 文件与数据库说明

- 图片最大 20 MB，音频最大 100 MB；录音消息通过现有音频上传和消息存储流程发送。
- 用户上传文件保存在 `static/uploads/`。
- 数据库存储账号、好友关系、消息和行为日志。
- 仓库不附带数据库导出文件；本地的 `CouldTalk.sql` 可能包含用户、消息和日志数据，不应公开提交。应用启动时会自动创建缺少的数据表。
- 删除用户、清空聊天记录或清空行为日志等后台操作会修改数据库；操作前请备份数据库和上传目录。

## 许可

许可条款见 [LICENSE](LICENSE)。
