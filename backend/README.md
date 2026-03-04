# NAS AI Backend

NAS AI 后端服务 - 基于 Flask 的 AI 聊天和工具管理平台

## 项目结构

```
backend/
├── api/                    # API 路由模块
│   ├── __init__.py
│   ├── auth.py            # 认证相关 API
│   ├── chat.py            # 聊天相关 API
│   ├── models.py          # AI 模型管理 API
│   ├── tools.py           # 工具管理 API
│   ├── test.py            # 测试/健康检查 API
│   └── websocket_chat.py  # WebSocket 实时聊天
├── app/                    # 应用核心模块
│   ├── __init__.py        # Flask 应用工厂
│   ├── models/            # 数据模型
│   │   ├── base.py        # 数据库初始化
│   │   ├── user.py        # 用户模型
│   │   └── ai_model.py    # AI 模型和聊天模型
│   └── tools/             # AI 工具实现
│       ├── __init__.py
│       ├── base.py        # 工具注册表
│       ├── datetime_tools.py
│       └── file_tools.py
├── utils/                  # 工具函数
│   ├── __init__.py
│   ├── logger.py          # 日志配置
│   ├── decorators.py      # 通用装饰器
│   └── errors.py          # 错误处理
├── config.py               # 配置文件
├── run.py                  # 应用入口
├── requirements.txt        # Python 依赖
├── nas_ai.sh              # 服务控制脚本
└── .env.example           # 环境变量示例
```

## 快速开始

### 1. 安装依赖

```bash
# 使用控制脚本
./nas_ai.sh install

# 或手动安装
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env 文件，设置必要的环境变量
```

### 3. 启动服务

```bash
# 使用控制脚本
./nas_ai.sh start

# 或直接运行
python run.py
```

### 4. 服务管理

```bash
./nas_ai.sh start      # 启动服务
./nas_ai.sh stop       # 停止服务
./nas_ai.sh restart    # 重启服务
./nas_ai.sh status     # 查看状态
./nas_ai.sh logs -f    # 实时查看日志
```

## API 文档

### 认证 API

| 方法 | 路径 | 描述 |
|------|------|------|
| POST | `/api/auth/login` | 用户登录 |
| POST | `/api/auth/logout` | 用户登出 |
| GET | `/api/auth/check` | 检查登录状态 |

### AI 模型 API

| 方法 | 路径 | 描述 |
|------|------|------|
| GET | `/api/models` | 获取所有模型 |
| GET | `/api/models/<id>` | 获取模型详情 |
| POST | `/api/models` | 创建新模型 |
| PUT | `/api/models/<id>` | 更新模型 |
| DELETE | `/api/models/<id>` | 删除模型 |
| POST | `/api/models/<id>/activate` | 激活模型 |
| POST | `/api/models/<id>/switch` | 切换模型 |
| GET | `/api/models/active` | 获取激活的模型 |
| POST | `/api/models/<id>/test` | 测试模型连接 |

### 聊天 API

| 方法 | 路径 | 描述 |
|------|------|------|
| GET | `/api/chat/sessions` | 获取所有会话 |
| GET | `/api/chat/session/<id>` | 获取会话消息 |
| POST | `/api/chat/session` | 创建新会话 |
| POST | `/api/chat/<model_id>` | 发送消息 |
| DELETE | `/api/chat/session/<id>` | 删除会话 |
| DELETE | `/api/chat/<model_id>/<msg_id>` | 删除消息 |

### 工具 API

| 方法 | 路径 | 描述 |
|------|------|------|
| GET | `/api/tools` | 获取所有工具 |
| GET | `/api/tools/available` | 获取可用工具 |
| POST | `/api/tools/execute` | 执行工具 |
| POST | `/api/tools/init` | 初始化工具 |
| POST | `/api/tools/<id>/toggle` | 启用/禁用工具 |

### WebSocket 事件

| 事件 | 方向 | 描述 |
|------|------|------|
| `connect` | → | 客户端连接 |
| `disconnect` | → | 客户端断开 |
| `chat:message` | → | 发送聊天消息 |
| `message:saved` | ← | 消息已保存 |
| `response:start` | ← | 响应开始 |
| `response:chunk` | ← | 响应内容块（流式） |
| `response:complete` | ← | 响应完成 |
| `tool:call` | ← | 工具调用请求 |
| `tool:result` | → | 工具执行结果 |
| `ping` | → | 心跳请求 |
| `pong` | ← | 心跳响应 |

## 环境变量

| 变量名 | 描述 | 默认值 |
|--------|------|--------|
| `SECRET_KEY` | 应用密钥 | 自动生成（生产环境请设置） |
| `ADMIN_USERNAME` | 管理员用户名 | `admin` |
| `ADMIN_PASSWORD` | 管理员密码 | `admin123`（生产环境必须修改） |
| `FLASK_DEBUG` | 调试模式 | `False` |
| `PORT` | 服务端口 | `18123` |
| `DATABASE_URL` | 数据库连接 | `sqlite:///nas_ai.db` |

## 开发指南

### 添加新的 AI 工具

1. 在 `app/tools/` 目录创建新文件
2. 使用 `@ToolRegistry.register` 装饰器注册工具
3. 在 `app/tools/__init__.py` 中导出
4. 在 `app/tools/base.py` 的 `init_tools()` 中添加工具定义

### 添加新的 API 路由

1. 在 `api/` 目录创建或编辑模块
2. 使用 `Blueprint` 组织路由
3. 使用 `@login_required` 装饰器保护需要认证的路由
4. 在 `app/__init__.py` 中注册蓝图

## 日志

日志文件位于 `logs/nas_ai_YYYY-MM-DD.log`，按天滚动。

```bash
# 查看实时日志
./nas_ai.sh logs -f

# 查看最近 50 行
./nas_ai.sh logs
```
