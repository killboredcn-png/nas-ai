"""
添加 avatar_url 字段的迁移脚本
"""
from app import create_app
from app.models.base import db

def migrate():
    app = create_app()
    
    with app.app_context():
        print("正在添加 avatar_url 字段到 users 表...")
        
        # 执行 SQL 添加字段
        try:
            db.session.execute(db.text('ALTER TABLE users ADD COLUMN avatar_url VARCHAR(512)'))
            db.session.commit()
            print("✅ avatar_url 字段添加成功！")
        except Exception as e:
            if 'duplicate column' in str(e).lower() or 'already exists' in str(e).lower():
                print("⚠️ avatar_url 字段已存在，无需迁移")
            else:
                print(f"❌ 添加字段失败：{str(e)}")
            db.session.rollback()

if __name__ == '__main__':
    migrate()
