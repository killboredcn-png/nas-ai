# NAS AI

一个运行在 NAS 或服务器上的 AI 助手，通过自然语言管理媒体库、Docker、文件等，支持飞书、企业微信、钉钉。

---

## 功能概览

### 核心能力

| 技能 | 说明 |
|------|------|
| **文件操作** | 列举目录、读写文件、移动、创建、删除，可限制操作目录 |
| **Docker 管理** | 查看容器、启停重启、查看日志、compose 部署 |
| **Emby** | 搜索媒体、查看媒体库、最近添加、媒体详情 |
| **TMDB** | 搜索电影/剧集、热门推荐、详情查询 |
| **MoviePilot** | 订阅管理、资源搜索、添加下载、豆瓣热映 |
| **网络** | 网页抓取、API 请求（GET/POST） |
| **Postgres** | 数据库查询、表结构查看、创建数据库/用户 |
| **证书管理** | 阿里云免费证书申请、本地证书管理 |
| **计划任务** | 定时向 AI 或用户发送消息 |
| **长期记忆** | AI 记住重要信息，跨对话使用 |

### 多平台接入

- **Web 界面**
- **飞书**
- **企业微信**：
- **钉钉**

---

## 界面预览

### 聊天界面

<img src="./docs/chat1.png" alt="聊天界面" width="400" style="max-width: 100%;">
<img src="./docs/chat2.png" alt="聊天界面" width="400" style="max-width: 100%;">
<img src="./docs/chat3.png" alt="聊天界面" width="400" style="max-width: 100%;">

### 技能管理

<img src="./docs/skill.png" alt="技能管理" width="400" style="max-width: 100%;">

---

## 快速开始

### 环境要求

- Python 3.8+
- Node.js 16+
- Git

### 安装步骤

**1. 下载项目**

```bash
git clone <项目地址>
cd nas_ai
```

**2. 配置密码**

复制 `backend/.env.example` 为 `backend/.env`，修改：

```env
ADMIN_PASSWORD=你的登录密码
SECRET_KEY=随机字符串（生产环境用 openssl rand -hex 32 生成）
```

**3. 启动服务**

```bash
# Windows
run.bat start

# Linux / macOS
./run.sh start
```

首次启动会自动安装依赖。

**4. 访问界面**

浏览器打开 **http://localhost:18123**

- 默认账号：`admin`
- 密码：你设置的 `ADMIN_PASSWORD`

---

## 使用指南

### 1. 配置 AI 模型

进入 **模型配置**，添加兼容 OpenAI API 的模型服务：

- OpenAI、DeepSeek、通义千问、智谱等
- 填写 API 地址和密钥即可

### 2. 启用技能

进入 **技能管理**，按需启用并配置：

| 技能 | 配置项 |
|------|--------|
| 文件操作 | 允许操作的目录路径 |
| Emby | 服务器地址、API 密钥 |
| MoviePilot | API Token |
| TMDB | API 密钥 |
| Docker | Docker socket 路径 |
| Postgres | 数据库连接串 |

### 3. 开始对话

在聊天页面直接说：

- 「最近有什么热门电影？」
- 「Emby 最近添加了什么？」
- 「列出所有 Docker 容器」
- 「帮我抓取这个网页的内容：https://example.com」
- 「查一下这个 API 接口返回什么：https://api.example.com/data」

---

## 常用命令

| 操作 | Windows | Linux/macOS |
|------|---------|-------------|
| 启动 | `run.bat start` | `./run.sh start` |
| 停止 | `run.bat stop` | `./run.sh stop` |
| 重启 | `run.bat restart` | `./run.sh restart` |
| 状态 | `run.bat status` | `./run.sh status` |
| 日志 | `run.bat logs` | `./run.sh logs` |
| 更新 | `run.bat update` | `./run.sh update` |

---

## 技术栈

- **后端**：Flask + SQLAlchemy + SocketIO
- **前端**：React + Ant Design
- **AI**：兼容 OpenAI API 的各类模型
- **数据库**：SQLite / MySQL / PostgreSQL

---

## 文档

- [RUN.md](RUN.md) - 启动、更新及常见问题
- `frontend/public/docs/chat-tools/` - 飞书、企微、钉钉接入指南
- `frontend/public/docs/skills/` - 各技能使用说明

---

## License

MIT