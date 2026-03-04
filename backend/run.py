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
    info(f"应用启动，监听端口：{Config.PORT}")
    # 使用 socketio.run 代替 app.run 以支持 WebSocket
    socketio.run(
        app,
        debug=Config.DEBUG,
        host=Config.HOST,
        port=Config.PORT,
        allow_unsafe_werkzeug=True
    )
