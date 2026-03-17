#!/usr/bin/env python3
"""
重置数据库脚本：删除除 ai_models 和 system_context 外的所有表
用于保留模型配置和系统上下文，清空会话、消息、用户、技能、工具等数据
"""
import sys
import os

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app import create_app
from app.models.base import db
from sqlalchemy import text


# 需要删除的表（不含 ai_models、system_context）
TABLES_TO_DROP = [
    'chat_messages',   # 依赖 chat_sessions
    'chat_sessions',   # 依赖 ai_models
    'tool',            # 依赖 skill
    'skill',
    'users',
]


def reset_db():
    """删除除 ai_models 和 system_context 外的所有表"""
    print("正在重置数据库（保留 ai_models、system_context 表）...")

    app = create_app()

    with app.app_context():
        # SQLite 需临时关闭外键检查（PostgreSQL 无需 PRAGMA）
        _is_sqlite = 'sqlite' in str(db.engine.url)
        if _is_sqlite:
            try:
                db.session.execute(text("PRAGMA foreign_keys = OFF"))
                db.session.commit()
            except Exception:
                pass

        for table in TABLES_TO_DROP:
            try:
                db.session.execute(text(f"DROP TABLE IF EXISTS {table}"))
                db.session.commit()
                print(f"  已删除表: {table}")
            except Exception as e:
                print(f"  跳过 {table}: {e}")
                db.session.rollback()

        # 恢复外键检查（仅 SQLite）
        if _is_sqlite:
            try:
                db.session.execute(text("PRAGMA foreign_keys = ON"))
                db.session.commit()
            except Exception:
                pass

        # 重新创建被删除的表
        print("正在重新创建表...")
        db.create_all()

        # 初始化基础数据
        from app.models.user import User
        from app.models.tool import Tool
        from app.models.skill import Skill
        from config import Config

        # admin 用户
        if not User.query.filter_by(username=Config.ADMIN_USERNAME).first():
            admin = User(username=Config.ADMIN_USERNAME, is_admin=True)
            admin.set_password(Config.ADMIN_PASSWORD)
            db.session.add(admin)
            db.session.commit()
            print("  已创建 admin 用户")

        # 工具与技能（system_context 已保留，无需重新初始化）
        try:
            Tool.init_system_tools()
            Skill.init_system_skills()
            print("  已初始化工具与技能")
        except Exception as e:
            print(f"  工具/技能初始化跳过: {e}")

        print("✅ 数据库重置完成！ai_models、system_context 表已保留。")


if __name__ == '__main__':
    reset_db()
