#!/usr/bin/env python3
"""
修复 PostgreSQL 自增序列脚本
适用于：已完成 SQLite -> PostgreSQL 迁移，但新插入时报 duplicate key 的情况
原因：迁移时数据带入了显式 id，PostgreSQL 序列未同步，导致下次插入重复 id
用法：python fix_pg_sequences.py
"""
import sys
import os

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from dotenv import load_dotenv
load_dotenv()


def fix_sequences():
    """重置当前 DATABASE_URL 指向的 PostgreSQL 中所有自增序列"""
    target_url = os.environ.get('DATABASE_URL', '').strip()
    if not target_url:
        print("[ERROR] 未配置 DATABASE_URL")
        sys.exit(1)

    if 'sqlite' in target_url.lower():
        print("[INFO] 当前为 SQLite，无需修复序列")
        sys.exit(0)

    if target_url.startswith('postgresql://') and '+' not in target_url.split('://')[0]:
        target_url = target_url.replace('postgresql://', 'postgresql+psycopg2://', 1)

    from sqlalchemy import create_engine, text
    from app import create_app
    from app.models.base import db
    import app.models  # noqa: F401 确保模型已注册

    app = create_app()
    with app.app_context():
        engine = db.engine
        metadata = db.metadata

    if 'postgresql' not in str(engine.url).lower():
        print("[INFO] 非 PostgreSQL 数据库，无需修复")
        sys.exit(0)

    print("正在重置 PostgreSQL 自增序列...")
    with engine.connect() as conn:
        for table in metadata.sorted_tables:
            pk_cols = [c for c in table.primary_key.columns if c.autoincrement]
            for col in pk_cols:
                seq_sql = text("SELECT pg_get_serial_sequence(:tbl, :col)")
                row = conn.execute(seq_sql, {"tbl": table.name, "col": col.name}).fetchone()
                if row and row[0]:
                    seq_name = str(row[0]).replace("'", "''")
                    tbl = table.name.replace('"', '""')
                    col_name = col.name.replace('"', '""')
                    reset_sql = text(
                        f"SELECT setval('{seq_name}', COALESCE((SELECT MAX(\"{col_name}\") FROM \"{tbl}\"), 0))"
                    )
                    try:
                        conn.execute(reset_sql)
                        conn.commit()
                        print(f"  已重置 {seq_name}")
                    except Exception as e:
                        print(f"  [WARN] {seq_name} 失败: {e}")

    print("\n✅ 序列修复完成，可重新尝试发送聊天消息")


if __name__ == '__main__':
    fix_sequences()
