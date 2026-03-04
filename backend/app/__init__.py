from flask import Flask
from flask_cors import CORS
from api import test
from api.auth import auth_bp
from api.models import models_bp
from api.chat import chat_bp
from config import Config
from app.models.base import db
from app.models.user import User

# 创建全局应用实例引用
app = None


def create_app():
    global app
    app = Flask(__name__)
    app.config.from_object(Config)

    CORS(app, supports_credentials=True)

    # 初始化数据库
    db.init_app(app)

    # 创建数据库表并初始化 admin 用户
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
            print(f"Admin user '{Config.ADMIN_USERNAME}' created")
        else:
            # 更新密码（如果.env 中的密码有变化）
            admin_user.set_password(Config.ADMIN_PASSWORD)
            db.session.commit()

    # 注册蓝图
    app.register_blueprint(test.test_bp)
    app.register_blueprint(auth_bp, url_prefix='/api/auth')
    app.register_blueprint(models_bp, url_prefix='/api')
    app.register_blueprint(chat_bp, url_prefix='/api')

    return app
