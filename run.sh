#!/bin/bash
# NAS AI 项目管理脚本
# 用于启动、停止、重启服务
# 支持 Linux/macOS 系统

# 定义颜色常量
GREEN="\033[0;32m"
YELLOW="\033[1;33m"
RED="\033[0;31m"
BLUE="\033[0;34m"
NC="\033[0m" # No Color

# 项目根目录
PROJECT_ROOT="$(cd "$(dirname "$0")" && pwd)"

# PID 文件路径
SERVER_PID_FILE="$PROJECT_ROOT/server.pid"

# 日志文件路径
SERVER_LOG="$PROJECT_ROOT/server.log"

# 服务端口
SERVER_PORT=18123

# 检查服务是否正在运行
check_service() {
    local pid_file=$1
    local service_name=$2

    if [ -f "$pid_file" ]; then
        local pid=$(cat "$pid_file")
        if ps -p "$pid" > /dev/null 2>&1; then
            echo -e "${GREEN}$service_name 正在运行，PID: $pid${NC}"
            return 0
        else
            echo -e "${YELLOW}$service_name PID 文件存在，但进程不存在，正在清理...${NC}"
            rm -f "$pid_file"
        fi
    fi
    echo -e "${RED}$service_name 未运行${NC}"
    return 1
}

# 启动后端服务（包含前端静态文件）
start_server() {
    if check_service "$SERVER_PID_FILE" "NAS AI 服务"; then
        return
    fi

    echo -e "${GREEN}=== 启动 NAS AI 服务 ===${NC}"
    cd "$PROJECT_ROOT/backend"

    # 启动前先清理所有本项目的 nas_ai.py 进程（避免多次启动后孤儿进程堆积）
    # 仅依赖端口检测会漏掉不监听端口的父进程/崩溃 worker
    echo -e "${BLUE}清理残留 nas_ai.py 进程...${NC}"
    kill_run_py_by_name
    sleep 2

    # 检查虚拟环境是否存在
    if [ ! -d ".venv" ] && [ ! -d "venv" ]; then
        echo -e "${YELLOW}创建 Python 虚拟环境...${NC}"
        python3 -m venv .venv
    fi

    # 选择虚拟环境目录
    if [ -d ".venv" ]; then
        VENV_DIR=".venv"
    else
        VENV_DIR="venv"
    fi

    echo -e "${YELLOW}激活虚拟环境并安装依赖...${NC}"
    source "$VENV_DIR/bin/activate"
    pip install -r requirements.txt

    # 每次启动前自动构建前端，确保前端代码与后端一致
    build_frontend
    # 构建前端后会切回项目根目录，这里重新回到 backend 目录再启动后端
    cd "$PROJECT_ROOT/backend"

    # 清除 Python 缓存
    echo -e "${BLUE}清除 Python 缓存...${NC}"
    find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
    find . -type f -name "*.pyc" -delete 2>/dev/null || true

    # 启动前确保端口未被占用（终止占用进程及其子进程）
    # Linux 下优先尝试 fuser -k；macOS 的 BSD fuser 不支持 -k 和 PORT/tcp 语法，跳过
    echo -e "${BLUE}检查端口 $SERVER_PORT...${NC}"
    if [ "$(uname -s)" = "Linux" ] && command -v fuser >/dev/null 2>&1; then
        if fuser -k $SERVER_PORT/tcp 2>/dev/null; then
            echo -e "${YELLOW}已通过 fuser 释放端口${NC}"
            sleep 2
        fi
    fi
    local port_pids
    port_pids=$(get_port_pids $SERVER_PORT)
    if [ -n "$port_pids" ]; then
        echo -e "${YELLOW}端口 $SERVER_PORT 被占用 (PID: $port_pids)，正在终止...${NC}"
        for ppid in $port_pids; do
            [ -n "$ppid" ] && kill_process_tree "$ppid" TERM
        done
        sleep 3
        port_pids=$(get_port_pids $SERVER_PORT)
        if [ -n "$port_pids" ]; then
            for ppid in $port_pids; do
                [ -n "$ppid" ] && kill_process_tree "$ppid" 9
            done
            sleep 2
        fi
    fi
    # 再次确认端口已释放；若仍占用则尝试按进程名清理 nas_ai.py
    port_pids=$(get_port_pids $SERVER_PORT)
    if [ -n "$port_pids" ]; then
        echo -e "${YELLOW}端口仍被占用，尝试按进程名清理 nas_ai.py...${NC}"
        kill_run_py_by_name
        sleep 2
        port_pids=$(get_port_pids $SERVER_PORT)
    fi
    if [ -n "$port_pids" ]; then
        echo -e "${RED}端口 $SERVER_PORT 仍被占用，无法启动。请手动执行: kill -9 $port_pids${NC}"
        cd "$PROJECT_ROOT"
        return 1
    fi

    echo -e "${YELLOW}启动服务（端口：$SERVER_PORT）...${NC}"

    nohup python nas_ai.py > "$SERVER_LOG" 2>&1 &
    SERVER_PID=$!
    echo "$SERVER_PID" > "$SERVER_PID_FILE"

    # 等待服务启动（最多等待 30 秒，NAS 上 sync_production_receivers 可能较慢）
    echo -e "${BLUE}等待服务启动...${NC}"
    WAIT_MAX=30
    i=1
    while [ $i -le $WAIT_MAX ]; do
        if curl -s -o /dev/null --connect-timeout 2 "http://127.0.0.1:$SERVER_PORT/" 2>/dev/null; then
            echo -e "${GREEN}✅ NAS AI 服务已启动，PID: $SERVER_PID${NC}"
            echo -e "${BLUE}访问地址：http://localhost:$SERVER_PORT${NC}"
            echo -e "${YELLOW}日志文件：$SERVER_LOG${NC}"
            cd "$PROJECT_ROOT"
            return 0
        fi
        printf "\r${BLUE}等待中... %d/%d 秒${NC}" "$i" "$WAIT_MAX"
        sleep 1
        i=$((i + 1))
    done
    echo ""

    # 启动失败
    echo -e "${RED}❌ 服务启动超时（${WAIT_MAX}秒）！请检查日志：$SERVER_LOG${NC}"
    echo -e "${RED}最近 10 行日志：${NC}"
    tail -n 10 "$SERVER_LOG"
    rm -f "$SERVER_PID_FILE"
    cd "$PROJECT_ROOT"
    return 1
}

# 获取占用指定端口的进程 PID（兼容 lsof/ss/netstat/fuser，部分 NAS 可能无 lsof）
get_port_pids() {
    local port=$1
    local pids=""
    if command -v lsof >/dev/null 2>&1; then
        pids=$(lsof -ti :$port 2>/dev/null)
    fi
    if [ -z "$pids" ] && command -v ss >/dev/null 2>&1; then
        pids=$(ss -tlnp 2>/dev/null | grep ":$port " | grep -oE 'pid=[0-9]+' | cut -d= -f2 | sort -u)
    fi
    if [ -z "$pids" ] && command -v netstat >/dev/null 2>&1; then
        pids=$(netstat -tlnp 2>/dev/null | grep ":$port " | awk '{split($7, a, "/"); print a[1]}' | grep -E '^[0-9]+$' | sort -u)
    fi
    echo "$pids"
}

# 递归终止进程及其所有子进程（类似 Windows taskkill /T）
kill_process_tree() {
    local pid=$1
    local sig=${2:-TERM}
    [ -z "$pid" ] && return
    if ! ps -p "$pid" > /dev/null 2>&1; then
        return
    fi
    # 先终止所有子进程
    local children
    children=$(pgrep -P "$pid" 2>/dev/null)
    for child in $children; do
        kill_process_tree "$child" "$sig"
    done
    kill -"$sig" "$pid" 2>/dev/null
}

# 获取属于本项目的 python nas_ai.py 进程 PID（通过 cwd 匹配，避免误杀其他项目）
get_run_py_pids() {
    local pids=""
    local backend_dir="$PROJECT_ROOT/backend"
    local real_backend
    real_backend=$(readlink -f "$backend_dir" 2>/dev/null || realpath "$backend_dir" 2>/dev/null || echo "$backend_dir")
    for pid in $(pgrep -f "python.*nas_ai\.py" 2>/dev/null); do
        [ -z "$pid" ] && continue
        [ ! -d "/proc/$pid" ] && continue
        local cwd
        cwd=$(readlink -f "/proc/$pid/cwd" 2>/dev/null) || cwd=$(readlink "/proc/$pid/cwd" 2>/dev/null)
        [ -z "$cwd" ] && continue
        # 匹配 backend 目录或其子目录（兼容相对/绝对路径）
        case "$cwd" in
            "$real_backend"|"$real_backend"/*) pids="$pids $pid" ;;
            "$backend_dir"|"$backend_dir"/*) pids="$pids $pid" ;;
        esac
    done
    echo "$pids" | tr -s ' ' | xargs
}

# 按进程名终止本项目的 nas_ai.py（用于端口检测失败时的兜底清理）
kill_run_py_by_name() {
    local pids
    pids=$(get_run_py_pids)
    if [ -n "$pids" ]; then
        echo -e "${YELLOW}检测到残留的 nas_ai.py 进程 (PID: $pids)，正在终止...${NC}"
        for pid in $pids; do
            [ -n "$pid" ] && kill_process_tree "$pid" TERM
        done
        sleep 2
        pids=$(get_run_py_pids)
        if [ -n "$pids" ]; then
            for pid in $pids; do
                [ -n "$pid" ] && kill_process_tree "$pid" 9
            done
        fi
    fi
}

# 停止后端服务
stop_server() {
    echo -e "${RED}=== 停止 NAS AI 服务 ===${NC}"
    local killed=0
    # 1. 尝试通过 PID 文件停止（含子进程树）
    if [ -f "$SERVER_PID_FILE" ]; then
        local pid=$(cat "$SERVER_PID_FILE")
        if ps -p "$pid" > /dev/null 2>&1; then
            echo -e "${YELLOW}正在终止进程及子进程 (PID: $pid)...${NC}"
            kill_process_tree "$pid" TERM
            sleep 2
            if ps -p "$pid" > /dev/null 2>&1; then
                kill_process_tree "$pid" 9
            fi
            killed=1
            echo -e "${GREEN}NAS AI 服务已停止${NC}"
        else
            echo -e "${YELLOW}PID 文件中的进程不存在${NC}"
        fi
        rm -f "$SERVER_PID_FILE"
    fi
    # 2. 若端口仍被占用（可能 PID 文件过期），按端口终止进程树
    local port_pids
    port_pids=$(get_port_pids $SERVER_PORT)
    if [ -n "$port_pids" ]; then
        echo -e "${YELLOW}检测到端口 $SERVER_PORT 被占用，正在终止...${NC}"
        for ppid in $port_pids; do
            kill_process_tree "$ppid" TERM
        done
        sleep 2
        port_pids=$(get_port_pids $SERVER_PORT)
        if [ -n "$port_pids" ]; then
            for ppid in $port_pids; do
                [ -n "$ppid" ] && kill_process_tree "$ppid" 9
            done
        fi
        echo -e "${GREEN}NAS AI 服务已停止${NC}"
        killed=1
    fi
    # 3. 兜底：按进程名终止本项目的 nas_ai.py（处理孤儿进程或端口检测失败的情况）
    kill_run_py_by_name
    if [ $killed -eq 0 ]; then
        echo -e "${YELLOW}NAS AI 服务未运行${NC}"
    fi
}

# 重启服务
restart_server() {
    echo -e "${BLUE}=== 重启 NAS AI 服务 ===${NC}"
    stop_server
    sleep 2
    start_server
}

# 查看服务状态
status_server() {
    echo -e "${BLUE}=== NAS AI 服务状态 ===${NC}"
    check_service "$SERVER_PID_FILE" "NAS AI 服务"

    if [ -f "$SERVER_PID_FILE" ]; then
        local pid=$(cat "$SERVER_PID_FILE")
        if ps -p "$pid" > /dev/null 2>&1; then
            echo -e "${BLUE}服务地址：http://localhost:$SERVER_PORT${NC}"
        fi
    fi
    echo -e "${BLUE}====================${NC}"
}

# 查看日志
view_logs() {
    echo -e "${BLUE}=== NAS AI 服务日志 ===${NC}"
    if [ -f "$SERVER_LOG" ]; then
        tail -n 50 "$SERVER_LOG"
    else
        echo -e "${YELLOW}日志文件不存在${NC}"
    fi
}

# 系统更新功能
update_system() {
    echo -e "${BLUE}=== 系统更新 ===${NC}"

    # 1. 停止服务
    echo -e "${YELLOW}1. 停止服务...${NC}"
    stop_server

    # 2. 执行 git pull
    echo -e "${YELLOW}2. 拉取最新代码 (git pull)...${NC}"
    cd "$PROJECT_ROOT"
    git pull

    if [ $? -ne 0 ]; then
        echo -e "${RED}Git pull 失败，请检查网络连接或权限设置${NC}"
        return 1
    fi

    # 3. 更新后端依赖
    echo -e "${YELLOW}3. 更新后端依赖...${NC}"
    cd "$PROJECT_ROOT/backend"
    if [ ! -d ".venv" ] && [ ! -d "venv" ]; then
        echo -e "${YELLOW}虚拟环境不存在，创建中...${NC}"
        python3 -m venv .venv
    fi
    if [ -d ".venv" ]; then
        source .venv/bin/activate
    else
        source venv/bin/activate
    fi
    pip install -r requirements.txt
    if [ $? -ne 0 ]; then
        echo -e "${RED}后端依赖安装失败${NC}"
        return 1
    fi

    # 4. 更新前端依赖并构建
    echo -e "${YELLOW}4. 更新前端依赖并构建...${NC}"
    cd "$PROJECT_ROOT/frontend"
    npm install --silent
    npm run build
    if [ $? -ne 0 ]; then
        echo -e "${RED}前端构建失败${NC}"
        return 1
    fi

    # 5. 启动服务
    echo -e "${YELLOW}5. 启动服务...${NC}"
    cd "$PROJECT_ROOT"
    start_server

    echo -e "${GREEN}=== 系统更新完成 ===${NC}"
}

# 重置 soul 和 rules（用 backend/defaults/ 中的默认文件覆盖 workspace）
reset_soul_rules() {
    echo -e "${BLUE}=== 重置 soul 和 rules ===${NC}"
    echo -e "${YELLOW}将用 backend/defaults/ 中的默认内容覆盖 workspace/soul.md 和 workspace/rules.md${NC}"
    echo -e -n "${BLUE}请确认操作 (y/N): ${NC}"
    read confirm
    if [ "$confirm" != "y" ] && [ "$confirm" != "Y" ]; then
        echo -e "${YELLOW}已取消${NC}"
        return
    fi

    local default_soul="$PROJECT_ROOT/backend/defaults/soul.md"
    local default_rules="$PROJECT_ROOT/backend/defaults/rules.md"
    local workspace_dir="$PROJECT_ROOT/workspace"

    if [ ! -f "$default_soul" ] || [ ! -f "$default_rules" ]; then
        echo -e "${RED}默认文件不存在，请检查 backend/defaults/soul.md 和 rules.md${NC}"
        return 1
    fi

    mkdir -p "$workspace_dir"
    cp "$default_soul" "$workspace_dir/soul.md"
    cp "$default_rules" "$workspace_dir/rules.md"
    echo -e "${GREEN}soul.md 和 rules.md 已重置为默认内容${NC}"
}

# 修复 PostgreSQL 序列（迁移后 duplicate key 错误时使用）
fix_pg_sequences() {
    echo -e "${BLUE}=== 修复 PostgreSQL 自增序列 ===${NC}"
    echo -e "${YELLOW}适用于：迁移后发送聊天消息报 duplicate key 错误${NC}"
    cd "$PROJECT_ROOT/backend"
    if [ -d ".venv" ]; then
        source .venv/bin/activate
    else
        source venv/bin/activate
    fi
    python fix_pg_sequences.py
    cd "$PROJECT_ROOT"
}

# 数据迁移：SQLite -> 当前配置的数据库（如 PostgreSQL）
migrate_data() {
    echo -e "${BLUE}=== 数据迁移（SQLite -> 当前配置数据库）===${NC}"
    echo -e "${YELLOW}将把 SQLite 数据迁移到 .env 中 DATABASE_URL 指定的数据库（如 PostgreSQL）${NC}"
    echo -e -n "${BLUE}请确认操作 (y/N): ${NC}"
    read confirm
    if [ "$confirm" != "y" ] && [ "$confirm" != "Y" ]; then
        echo -e "${YELLOW}已取消${NC}"
        return
    fi

    echo -e "${YELLOW}1. 停止服务...${NC}"
    stop_server
    sleep 2

    echo -e "${YELLOW}2. 执行数据迁移...${NC}"
    cd "$PROJECT_ROOT/backend"
    if [ -d ".venv" ]; then
        source .venv/bin/activate
    else
        source venv/bin/activate
    fi
    python migrate_sqlite_to_db.py
    if [ $? -eq 0 ]; then
        echo -e "${GREEN}3. 迁移完成，是否启动服务？(y/N): ${NC}"
        read start_confirm
        if [ "$start_confirm" = "y" ] || [ "$start_confirm" = "Y" ]; then
            cd "$PROJECT_ROOT"
            start_server
        fi
    else
        echo -e "${RED}数据迁移失败${NC}"
    fi
    cd "$PROJECT_ROOT"
}

# 重置数据库（保留 ai_models、system_context）
reset_db() {
    echo -e "${BLUE}=== 重置数据库 ===${NC}"
    echo -e "${YELLOW}将删除除 ai_models、system_context 外的所有表，清空会话、消息、用户、技能、工具等${NC}"
    echo -e -n "${BLUE}请确认操作 (y/N): ${NC}"
    read confirm
    if [ "$confirm" != "y" ] && [ "$confirm" != "Y" ]; then
        echo -e "${YELLOW}已取消${NC}"
        return
    fi

    echo -e "${YELLOW}1. 停止服务...${NC}"
    stop_server
    sleep 2

    echo -e "${YELLOW}2. 执行数据库重置...${NC}"
    cd "$PROJECT_ROOT/backend"
    if [ -d ".venv" ]; then
        source .venv/bin/activate
    else
        source venv/bin/activate
    fi
    python reset_db_except_ai_model.py
    if [ $? -eq 0 ]; then
        echo -e "${GREEN}3. 数据库重置完成，是否启动服务？(y/N): ${NC}"
        read start_confirm
        if [ "$start_confirm" = "y" ] || [ "$start_confirm" = "Y" ]; then
            cd "$PROJECT_ROOT"
            start_server
        fi
    else
        echo -e "${RED}数据库重置失败${NC}"
    fi
    cd "$PROJECT_ROOT"
}

# 构建前端
build_frontend() {
    echo -e "${BLUE}=== 构建前端 ===${NC}"
    cd "$PROJECT_ROOT/frontend"

    echo -e "${YELLOW}安装依赖...${NC}"
    npm install --silent

    echo -e "${YELLOW}构建生产版本...${NC}"
    npm run build

    if [ $? -eq 0 ]; then
        echo -e "${GREEN}前端构建完成${NC}"
        echo -e "${BLUE}构建目录：$PROJECT_ROOT/frontend/dist${NC}"
    else
        echo -e "${RED}前端构建失败${NC}"
    fi

    cd "$PROJECT_ROOT"
}

# 显示菜单
show_menu() {
    echo -e "\n${BLUE}=========================================${NC}"
    echo -e "${BLUE}         NAS AI 项目管理工具            ${NC}"
    echo -e "${BLUE}=========================================${NC}"
    echo -e "${GREEN}1. ${YELLOW}启动服务${NC}"
    echo -e "${GREEN}2. ${YELLOW}停止服务${NC}"
    echo -e "${GREEN}3. ${YELLOW}重启服务${NC}"
    echo -e "${GREEN}4. ${YELLOW}查看状态${NC}"
    echo -e "${GREEN}5. ${YELLOW}构建前端${NC}"
    echo -e "${GREEN}6. ${YELLOW}系统更新${NC}"
    echo -e "${GREEN}7. ${YELLOW}数据迁移（SQLite -> 当前配置数据库如 PG）${NC}"
    echo -e "${GREEN}8. ${YELLOW}修复 PostgreSQL 序列（迁移后 duplicate key 错误）${NC}"
    echo -e "${GREEN}9. ${YELLOW}重置数据库（保留 ai_model、system_context）${NC}"
    echo -e "${GREEN}10. ${YELLOW}重置 soul 和 rules${NC}"
    echo -e "${GREEN}11. ${YELLOW}退出${NC}"
    echo -e "${BLUE}=========================================${NC}"
}

# 命令行参数处理
case "$1" in
    start)
        start_server
        exit 0
        ;;
    stop)
        stop_server
        exit 0
        ;;
    restart)
        restart_server
        exit 0
        ;;
    status)
        status_server
        exit 0
        ;;
    build)
        build_frontend
        exit 0
        ;;
    update)
        update_system
        exit 0
        ;;
    migrate-db)
        migrate_data
        exit 0
        ;;
    fix-pg-sequences)
        fix_pg_sequences
        exit 0
        ;;
    reset-db)
        reset_db
        exit 0
        ;;
    reset-soul-rules)
        reset_soul_rules
        exit 0
        ;;
    *)
        # 交互模式
        main() {
            while true; do
                show_menu
                echo -e -n "${BLUE}请选择操作 (1-11): ${NC}"
                read choice

                case $choice in
                    1)
                        start_server
                        ;;
                    2)
                        stop_server
                        ;;
                    3)
                        restart_server
                        ;;
                    4)
                        status_server
                        ;;
                    5)
                        build_frontend
                        ;;
                    6)
                        update_system
                        ;;
                    7)
                        migrate_data
                        ;;
                    8)
                        fix_pg_sequences
                        ;;
                    9)
                        reset_db
                        ;;
                    10)
                        reset_soul_rules
                        ;;
                    11)
                        echo -e "${GREEN}退出项目管理工具${NC}"
                        exit 0
                        ;;
                    *)
                        echo -e "${RED}无效选择，请输入 1-11 之间的数字${NC}"
                        ;;
                esac
            done
        }
        main
        ;;
esac
