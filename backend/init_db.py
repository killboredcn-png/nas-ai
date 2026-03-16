"""
初始化数据库表结构
使用应用模型，确保与运行时代码一致
"""
import sys
import os

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app import create_app
from app.models.base import db
from app.models.user import User
from app.models.tool import Tool
from app.models.skill import Skill
from config import Config


def init_db():
    """
    初始化数据库
    """
    print("正在初始化数据库...")

    app = create_app()

    with app.app_context():
        # 删除所有表
        print("删除现有表...")
        db.drop_all()

        # 创建所有表
        print("创建新表...")
        db.create_all()

        # 检查表结构
        from sqlalchemy import inspect
        inspector = inspect(db.engine)
        for table in ['users', 'tool', 'skill']:
            if inspector.has_table(table):
                columns = inspector.get_columns(table)
                print(f"{table} 表字段:")
                for col in columns:
                    print(f"  {col['name']}: {col['type']}")

        # 创建 admin 用户
        print("创建 admin 用户...")
        admin_user = User(
            username=Config.ADMIN_USERNAME,
            is_admin=True
        )
        admin_user.set_password(Config.ADMIN_PASSWORD)
        db.session.add(admin_user)
        db.session.commit()

        # 初始化系统工具（需在技能之前，以便关联）
        print("初始化系统工具...")
        Tool.init_system_tools()

        # 初始化系统技能（创建技能并关联工具）
        print("初始化系统技能...")
        Skill.init_system_skills()

        # 将 defaults/MEMORY.md 导入长期记忆
        try:
            from services.memory_service import init_long_term_memory_from_defaults
            n = init_long_term_memory_from_defaults()
            if n > 0:
                print(f"已从 defaults/MEMORY.md 导入 {n} 条长期记忆")
        except Exception as e:
            print(f"导入 defaults/MEMORY.md 跳过：{e}")

        print("✅ 数据库初始化完成！")


if __name__ == '__main__':
    init_db()
