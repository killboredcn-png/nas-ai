"""
应用配置模块
使用环境变量管理配置，支持开发和生产环境
"""
import os
import secrets
from dotenv import load_dotenv

load_dotenv()


def _get_secret_key() -> str:
    """
    获取密钥，优先使用环境变量，否则生成随机值
    生产环境必须设置 SECRET_KEY 环境变量
    """
    secret_key = os.environ.get('SECRET_KEY')
    if not secret_key:
        # 开发环境生成随机密钥，但会警告
        print("[WARNING] SECRET_KEY 未设置，已生成随机密钥。生产环境请设置环境变量 SECRET_KEY")
        secret_key = secrets.token_hex(32)
    return secret_key


class Config:
    """应用配置类"""
    
    # 安全配置
    SECRET_KEY = _get_secret_key()
    
    # 调试模式 - 从环境变量读取，默认关闭
    DEBUG = os.environ.get('FLASK_DEBUG', 'False').lower() in ('true', '1', 'yes')
    
    # 数据库配置
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or 'sqlite:///nas_ai.db'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    # Session 配置
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SECURE = os.environ.get('SESSION_COOKIE_SECURE', 'False').lower() in ('true', '1', 'yes')
    SESSION_COOKIE_SAMESITE = 'Lax'
    PERMANENT_SESSION_LIFETIME = int(os.environ.get('SESSION_LIFETIME', 86400))  # 默认 24 小时
    
    # 管理员配置
    ADMIN_USERNAME = os.environ.get('ADMIN_USERNAME') or 'admin'
    ADMIN_PASSWORD = os.environ.get('ADMIN_PASSWORD')
    
    # 验证管理员密码是否设置
    if not ADMIN_PASSWORD:
        print("[WARNING] ADMIN_PASSWORD 未设置，使用默认密码不安全！请设置环境变量 ADMIN_PASSWORD")
        ADMIN_PASSWORD = 'admin123'  # 仅在未设置时使用默认值
    
    # SocketIO 配置
    SOCKETIO_CORS_ORIGINS = os.environ.get('SOCKETIO_CORS_ORIGINS',
        'http://localhost:18123,http://127.0.0.1:18123,http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173,http://127.0.0.1:3000').split(',')
    
    # 服务配置
    HOST = os.environ.get('HOST', '0.0.0.0')
    PORT = int(os.environ.get('PORT', 18123))
