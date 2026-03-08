# NAS AI 项目管理脚本

## 文件说明

| 文件 | 适用系统 | 说明 |
|------|---------|------|
| `run.sh` | Linux/macOS | Bash 版本管理脚本 |
| `run.bat` | Windows | 批处理版本管理脚本 |

## 功能列表

- **启动服务** - 启动后端服务（包含前端静态文件）
- **停止服务** - 停止正在运行的服务
- **重启服务** - 重启服务
- **查看状态** - 查看服务运行状态
- **查看日志** - 查看服务日志输出
- **构建前端** - 构建前端静态文件
- **系统更新** - 拉取最新代码并更新服务

## 使用方法

### Linux/macOS

```bash
# 交互模式
./run.sh

# 命令行模式
./run.sh start    # 启动服务
./run.sh stop     # 停止服务
./run.sh restart  # 重启服务
./run.sh status   # 查看状态
./run.sh logs     # 查看日志
./run.sh build    # 构建前端
./run.sh update   # 系统更新
```

### Windows

```batch
# 交互模式（双击运行）
run.bat

# 命令行模式
run.bat start    # 启动服务
run.bat stop     # 停止服务
run.bat restart  # 重启服务
run.bat status   # 查看状态
run.bat logs     # 查看日志
run.bat build    # 构建前端
run.bat update   # 系统更新
```

## 服务信息

| 项目 | 值 |
|------|-----|
| 默认端口 | 18123 |
| 访问地址 | http://localhost:18123 |
| 后端日志 | `server.log` |
| PID 文件 | `server.pid` |

## 前置要求

### Linux/macOS
- Python 3.8+
- Node.js 16+
- Git

### Windows
- Python 3.8+
- Node.js 16+
- Git for Windows

## 注意事项

1. **首次运行**会自动创建 Python 虚拟环境并安装依赖
2. **系统更新**功能会先停止服务，更新后自动重启
3. **构建前端**会将构建产物输出到 `frontend/dist` 目录
4. 服务使用 **后台运行**模式，关闭终端后服务保持运行
5. 前后端已合并使用同一端口（18123），后端直接提供前端静态文件服务

## 故障排除

### 服务启动失败
1. 检查端口 18123 是否被占用
2. 查看 `server.log` 日志文件
3. 确认 Python 虚拟环境已正确创建

### 前端无法访问
1. 确认服务已启动：`./run.sh status`
2. 检查防火墙设置
3. 尝试重建前端：`./run.sh build`

### 系统更新失败
1. 检查 Git 配置和网络连接
2. 手动执行 `git pull` 查看具体错误
3. 确保没有未提交的本地修改
