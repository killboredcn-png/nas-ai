#!/usr/bin/env python3
"""
数据迁移脚本：从 SQLite 迁移到当前配置的数据库（如 PostgreSQL）
使用前请确保 .env 中已配置目标数据库 DATABASE_URL
"""
import sys
import os

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from dotenv import load_dotenv
load_dotenv()


def _reset_postgres_sequences(engine, metadata):
    """重置 PostgreSQL 自增序列，避免迁移后新插入报 duplicate key"""
    from sqlalchemy import text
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
                    # setval(seq, max_id) 使下次 nextval 返回 max_id+1
                    reset_sql = text(
                        f"SELECT setval('{seq_name}', COALESCE((SELECT MAX(\"{col_name}\") FROM \"{tbl}\"), 0))"
                    )
                    try:
                        conn.execute(reset_sql)
                        conn.commit()
                        print(f"  已重置序列 {seq_name}")
                    except Exception as e:
                        print(f"  [WARN] 重置序列 {seq_name} 失败: {e}")


def migrate():
    """从 SQLite 迁移到当前配置的数据库"""
    target_url = os.environ.get('DATABASE_URL', '').strip()
    if not target_url:
        print("[ERROR] 未配置 DATABASE_URL，无法确定目标数据库。请在 .env 中设置 DATABASE_URL（如 PostgreSQL 连接串）")
        sys.exit(1)

    # 目标为 SQLite 时无意义
    if 'sqlite' in target_url.lower():
        print("[ERROR] 目标数据库已是 SQLite，无需迁移。请配置 PostgreSQL 等数据库的 DATABASE_URL")
        sys.exit(1)

    # PostgreSQL 自动使用 psycopg2
    if target_url.startswith('postgresql://') and '+' not in target_url.split('://')[0]:
        target_url = target_url.replace('postgresql://', 'postgresql+psycopg2://', 1)

    backend_dir = os.path.dirname(os.path.abspath(__file__))
    sqlite_paths = [
        os.path.join(backend_dir, 'nas_ai.db'),
        os.path.join(backend_dir, 'instance', 'nas_ai.db'),
    ]
    sqlite_path = os.environ.get('MIGRATE_SQLITE_PATH', '')
    if sqlite_path:
        sqlite_paths = [sqlite_path]
    source_path = None
    for p in sqlite_paths:
        if os.path.isfile(p):
            source_path = p
            break
    if not source_path:
        print(f"[ERROR] 未找到 SQLite 数据库文件，已尝试: {sqlite_paths}")
        sys.exit(1)

    source_url = f'sqlite:///{source_path}'
    print(f"源数据库: {source_path}")
    print(f"目标数据库: {target_url.split('@')[-1] if '@' in target_url else target_url}")

    from sqlalchemy import create_engine, MetaData

    source_engine = create_engine(source_url)
    target_engine = create_engine(target_url)

    # 导入模型以创建目标表结构（使用当前 DATABASE_URL 即目标库）
    from app import create_app
    from app.models.base import db
    import app.models  # 确保所有模型已注册

    app = create_app()
    with app.app_context():
        # 在目标库创建表
        db.create_all()
        target_metadata = db.metadata

    # 按外键依赖顺序获取表（父表在前）
    table_order = [t.name for t in target_metadata.sorted_tables]

    source_metadata = MetaData()
    source_metadata.reflect(bind=source_engine)

    total_rows = 0
    with source_engine.connect() as src_conn, target_engine.connect() as tgt_conn:
        for table_name in table_order:
            if table_name not in source_metadata.tables:
                continue
            src_table = source_metadata.tables[table_name]
            tgt_table = target_metadata.tables.get(table_name)
            if tgt_table is None:
                continue

            rows = src_conn.execute(src_table.select()).fetchall()
            if not rows:
                continue

            # 获取目标表列名及类型（用于 JSON 列转换）
            tgt_columns = [c.name for c in tgt_table.c]
            tgt_json_cols = {
                c.name for c in tgt_table.c
                if type(c.type).__name__ in ('JSON', 'JSONB')
            }
            count = 0
            for row in rows:
                row_dict = dict(row._mapping)
                vals = {}
                for k in tgt_columns:
                    if k not in row_dict:
                        continue
                    v = row_dict[k]
                    # SQLite 将 JSON 存为 TEXT，迁移到 PostgreSQL 时需解析为 dict
                    if k in tgt_json_cols and isinstance(v, str) and v:
                        try:
                            import json
                            v = json.loads(v)
                        except (ValueError, TypeError):
                            pass
                    vals[k] = v
                try:
                    tgt_conn.execute(tgt_table.insert().values(**vals))
                    count += 1
                except Exception as e:
                    print(f"  [WARN] 表 {table_name} 行插入失败: {e}")
            tgt_conn.commit()
            total_rows += count
            print(f"  已迁移 {table_name}: {count} 行")

    # PostgreSQL：迁移后必须重置自增序列，否则新插入会因 id 冲突报 UniqueViolation
    if 'postgresql' in target_url.lower():
        _reset_postgres_sequences(target_engine, target_metadata)

    print(f"\n✅ 迁移完成，共 {total_rows} 行数据")


if __name__ == '__main__':
    migrate()
