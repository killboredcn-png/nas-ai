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
    
    # 数据库配置：可选 PostgreSQL，未配置时使用 SQLite
    # PostgreSQL: DATABASE_URL=postgresql://user:password@host:5432/dbname
    # SQLite: 不设置 DATABASE_URL 或留空
    _db_url = os.environ.get('DATABASE_URL', '').strip()
    if _db_url:
        # 若为 postgresql:// 且未指定驱动，自动使用 psycopg2
        if _db_url.startswith('postgresql://') and '+' not in _db_url.split('://')[0]:
            _db_url = _db_url.replace('postgresql://', 'postgresql+psycopg2://', 1)
        SQLALCHEMY_DATABASE_URI = _db_url
    else:
        SQLALCHEMY_DATABASE_URI = 'sqlite:///nas_ai.db'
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
    # 允许所有来源的 CORS（生产环境建议指定具体域名）
    SOCKETIO_CORS_ORIGINS = os.environ.get('SOCKETIO_CORS_ORIGINS', '*').split(',')
    
    # 服务配置
    HOST = os.environ.get('HOST', '0.0.0.0')
    PORT = int(os.environ.get('PORT', 18123))

    # 聊天配置
    # AI 回复最大工具调用轮次，防止无限循环。默认 10，范围 1-50
    _max_iter = int(os.environ.get('MAX_TOOL_ITERATIONS', '10'))
    MAX_TOOL_ITERATIONS = max(1, min(50, _max_iter))
