"""
应用入口模块
"""
from app import create_app
from api.websocket_chat import init_socketio
from config import Config
from utils.logger import info

# 创建 Flask 应用
app = create_app()

# 初始化 SocketIO
socketio = init_socketio(app)

if __name__ == '__main__':
    # 启动已启用聊天工具的消息接收器（需在 __main__ 内，避免 Windows multiprocessing spawn 报错）
    try:
        from services.feishu_receiver import sync_production_receivers
        sync_production_receivers()
    except Exception as e:
        from utils.logger import logger
        logger.warning('启动聊天工具接收器失败: %s', e)

    # 启动计划任务调度器（每分钟检查并执行到期任务）
    try:
        from services.plan_task_scheduler import start_scheduler
        start_scheduler()
    except Exception as e:
        from utils.logger import logger
        logger.warning('启动计划任务调度器失败: %s', e)

    info(f"应用启动，监听端口：{Config.PORT}")
    # 使用 socketio.run 代替 app.run 以支持 WebSocket
    socketio.run(
        app,
        debug=Config.DEBUG,
        host=Config.HOST,
        port=Config.PORT,
        allow_unsafe_werkzeug=True
    )
