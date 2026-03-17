# NAS AI

面向 NAS 场景的本地 AI 助手，提供 Web 聊天、多平台接入、知识库、技能工具和计划任务，前后端一体部署。

## 功能特性

- **AI 聊天**：流式对话，支持记忆、工具调用、上下文管理
- **模型管理**：配置和管理多种 AI 模型（兼容 OpenAI API）
- **知识库**：知识库管理与检索
- **技能与工具**：可扩展技能和工具（Emby、MoviePilot、Docker、TMDB 等）
- **多平台接入**：飞书、企业微信、钉钉等聊天工具接入
- **计划任务**：基于 Cron 表达式的定时任务调度
- **长期记忆**：soul、rules、MEMORY 等记忆系统

## 技术栈

| 层级 | 技术 |
|------|------|
| 后端 | Python 3.8+、Flask、Flask-SQLAlchemy、Flask-SocketIO、SQLite/PostgreSQL/MySQL |
| 前端 | React 19、Vite 7、Ant Design 6、React Router 7、Socket.IO Client |
| AI | OpenAI SDK（兼容 OpenAI API） |
| 其他 | JWT 认证、飞书 lark-oapi、APScheduler、Pillow |

## 环境要求

- Python 3.8+
- Node.js 16+
- Git

## 快速开始

### 1. 克隆项目

```bash
git clone <repository-url>
cd nas_ai
```

### 2. 配置环境变量

```bash
cp backend/.env.example backend/.env
```

编辑 `backend/.env`，至少设置：

- `SECRET_KEY`：生产环境请使用强随机密钥（如 `openssl rand -hex 32`）
- `ADMIN_PASSWORD`：管理员密码

### 3. 启动服务

**Linux / macOS：**

```bash
./run.sh start
```

**Windows：**

```batch
run.bat start
```

首次运行会自动创建 Python 虚拟环境、安装依赖并构建前端。

### 4. 访问应用

浏览器打开：**http://localhost:18123**

## 项目结构

```
nas_ai/
├── backend/                 # Python 后端
│   ├── api/                 # REST API 路由
│   ├── app/                 # 应用核心（models、tools）
│   ├── services/            # 业务服务（聊天、记忆、飞书、计划任务等）
│   ├── config.py
│   ├── run.py               # 入口
│   ├── requirements.txt
│   └── defaults/            # 默认 soul.md、rules.md、MEMORY.md
├── frontend/                # React 前端
│   ├── src/
│   │   ├── pages/           # 页面（聊天、模型、知识库、任务、技能、聊天工具）
│   │   ├── components/
│   │   └── api/
│   └── package.json
├── workspace/               # 工作区配置
├── run.sh                   # Linux/macOS 管理脚本
├── run.bat                  # Windows 管理脚本
└── RUN.md                   # 详细运行说明
```

## 常用命令

| 命令 | 说明 |
|------|------|
| `./run.sh start` | 启动服务 |
| `./run.sh stop` | 停止服务 |
| `./run.sh restart` | 重启服务 |
| `./run.sh status` | 查看运行状态 |
| `./run.sh logs` | 查看日志 |
| `./run.sh build` | 构建前端 |
| `./run.sh update` | 拉取代码并更新服务 |

Windows 用户将 `./run.sh` 替换为 `run.bat`。

## 配置说明

| 项目 | 默认值 |
|------|--------|
| 端口 | 18123 |
| 访问地址 | http://localhost:18123 |
| 后端日志 | `server.log` |
| 数据库 | SQLite（默认）、PostgreSQL、MySQL（可选配置） |

更多配置项见 `backend/.env.example`。

## 更多文档

- [RUN.md](RUN.md) - 启动、停止、构建、更新及故障排除
- `frontend/public/docs/` - 聊天工具接入文档（飞书、企业微信、钉钉、技能）

## License

请参阅项目许可证文件。
