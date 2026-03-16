# Docker 技能使用指南

Docker 技能用于管理容器和镜像，支持查询、创建、启动、停止、更新、删除等操作。可通过聊天向 AI 发出指令，由 AI 调用相应工具完成。

## 配置参数说明

| 参数 | 说明 | 必填 |
|------|------|------|
| docker_socket | Docker socket 文件路径 | 是 |
| daemon_json_path | daemon 配置文件路径（用于配置镜像源） | 否 |

### docker_socket

- **本地 Docker**：通常为 `/var/run/docker.sock`
- **格式**：支持路径或完整 URL
  - 路径：`/var/run/docker.sock` → 自动补全为 `unix:///var/run/docker.sock`
  - 完整 URL：`unix:///var/run/docker.sock` 或 `tcp://192.168.1.100:2375`（远程 Docker）

### daemon_json_path

- **默认**：`/etc/docker/daemon.json`
- **用途**：配置镜像源工具会修改此文件
- **可选**：仅在配置文件路径不同时填写

## 环境要求

- 已安装 **Docker CLI**（`docker` 命令可用）
- 当前进程有权限访问 Docker socket
- 配置镜像源需有权限写入 `daemon.json`（通常需 root）

## 群晖 NAS 配置

群晖 NAS 上运行 NAS AI 时，需确保运行用户有权限访问 Docker socket。默认情况下可能因权限不足导致无法连接。

### Socket 文件权限

在群晖 SSH 中执行：

```bash
sudo chown root:administrators /var/run/docker.sock
```

该命令将 socket 文件的属组设为 `administrators`，使管理员组内的用户（包括运行 NAS AI 的账户）获得操作 Docker 的权限。

> 注意：执行后若仍无权限，请确认运行 NAS AI 的用户已加入 `administrators` 群组。

## 工具说明

### 容器管理

| 工具 | 说明 |
|------|------|
| docker_container_list | 查询所有容器（含运行中和已停止） |
| docker_container_start | 启动指定容器 |
| docker_container_stop | 停止指定容器 |
| docker_container_restart | 重启指定容器 |
| docker_container_delete | 删除容器（可选 force 强制删除运行中的） |
| docker_container_logs | 查看容器日志（可指定行数、是否显示时间戳） |
| docker_container_create | 通过参数创建并启动容器 |
| docker_container_create_from_compose | 通过 compose 文件创建并启动 |
| docker_container_update | 通过参数更新容器（停止→删除→按新参数重建） |
| docker_container_update_from_compose | 通过 compose 文件更新容器 |

### 镜像管理

| 工具 | 说明 |
|------|------|
| docker_image_list | 查询镜像列表（可选按仓库名过滤） |
| docker_image_delete | 删除镜像（多个用逗号分隔，可选 force） |

### 配置

| 工具 | 说明 |
|------|------|
| docker_config_mirror | 配置镜像源，加速拉取（修改 daemon.json） |

## 使用示例

### 查询容器

- 「列出所有 Docker 容器」
- 「有哪些容器在运行？」

### 创建容器

- 「用 nginx:latest 创建一个容器，端口映射 8080:80」
- 「用 /path/to/docker-compose.yml 启动服务」

### 更新容器

- 「更新名为 my-nginx 的容器到 nginx:alpine」
- 「用 compose 文件更新服务」

### 拉取镜像慢

1. 使用 **docker_config_mirror** 配置国内镜像源
2. 执行 `systemctl restart docker` 使配置生效
3. 再创建容器时将从镜像源拉取

## 常见问题

### 无法连接 Docker

- 检查 `docker_socket` 路径是否正确
- 确认 Docker 服务已启动
- 确认当前用户有访问 socket 的权限（如加入 `docker` 组）
- **群晖 NAS**：参考上方「群晖 NAS 配置」中的 socket 权限设置

### 拉取镜像超时

- 使用 **docker_config_mirror** 配置镜像源
- 常用镜像源：`https://docker.1ms.run`、`https://docker.xuanyuan.me`
- 配置后需重启 Docker 服务

### 配置镜像源无权限

- 写入 `/etc/docker/daemon.json` 通常需 root
- 可手动编辑该文件，添加 `"registry-mirrors": ["https://docker.1ms.run"]`
- 保存后执行 `sudo systemctl restart docker`
