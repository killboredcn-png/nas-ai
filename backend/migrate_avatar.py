"""
添加 avatar_url 字段的迁移脚本
"""
import sqlite3

def migrate():
    print("正在添加 avatar_url 字段到 users 表...")
    
    # 直接使用 sqlite3 连接
    conn = sqlite3.connect('nas_ai.db')
    cursor = conn.cursor()
    
    try:
        # 执行 SQL 添加字段
        cursor.execute('ALTER TABLE users ADD COLUMN avatar_url VARCHAR(512)')
        conn.commit()
        print("✅ avatar_url 字段添加成功！")
    except Exception as e:
        if 'duplicate column' in str(e).lower() or 'already exists' in str(e).lower():
            print("⚠️ avatar_url 字段已存在，无需迁移")
        else:
            print(f"❌ 添加字段失败：{str(e)}")
        conn.rollback()
    finally:
        conn.close()

if __name__ == '__main__':
    migrate()
