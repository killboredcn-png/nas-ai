import os
from dotenv import load_dotenv

load_dotenv()

# 单一配置，不再区分开发和生产环境
class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'hard-to-guess-string'
    DEBUG = True  # 保持调试模式开启

    SQLALCHEMY_DATABASE_URI = 'sqlite:///nas_ai.db'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    # Admin user configuration (single-user mode)
    ADMIN_USERNAME = os.environ.get('ADMIN_USERNAME') or 'admin'
    ADMIN_PASSWORD = os.environ.get('ADMIN_PASSWORD') or 'admin123'