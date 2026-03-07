"""
Flask 应用工厂模块
"""
from flask import Flask
from flask_cors import CORS

from api import test
from api.auth import auth_bp
from api.models import models_bp
from api.chat import chat_bp
from api.knowledge import knowledge_bp

from config import Config
from app.models.base import db
from app.models.user import User
from app.models.system_context import SystemContext
from app.models.tool import Tool

from utils.logger import info
from utils.errors import handle_api_error, handle_exception


def create_app() -> Flask:
    """
    创建并配置 Flask 应用

    Returns:
        配置好的 Flask 应用实例
    """
    app = Flask(__name__)
    app.config.from_object(Config)

    # 初始化 CORS
    CORS(app, supports_credentials=True)

    # 初始化数据库
    db.init_app(app)

    # 注册错误处理器
    app.register_error_handler(404, lambda e: ({'error': '未找到'}, 404))
    app.register_error_handler(500, lambda e: ({'error': '服务器内部错误'}, 500))

    # 创建数据库表并初始化
    with app.app_context():
        db.create_all()

        # 检查并创建 admin 用户
        admin_user = User.query.filter_by(username=Config.ADMIN_USERNAME).first()
        if not admin_user:
            admin_user = User(
                username=Config.ADMIN_USERNAME,
                is_admin=True
            )
            admin_user.set_password(Config.ADMIN_PASSWORD)
            db.session.add(admin_user)
            db.session.commit()
            info(f"Admin user '{Config.ADMIN_USERNAME}' created")
        else:
            # 更新密码
            admin_user.set_password(Config.ADMIN_PASSWORD)
            db.session.commit()

    # 初始化系统上下文（在表创建后）
    with app.app_context():
        try:
            SystemContext.init_default_contexts()
        except Exception as e:
            info(f"初始化系统上下文跳过：{e}")

    # 初始化工具（在表创建后）
    with app.app_context():
        try:
            Tool.init_system_tools()
        except Exception as e:
            info(f"初始化工具跳过：{e}")

    # 注册蓝图
    app.register_blueprint(test.test_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(models_bp, url_prefix='/api')
    app.register_blueprint(chat_bp, url_prefix='/api')
    app.register_blueprint(knowledge_bp, url_prefix='/api')
    
    # 导入并注册工具管理蓝图
    from api.tools import tools_bp
    app.register_blueprint(tools_bp, url_prefix='/api')

    return app
