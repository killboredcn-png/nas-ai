# NAS AI

在 NAS 上跑的 AI 助手，帮你管媒体库、查电影、控 Docker，还能在飞书、企业微信、钉钉里用。

---

## 能做什么？

### 和 AI 聊天

- 在网页里和 AI 对话，支持记忆和上下文
- 配置你喜欢的 AI 模型（兼容 OpenAI API 的都可以用）
- 建知识库，让 AI 基于你的文档回答问题

### 管理媒体库

- **Emby**：搜媒体、看库、查最近添加、查详情
- **MoviePilot**：管理订阅、搜资源、添加下载、看 Bangumi 日历
- **TMDB**：搜电影/剧集、看推荐、热门、详情

### 管理 Docker

- 查容器、启停重启、看日志
- 用 compose 文件创建或更新容器

### 文件操作

- 列举目录、读文件、写文件、移动、创建、删除
- 可限制可操作目录，保证安全

### 在飞书 / 企业微信 / 钉钉里用

- 接入飞书、企业微信、钉钉
- 在群里 @ 机器人，或私聊，就能和 AI 对话
- 飞书支持长连接，内网部署也能用，无需公网

### 计划任务

- 定时向 AI 发消息，或向用户发提醒
- 支持 Cron 表达式，灵活设置时间

### 长期记忆

- AI 会记住重要信息，下次对话还能用
- 支持 soul、rules、MEMORY 等记忆方式

---

## 如何安装？

### 需要准备

- 一台能跑 Python 的电脑或 NAS（如群晖、威联通）
- 已安装：Python 3.8+、Node.js 16+、Git

### 安装步骤

**1. 下载项目**

```bash
git clone <项目地址>
cd nas-ai
```

**2. 配置密码**

- 复制 `backend/.env.example` 为 `backend/.env`
- 用记事本打开 `backend/.env`
- 修改 `ADMIN_PASSWORD` 为你想要的登录密码
- 修改 `SECRET_KEY` 为一串随机字符（生产环境建议用 `openssl rand -hex 32` 生成）

**3. 启动**

- **Windows**：双击 `run.bat`，或命令行运行 `run.bat start`
- **Linux / macOS**：命令行运行 `./run.sh start`

首次运行会自动安装依赖，可能需要几分钟。

**4. 打开网页**

浏览器访问：**http://localhost:18123**

默认账号：`admin`，密码为你设置的 `ADMIN_PASSWORD`。

---

## 如何使用？

### 第一步：配置 AI 模型

登录后进入 **模型配置**，添加你的 AI 模型：

- 支持 OpenAI、DeepSeek、通义千问等兼容 OpenAI API 的服务
- 填入 API 地址和密钥即可

### 第二步：配置技能（按需）

进入 **技能管理**，启用需要的技能并填写配置：

- **文件操作**：设置允许操作的目录
- **Emby**：填服务器地址和 API 密钥
- **MoviePilot**：填服务器地址和 API Token
- **TMDB**：填 API 密钥
- **Docker**：填 Docker socket 路径

每个技能都有说明，按提示填写即可。

### 第三步：开始聊天

进入 **聊天** 页面，直接和 AI 对话。可以说：

- 「帮我搜一下最近的热门电影」
- 「Emby 里最近加了什么」
- 「列出所有 Docker 容器」
- 「在 /tmp 下创建一个 test.txt 文件」

AI 会根据你启用的技能自动调用相应工具。

### 接入飞书 / 企微 / 钉钉（可选）

进入 **聊天工具配置**，按文档添加飞书、企业微信或钉钉：

- 飞书：创建应用、开通机器人、配置事件订阅，详见 `frontend/public/docs/chat-tools/feishu.md`
- 企业微信、钉钉：类似流程，见对应文档

配置完成后，在对应 App 里 @ 机器人即可和 AI 对话。

---

## 常用操作

| 操作     | Windows      | Linux / macOS |
|----------|--------------|---------------|
| 启动     | `run.bat start`   | `./run.sh start`   |
| 停止     | `run.bat stop`    | `./run.sh stop`    |
| 重启     | `run.bat restart` | `./run.sh restart` |
| 查看状态 | `run.bat status`  | `./run.sh status`  |
| 查看日志 | `run.bat logs`    | `./run.sh logs`    |
| 更新系统 | `run.bat update`  | `./run.sh update`  |

---

## 更多帮助

- [RUN.md](RUN.md) - 启动、停止、更新及常见问题
- `frontend/public/docs/` - 飞书、企微、钉钉接入说明，各技能使用指南

---


