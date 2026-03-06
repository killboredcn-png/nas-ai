#!/usr/bin/env bash
# NAS AI 后端服务控制脚本

set -e

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_ROOT"

VENV_DIR=".venv"
PID_FILE="$PROJECT_ROOT/nas_ai.pid"
LOG_FILE="$PROJECT_ROOT/logs/nas_ai.log"
PORT="${PORT:-18123}"

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

# 打印带颜色的消息
info() { echo -e "${BLUE}[INFO]${NC} $1"; }
success() { echo -e "${GREEN}[SUCCESS]${NC} $1"; }
warning() { echo -e "${YELLOW}[WARNING]${NC} $1"; }
error() { echo -e "${RED}[ERROR]${NC} $1"; }

# 确保日志目录存在
mkdir -p "$PROJECT_ROOT/logs"

# 创建虚拟环境（如果不存在）
ensure_venv() {
    if [ ! -d "$VENV_DIR" ]; then
        info "创建虚拟环境 $VENV_DIR ..."
        python3 -m venv "$VENV_DIR"
    fi
}

# 安装依赖
install_deps() {
    ensure_venv
    source "$VENV_DIR/bin/activate"
    info "升级 pip ..."
    pip install --upgrade pip -q
    info "安装依赖 ..."
    pip install -r requirements.txt -q
    success "依赖安装完成"
}

# 检查进程是否在运行
is_running() {
    if [ -f "$PID_FILE" ]; then
        PID=$(cat "$PID_FILE" 2>/dev/null || true)
        if [ -n "$PID" ] && ps -p "$PID" > /dev/null 2>&1; then
            return 0
        fi
    fi
    # 也检查端口是否被占用
    if command -v lsof > /dev/null 2>&1; then
        if lsof -ti:$PORT > /dev/null 2>&1; then
            return 0
        fi
    fi
    return 1
}

# 获取进程 ID
get_pid() {
    if [ -f "$PID_FILE" ]; then
        PID=$(cat "$PID_FILE" 2>/dev/null || true)
        if [ -n "$PID" ] && ps -p "$PID" > /dev/null 2>&1; then
            echo "$PID"
            return 0
        fi
    fi
    # 通过端口查找
    if command -v lsof > /dev/null 2>&1; then
        lsof -ti:$PORT 2>/dev/null | head -1
    fi
    return 0
}

# 启动服务
start() {
    if is_running; then
        PID=$(get_pid)
        warning "服务已在运行 (PID: $PID)"
        return 0
    fi

    ensure_venv
    source "$VENV_DIR/bin/activate"

    info "启动 NAS AI 后端服务 (端口：$PORT) ..."
    nohup python run.py > "$LOG_FILE" 2>&1 &
    PID=$!
    echo "$PID" > "$PID_FILE"

    sleep 2

    if is_running; then
        success "NAS AI 后端服务已启动 (PID: $PID)"
        info "日志文件：$LOG_FILE"
    else
        error "启动失败，请查看日志：$LOG_FILE"
        return 0
    fi
}

# 停止服务
stop() {
    if ! is_running; then
        warning "服务未运行"
        return 0
    fi

    PID=$(get_pid)
    info "停止服务 (PID: $PID) ..."

    if [ -n "$PID" ]; then
        kill "$PID" 2>/dev/null || true
        for i in {1..10}; do
            if ! ps -p "$PID" > /dev/null 2>&1; then
                break
            fi
            sleep 0.5
        done
        # 如果还在运行，强制终止
        if ps -p "$PID" > /dev/null 2>&1; then
            warning "强制终止进程 ..."
            kill -9 "$PID" 2>/dev/null || true
        fi
    fi

    # 清理端口
    if command -v lsof > /dev/null 2>&1; then
        PORT_PID=$(lsof -ti:$PORT 2>/dev/null || true)
        if [ -n "$PORT_PID" ]; then
            kill -9 "$PORT_PID" 2>/dev/null || true
        fi
    fi

    rm -f "$PID_FILE"
    success "NAS AI 后端服务已停止"
    return 0
}

# 重启服务
restart() {
    info "重启 NAS AI 后端服务 ..."
    stop
    sleep 1
    start
}

# 查看状态
status() {
    if is_running; then
        PID=$(get_pid)
        success "NAS AI 后端服务正在运行 (PID: $PID, 端口：$PORT)"
        if [ -f "$LOG_FILE" ]; then
            echo ""
            info "最近日志:"
            tail -10 "$LOG_FILE"
        fi
    else
        warning "NAS AI 后端服务未运行"
    fi
}

# 查看日志
logs() {
    if [ ! -f "$LOG_FILE" ]; then
        error "日志文件不存在：$LOG_FILE"
        return 1
    fi
    if [ "$1" = "-f" ] || [ "$1" = "--follow" ]; then
        tail -f "$LOG_FILE"
    else
        tail -50 "$LOG_FILE"
    fi
}

# 清理
clean() {
    rm -f "$PID_FILE"
    warning "已清理 PID 文件"
}

# 显示帮助
help() {
    cat << EOF
NAS AI 后端服务控制脚本

用法：$0 {start|stop|restart|status|logs|install|clean|help}

命令:
  start       启动后端服务
  stop        停止后端服务
  restart     重启后端服务
  status      查看服务状态
  logs        查看日志 (添加 -f 参数实时跟踪)
  install     安装/更新依赖
  clean       清理 PID 文件
  help        显示此帮助信息

示例:
  $0 start        # 启动服务
  $0 logs -f      # 实时查看日志
  $0 restart      # 重启服务
EOF
}

# 主逻辑
case "${1:-start}" in
    start)
        start
        ;;
    stop)
        stop
        ;;
    restart)
        restart
        ;;
    status)
        status
        ;;
    logs)
        logs "$2"
        ;;
    install)
        install_deps
        ;;
    clean)
        clean
        ;;
    help|-h|--help)
        help
        ;;
    *)
        error "未知命令：$1"
        help
        exit 1
        ;;
esac
