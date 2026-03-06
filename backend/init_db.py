"""
初始化数据库表结构
"""
from flask import Flask
from app.models.base import db
from app.models.user import User
from app.models.system_context import SystemContext
from app.models.tool import Tool
from config import Config

def init_db():
    """
    初始化数据库
    """
    print("正在初始化数据库...")
    
    # 创建Flask应用
    app = Flask(__name__)
    app.config.from_object(Config)
    
    # 初始化数据库
    db.init_app(app)
    
    with app.app_context():
        # 删除所有表
        print("删除现有表...")
        db.drop_all()
        
        # 创建所有表
        print("创建新表...")
        db.create_all()
        
        # 检查users表结构
        print("检查users表结构...")
        from sqlalchemy import inspect
        inspector = inspect(db.engine)
        columns = inspector.get_columns('users')
        print("users表字段:")
        for column in columns:
            print(f"  {column['name']}: {column['type']}")
        
        # 创建admin用户
        print("创建admin用户...")
        admin_user = User(
            username=Config.ADMIN_USERNAME,
            is_admin=True
        )
        admin_user.set_password(Config.ADMIN_PASSWORD)
        db.session.add(admin_user)
        db.session.commit()
        
        print("✅ 数据库初始化完成！")

if __name__ == '__main__':
    init_db()