# Docker 技能使用指南

Docker 技能用于管理容器和镜像，支持查询、创建、启动、停止、更新、删除等操作。可通过聊天向 AI 发出指令，由 AI 调用相应工具完成。

**创建和更新容器仅支持 compose 方式**，需提供 docker-compose.yml 或 compose.yaml 文件。

## 配置参数说明

| 参数 | 说明 | 必填 |
|------|------|------|
| docker_socket | Docker socket 文件路径 | 是 |

### docker_socket

- **本地 Docker**：通常为 `/var/run/docker.sock`
- **格式**：支持路径或完整 URL
  - 路径：`/var/run/docker.sock` → 自动补全为 `unix:///var/run/docker.sock`
  - 完整 URL：`unix:///var/run/docker.sock` 或 `tcp://192.168.1.100:2375`（远程 Docker）

## 环境要求

- 已安装 **Docker CLI**（`docker` 命令可用）
- 当前进程有权限访问 Docker socket
- 创建/更新容器需使用 **docker compose** 或 **docker-compose**

## 群晖 NAS 配置

群晖 NAS 上运行 NAS AI 时，需确保运行用户有权限访问 Docker socket。默认情况下可能因权限不足导致无法连接。

### Socket 文件权限

在群晖 SSH 中执行：

```bash
sudo chown root:administrators /var/run/docker.sock
```

该命令将 socket 文件的属组设为 `administrators`，使管理员组内的用户（包括运行 NAS AI 的账户）获得操作 Docker 的权限。

> 注意：执行后若仍无权限，请确认运行 NAS AI 的用户已加入 `administrators` 群组。

## 推荐配置（使用 Compose 时）

若希望 AI 能读取并操作你本地的 docker-compose 文件，建议：

1. **系统上下文**：在 知识库管理 → 系统上下文 中新增一条配置：
   - 名称：`docker目录`
   - 值：`/volume1/docker`（群晖 NAS 常见路径，请按实际目录填写）

2. **文件操作技能**：在 技能管理 → 文件操作 → 允许的目录 中放行该目录，例如：
   ```
   /volume1/docker rw
   ```

配置后，AI 可读取该目录下的 compose 文件，并执行创建/更新容器等操作。

## 工具说明

### 容器管理

| 工具 | 说明 |
|------|------|
| docker_container_list | 查询所有容器（含运行中和已停止） |
| docker_container_start | 启动指定容器 |
| docker_container_stop | 停止指定容器 |
| docker_container_restart | 重启指定容器 |
| docker_container_delete | 删除容器（可选 force 强制删除运行中的） |
| docker_container_inspect | 查询容器配置（端口、卷、环境变量、网络） |
| docker_container_logs | 查看容器日志（可指定行数、是否显示时间戳） |
| docker_container_create_from_compose | 通过 compose 文件创建并启动容器 |
| docker_container_update_from_compose | 通过 compose 文件更新容器 |

### 镜像管理

| 工具 | 说明 |
|------|------|
| docker_image_list | 查询镜像列表（可选按仓库名过滤） |
| docker_image_pull | 拉取镜像，依次尝试默认源、阿里云、腾讯云、DaoCloud、毫秒镜像、轩辕镜像 |
| docker_image_delete | 删除镜像（多个用逗号分隔，可选 force） |
| docker_image_prune | 清理悬空镜像（无标签、未被引用的镜像） |
| docker_image_update_from_compose | 通过 compose 拉取最新镜像并重建容器（风险较高，仅支持 compose） |

## 使用示例

### 查询容器

- 「列出所有 Docker 容器」
- 「有哪些容器在运行？」

### 创建容器

- 「用 /path/to/docker-compose.yml 启动服务」
- 「在 /opt/myapp 目录下用 compose 创建并启动容器」

### 更新容器

- 「用 compose 文件更新服务」
- 「修改 /path/to/docker-compose.yml 后重新部署」

### 清理镜像

- 「清理悬空镜像」「清理无用的 Docker 镜像」：使用 **docker_image_prune** 清理无标签、未被任何容器引用的镜像

### 拉取镜像

- 使用 **docker_image_pull** 工具：AI 会依次尝试默认源、阿里云、腾讯云、DaoCloud、毫秒镜像、轩辕镜像，全部失败才返回失败
- 示例：「拉取 nginx:latest」「拉取 redis:alpine 镜像」
- 若仍失败，可手动配置镜像源：编辑 `/etc/docker/daemon.json`，添加 `"registry-mirrors": ["https://docker.1ms.run"]`，执行 `sudo systemctl restart docker`

## 常见问题

### 无法连接 Docker

- 检查 `docker_socket` 路径是否正确
- 确认 Docker 服务已启动
- 确认当前用户有访问 socket 的权限（如加入 `docker` 组）
- **群晖 NAS**：参考上方「群晖 NAS 配置」中的 socket 权限设置


