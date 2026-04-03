<div align="right">

[English](README.md) | **中文**

</div>

# Todo Server

基于云服务器的交互式 Todolist，集成 Claude Code MCP。

三种方式访问同一份数据：
- **Web UI** — 响应式深色主题单页应用，手机和电脑均可使用
- **Claude Code** — MCP 工具，在任何对话中说"帮我整理个 todolist"即可
- **REST API** — 标准 HTTP 接口，可供程序调用

## 快速开始

```bash
# 安装依赖
pip install -r requirements.txt

# 初始化数据库并创建管理员
python manage.py init-db
python manage.py create-user "你的名字" --admin
# -> 输出你的 API Key (td-xxxx...)

# 启动服务器
uvicorn app:app --host 0.0.0.0 --port 8000
```

浏览器打开 `http://localhost:8000`，粘贴你的 API Key 即可使用。

## 连接 Claude Code

在 `~/.claude.json` 的顶层 `mcpServers` 字段中添加：

```json
{
  "mcpServers": {
    "todo": {
      "type": "http",
      "url": "https://你的服务器地址/mcp/",
      "headers": {
        "Authorization": "Bearer td-你的API-Key"
      }
    }
  }
}
```

然后在任意 Claude Code 会话中：

```
> 根据我们刚才的讨论，帮我整理一个 todolist
> 帮我把"修复登录 bug"标记为完成
> 列出我所有的 todolist
```

## 架构

```
                               ┌─────────────────────────────┐
  浏览器（手机/电脑）───────>   │       FastAPI 服务器          │
                               │                              │
  Claude Code ────────────────>│  /mcp   ── MCP Streamable HTTP│──> SQLite
                               │  /api/* ── REST API           │
                               │  /      ── Web 前端            │
                               │  /admin ── 管理面板            │
                               └─────────────────────────────┘
```

单个 FastAPI 进程处理一切。MCP 使用 Streamable HTTP 传输协议——Claude Code 通过 URL 直接连接，无需本地脚本。

## 项目结构

```
todolist-server/
├── app.py              # FastAPI 应用、MCP 生命周期、鉴权中间件
├── models.py           # SQLAlchemy 模型（User, TodoList, TodoItem, ServerConfig）
├── database.py         # 数据库引擎、会话、初始化
├── auth.py             # API Key 鉴权、MCP 用 contextvars
├── api.py              # REST API 路由（/api/*）
├── admin.py            # 管理员路由（/admin/*）
├── mcp_server.py       # MCP 工具定义
├── manage.py           # CLI 管理工具
├── requirements.txt    # Python 依赖
├── static/
│   └── index.html      # Web 前端（自包含单页应用）
└── todolist.db         # SQLite 数据库（自动创建）
```

## 数据模型

```
ServerConfig         User                 TodoList             TodoItem
┌──────────────┐    ┌──────────────┐     ┌──────────────┐    ┌──────────────┐
│ server_name  │    │ name         │────>│ title        │───>│ text         │
│ public_mode  │    │ api_key      │     │ user_id (FK) │    │ list_id (FK) │
└──────────────┘    │ is_admin     │     │ created_at   │    │ done         │
                    │ is_active    │     │ updated_at   │    │ note         │
                    │ created_at   │     └──────────────┘    │ sort_order   │
                    └──────────────┘                          │ created_at   │
                                                              │ updated_at   │
                                                              └──────────────┘
```

每个用户的数据完全隔离。删除用户会级联删除其所有列表和项目。

## 鉴权

每个请求都需要在 `Authorization` 头中携带 API Key：

```
Authorization: Bearer td-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

- **REST API / Admin API**：FastAPI 依赖注入提取 Key 并解析用户
- **MCP 端点**：自定义 ASGI 中间件验证 Key 并设置 `contextvars.ContextVar`，MCP 工具无需显式传参即可读取当前用户 ID

API Key 格式为 `td-` 前缀 + 43 位 URL 安全随机字符。

## MCP 工具

连接后 Claude Code 可使用以下工具：

| 工具 | 参数 | 说明 |
|------|------|------|
| `todo_lists` | — | 列出所有 todolist 及进度 |
| `todo_get` | `list_id` | 获取某个列表的全部项目（含勾选状态和备注） |
| `todo_create` | `title`, `items?` | 创建新列表，可选预填项目 |
| `todo_add` | `list_id`, `text`, `note?`, `done?` | 添加单个项目 |
| `todo_batch_update` | `list_id`, `items` | 替换列表全部项目（智能 diff：增/改/删） |
| `todo_update_item` | `item_id`, `text?`, `done?`, `note?` | 更新单个项目 |
| `todo_remove_item` | `item_id` | 删除单个项目 |
| `todo_delete_list` | `list_id` | 删除整个列表 |

### `todo_batch_update` — 核心工具

当你说"根据对话帮我整理 todolist"时，Claude Code 用这个工具一次性设置完整的项目列表：

- 带 `id` 字段的项目 → 就地更新
- 不带 `id` 的项目 → 创建新项目
- 不在数组中的已有项目 → 删除
- 数组顺序决定显示顺序

## REST API

### 公开接口

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/info` | 获取服务器名称和公开模式状态 |
| POST | `/api/register` | 自助注册（仅公开模式）。请求体：`{ "name": "..." }` |

### 列表管理（需鉴权）

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/lists` | 获取所有列表（含项目数和完成数） |
| POST | `/api/lists` | 创建列表。请求体：`{ "title": "..." }` |
| GET | `/api/lists/:id` | 获取列表详情及全部项目 |
| PUT | `/api/lists/:id` | 重命名列表。请求体：`{ "title": "..." }` |
| DELETE | `/api/lists/:id` | 删除列表及其所有项目 |

### 项目管理（需鉴权）

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/lists/:id/items` | 添加项目。请求体：`{ "text", "note?", "done?" }` |
| PUT | `/api/items/:id` | 更新项目。请求体：`{ "text?", "done?", "note?" }` |
| DELETE | `/api/items/:id` | 删除项目 |
| PUT | `/api/lists/:id/reorder` | 重新排序。请求体：`{ "item_ids": [3, 1, 2] }` |

### 管理员接口（需管理员权限）

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/admin/config` | 获取服务器配置 |
| PUT | `/admin/config` | 更新配置。请求体：`{ "server_name?", "public_mode?" }` |
| GET | `/admin/users` | 获取所有用户及统计 |
| POST | `/admin/users` | 创建用户。请求体：`{ "name", "is_admin?" }`。返回 API Key |
| PUT | `/admin/users/:id/toggle-active` | 启用/禁用用户 |
| PUT | `/admin/users/:id/reset-key` | 重新生成 API Key |
| DELETE | `/admin/users/:id` | 删除用户及其所有数据 |

## CLI 管理命令

```bash
python manage.py init-db                     # 创建数据库表
python manage.py create-user "Alice"         # 创建普通用户
python manage.py create-user "Bob" --admin   # 创建管理员
python manage.py list-users                  # 查看所有用户
python manage.py set-public on               # 开启自助注册
python manage.py set-public off              # 关闭自助注册
```

## Web 前端

响应式单页应用，深色主题，无外部依赖。

**页面：**
- **登录** — 粘贴 API Key（公开模式下有注册表单）
- **列表页** — 查看所有 todolist，点击打开，右下角 + 创建
- **详情页** — 完整的项目管理：
  - 拖拽手柄排序（鼠标和触屏均支持）
  - 点击圆圈切换完成状态
  - 点击文字直接编辑
  - 点击回形针图标展开/收起备注
  - 点击 X 删除
  - 清除已完成 / 删除列表
- **管理面板** — 切换公开模式，管理用户（添加/禁用/重置 Key/删除）

针对移动端优化，支持触屏拖拽排序。

## 多用户使用

### 私有模式（默认）

管理员手动创建账号并分享 API Key：

```bash
python manage.py create-user "Alice"
# 把 Key 给 Alice，她配置 Claude Code 或打开 Web UI 即可
```

### 公开模式

开启自助注册：

```bash
python manage.py set-public on
```

任何人都可以访问 Web UI，填写名字即可注册获取 API Key。
管理员可在管理面板中禁用/删除用户。

### 使用别人的服务器

每个用户在自己的 `~/.claude.json` 中添加：

```json
{
  "mcpServers": {
    "todo": {
      "type": "http",
      "url": "https://朋友的服务器地址/mcp/",
      "headers": { "Authorization": "Bearer td-朋友给的Key" }
    }
  }
}
```

## 生产部署

### systemd 守护进程

```ini
# /etc/systemd/system/todolist.service
[Unit]
Description=Todo Server
After=network.target

[Service]
User=www-data
WorkingDirectory=/opt/todolist-server
ExecStart=/opt/todolist-server/venv/bin/uvicorn app:app --host 127.0.0.1 --port 8000
Restart=always

[Install]
WantedBy=multi-user.target
```

### nginx 反向代理 + HTTPS

```nginx
server {
    listen 443 ssl;
    server_name todo.example.com;

    ssl_certificate     /path/to/cert.pem;
    ssl_certificate_key /path/to/key.pem;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        # MCP SSE 流式传输必须关闭缓冲
        proxy_buffering off;
        proxy_cache off;
    }
}
```

注意：`proxy_buffering off` 对 MCP 的 Server-Sent Events 正常工作至关重要。

## 依赖

| 包 | 用途 |
|----|------|
| fastapi | Web 框架 |
| uvicorn | ASGI 服务器 |
| sqlalchemy | ORM / 数据库 |
| mcp | Model Context Protocol 服务端 SDK |
