"""
Postgres 数据库操作工具
"""
from datetime import date, datetime, time
from decimal import Decimal
from urllib.parse import urlparse, urlunparse
from typing import Any, Dict, Optional

from app.tools.base import ToolRegistry


def _to_json_safe(val: Any) -> Any:
    """将 PostgreSQL 返回的类型转为 JSON 可序列化格式（如 datetime、Decimal）"""
    if val is None:
        return None
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    if isinstance(val, time):
        return val.isoformat()
    if isinstance(val, Decimal):
        return float(val) if val % 1 else int(val)
    if isinstance(val, bytes):
        try:
            return val.decode('utf-8')
        except Exception:
            return val.hex()
    if isinstance(val, (list, tuple)):
        return [_to_json_safe(v) for v in val]
    if isinstance(val, dict):
        return {k: _to_json_safe(v) for k, v in val.items()}
    return val

try:
    import psycopg2
    from psycopg2 import sql
    from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
except ImportError:
    psycopg2 = None


def _get_db_url(skill_config: Optional[Dict]) -> tuple:
    """
    获取数据库连接串。仅使用技能配置中的 database_url。
    返回 (url, error)
    """
    cfg = (skill_config or {}) if isinstance(skill_config, dict) else {}
    cfg_url = cfg.get('database_url') or cfg.get('url')
    if cfg_url and str(cfg_url).strip():
        return str(cfg_url).strip(), None
    return None, '未配置数据库连接。请在技能配置中设置 database_url（必填）'


def _url_with_database(url: str, database: str) -> str:
    """将连接串中的数据库名替换为指定数据库"""
    parsed = urlparse(url)
    path = '/' + database
    if parsed.query:
        path += '?' + parsed.query
    return urlunparse(parsed._replace(path=path))


def _normalize_url(url: str) -> str:
    """psycopg2 使用 postgresql:// 即可"""
    if url.startswith('postgresql://') and '+' not in url.split('://')[0]:
        return url
    return url.replace('postgresql+psycopg2://', 'postgresql://', 1)


def _result_to_string(result, success):
    if not success:
        return str(result.get('error', result)) if isinstance(result, dict) else str(result)
    if isinstance(result, dict):
        if result.get('error'):
            return result['error']
        if 'databases' in result:
            return f"共 {len(result['databases'])} 个数据库"
        if 'tables' in result:
            return f"共 {len(result['tables'])} 个表"
        if 'rows' in result:
            return f"查询到 {len(result.get('rows', []))} 行"
        if 'columns' in result:
            return f"表结构：{len(result['columns'])} 列"
        if result.get('message'):
            return result['message']
    return str(result)


@ToolRegistry.register(
    name='postgres_create_db_user',
    description='创建 Postgres 数据库和用户，并授予该用户对该数据库的完整权限。使用技能配置中的 database_url 连接，权限不足时报错',
    parameters={
        'type': 'object',
        'properties': {
            'db_name': {'type': 'string', 'description': '要创建的数据库名'},
            'db_user': {'type': 'string', 'description': '要创建的用户名'},
            'db_password': {'type': 'string', 'description': '新用户密码'},
        },
        'required': ['db_name', 'db_user', 'db_password']
    },
    result_to_string=_result_to_string,
)
def postgres_create_db_user(
    db_name: str = '',
    db_user: str = '',
    db_password: str = '',
    skill_config: dict = None,
    **kwargs
) -> dict:
    """创建数据库和用户，使用配置中的 database_url"""
    if not psycopg2:
        return {'error': '需要安装 psycopg2-binary: pip install psycopg2-binary'}
    if not all([db_name, db_user, db_password]):
        return {'error': '缺少必填参数：db_name, db_user, db_password'}

    db_url, err = _get_db_url(skill_config)
    if err:
        return {'error': err}

    admin_url = _url_with_database(_normalize_url(db_url), 'postgres')
    conn = None
    try:
        conn = psycopg2.connect(admin_url)
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        cur = conn.cursor()

        cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (db_user,))
        if cur.fetchone():
            msg_user = f'用户 {db_user} 已存在，跳过创建'
        else:
            cur.execute(
                sql.SQL("CREATE USER {} WITH PASSWORD %s").format(sql.Identifier(db_user)),
                (db_password,),
            )
            msg_user = f'已创建用户: {db_user}'

        cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (db_name,))
        if cur.fetchone():
            msg_db = f'数据库 {db_name} 已存在，跳过创建'
        else:
            cur.execute(
                sql.SQL("CREATE DATABASE {} OWNER {}").format(
                    sql.Identifier(db_name), sql.Identifier(db_user)
                ),
            )
            msg_db = f'已创建数据库: {db_name}'

        cur.execute(
            sql.SQL("GRANT ALL PRIVILEGES ON DATABASE {} TO {}").format(
                sql.Identifier(db_name), sql.Identifier(db_user)
            ),
        )

        conn2 = psycopg2.connect(_url_with_database(_normalize_url(db_url), db_name))
        conn2.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        cur2 = conn2.cursor()
        cur2.execute(sql.SQL("GRANT ALL ON SCHEMA public TO {}").format(sql.Identifier(db_user)))
        cur2.execute(sql.SQL("GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO {}").format(sql.Identifier(db_user)))
        cur2.execute(sql.SQL("GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO {}").format(sql.Identifier(db_user)))
        cur2.execute(sql.SQL("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO {}").format(sql.Identifier(db_user)))
        conn2.close()

        return {'message': f'{msg_user}；{msg_db}；已授予 {db_user} 对 {db_name} 的完整权限'}
    except psycopg2.Error as e:
        err_msg = str(e)
        if 'permission' in err_msg.lower() or 'privilege' in err_msg.lower() or 'must be owner' in err_msg.lower():
            return {'error': '权限不足'}
        return {'error': err_msg}
    finally:
        if conn:
            conn.close()


@ToolRegistry.register(
    name='postgres_list_databases',
    description='查询 Postgres 中所有数据库',
    parameters={
        'type': 'object',
        'properties': {},
        'required': []
    },
    result_to_string=_result_to_string,
)
def postgres_list_databases(skill_config: dict = None, **kwargs) -> dict:
    """查询所有数据库"""
    if not psycopg2:
        return {'error': '需要安装 psycopg2-binary: pip install psycopg2-binary'}
    db_url, err = _get_db_url(skill_config)
    if err:
        return {'error': err}
    try:
        conn = psycopg2.connect(_normalize_url(db_url))
        cur = conn.cursor()
        cur.execute("SELECT datname FROM pg_database WHERE datistemplate = false ORDER BY datname")
        rows = cur.fetchall()
        databases = [r[0] for r in rows]
        cur.close()
        conn.close()
        return {'databases': databases}
    except psycopg2.Error as e:
        return {'error': str(e)}


@ToolRegistry.register(
    name='postgres_list_tables',
    description='查询指定数据库中的所有表',
    parameters={
        'type': 'object',
        'properties': {
            'database': {'type': 'string', 'description': '数据库名'},
        },
        'required': ['database']
    },
    result_to_string=_result_to_string,
)
def postgres_list_tables(database: str = '', skill_config: dict = None, **kwargs) -> dict:
    """查询指定数据库中的所有表"""
    if not psycopg2:
        return {'error': '需要安装 psycopg2-binary: pip install psycopg2-binary'}
    if not (database or '').strip():
        return {'error': '缺少必填参数：database'}
    db_url, err = _get_db_url(skill_config)
    if err:
        return {'error': err}
    target_url = _url_with_database(_normalize_url(db_url), database.strip())
    try:
        conn = psycopg2.connect(target_url)
        cur = conn.cursor()
        cur.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename",
        )
        rows = cur.fetchall()
        tables = [r[0] for r in rows]
        cur.close()
        conn.close()
        return {'tables': tables}
    except psycopg2.Error as e:
        return {'error': str(e)}


@ToolRegistry.register(
    name='postgres_query_sql',
    description='执行 SQL 查询，仅允许 SELECT 语句',
    parameters={
        'type': 'object',
        'properties': {
            'sql': {'type': 'string', 'description': '要执行的 SELECT 语句'},
        },
        'required': ['sql']
    },
    result_to_string=_result_to_string,
)
def postgres_query_sql(
    sql: str = '',
    skill_config: dict = None,
    **kwargs
) -> dict:
    """执行 SQL 查询，仅允许 SELECT"""
    if not psycopg2:
        return {'error': '需要安装 psycopg2-binary: pip install psycopg2-binary'}
    sql_text = (sql or kwargs.get('sql', '')).strip()
    if not sql_text:
        return {'error': '请提供 sql 参数'}
    if not sql_text.upper().strip().startswith('SELECT'):
        return {'error': '仅允许 SELECT 语句'}

    db_url, err = _get_db_url(skill_config)
    if err:
        return {'error': err}
    try:
        conn = psycopg2.connect(_normalize_url(db_url))
        cur = conn.cursor()
        cur.execute(sql_text)
        if cur.description:
            columns = [d[0] for d in cur.description]
            rows = [_to_json_safe(list(r)) for r in cur.fetchall()]
            conn.close()
            return {'columns': columns, 'rows': rows}
        conn.close()
        return {'message': '执行成功'}
    except psycopg2.Error as e:
        return {'error': str(e)}


@ToolRegistry.register(
    name='postgres_describe_table',
    description='查询表结构，返回列名、类型、可空、默认值等',
    parameters={
        'type': 'object',
        'properties': {
            'table': {'type': 'string', 'description': '表名'},
        },
        'required': ['table']
    },
    result_to_string=_result_to_string,
)
def postgres_describe_table(
    table: str = '',
    skill_config: dict = None,
    **kwargs
) -> dict:
    """查询表结构"""
    if not psycopg2:
        return {'error': '需要安装 psycopg2-binary: pip install psycopg2-binary'}
    table = (table or kwargs.get('table_name', '')).strip()
    if not table:
        return {'error': '请提供 table 参数'}

    db_url, err = _get_db_url(skill_config)
    if err:
        return {'error': err}
    try:
        conn = psycopg2.connect(_normalize_url(db_url))
        cur = conn.cursor()
        cur.execute(
            """
            SELECT column_name, data_type, character_maximum_length, is_nullable, column_default
            FROM information_schema.columns
            WHERE table_schema = 'public' AND table_name = %s
            ORDER BY ordinal_position
            """,
            (table,),
        )
        rows = cur.fetchall()
        cur.close()
        conn.close()
        if not rows:
            return {'error': f'表 public.{table} 不存在或为空'}
        columns = [
            {
                'name': r[0],
                'type': (r[1] or '') + (f'({r[2]})' if r[2] else ''),
                'nullable': r[3] == 'YES',
                'default': str(r[4])[:80] if r[4] else None,
            }
            for r in rows
        ]
        return {'columns': columns}
    except psycopg2.Error as e:
        return {'error': str(e)}
