"""
Flask 应用工厂模块
"""
import os
from flask import Flask, send_from_directory
from flask_cors import CORS

from api import test
from api.auth import auth_bp
from api.system import system_bp
from api.models import models_bp
from api.chat import chat_bp
from api.knowledge import knowledge_bp
from api.upload import upload_bp

from config import Config
from app.models.base import db
from app.models.user import User
from app.models.system_context import SystemContext
from app.models.skill import Skill
from app.models.tool import Tool
from app.models.chat_tool import ChatTool
from app.models.chat_tool_user import ChatToolUser
from app.models.plan_task import PlanTask

from utils.logger import info
from utils.errors import handle_exception


def create_app() -> Flask:
    """
    创建并配置 Flask 应用

    Returns:
        配置好的 Flask 应用实例
    """
    # 前端构建目录路径
    frontend_build_dir = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        '..',
        'frontend',
        'dist'
    )

    # 初始化 Flask 应用
    app = Flask(__name__, static_folder=frontend_build_dir, static_url_path='/static')
    app.config.from_object(Config)

    # 初始化 CORS
    CORS(app, supports_credentials=True)

    # 初始化数据库
    db.init_app(app)

    # 只注册500错误处理器，404由路由捕获处理
    app.register_error_handler(500, handle_exception)

    # 创建数据库表并初始化
    with app.app_context():
        db.create_all()
        # 迁移：为已有 tool 表添加 skill_id（若不存在）
        try:
            from sqlalchemy import text, inspect
            inspector = inspect(db.engine)
            if inspector.has_table('tool'):
                cols = [c['name'] for c in inspector.get_columns('tool')]
                if 'skill_id' not in cols:
                    db.session.execute(text('ALTER TABLE tool ADD COLUMN skill_id INTEGER'))
                    db.session.commit()
            # 迁移：为已有 skill 表添加 config_schema、config（若不存在）
            if inspector.has_table('skill'):
                skill_cols = [c['name'] for c in inspector.get_columns('skill')]
                if 'config_schema' not in skill_cols:
                    db.session.execute(text('ALTER TABLE skill ADD COLUMN config_schema JSON'))
                    db.session.commit()
                if 'config' not in skill_cols:
                    db.session.execute(text('ALTER TABLE skill ADD COLUMN config JSON'))
                    db.session.commit()
            # 迁移：为 ai_models 添加 avatar_url
            if inspector.has_table('ai_models'):
                ai_cols = [c['name'] for c in inspector.get_columns('ai_models')]
                if 'avatar_url' not in ai_cols:
                    db.session.execute(text('ALTER TABLE ai_models ADD COLUMN avatar_url VARCHAR(512)'))
                    db.session.commit()
            # 迁移：ChatSession 支持聊天工具
            if inspector.has_table('chat_sessions'):
                cs_cols = [c['name'] for c in inspector.get_columns('chat_sessions')]
                if 'source' not in cs_cols:
                    db.session.execute(text('ALTER TABLE chat_sessions ADD COLUMN source VARCHAR(20) DEFAULT \'chat\''))
                    db.session.commit()
                if 'chat_tool_id' not in cs_cols:
                    db.session.execute(text('ALTER TABLE chat_sessions ADD COLUMN chat_tool_id INTEGER'))
                    db.session.commit()
                if 'chat_tool_user_id' not in cs_cols:
                    db.session.execute(text('ALTER TABLE chat_sessions ADD COLUMN chat_tool_user_id INTEGER'))
                    db.session.commit()
                if 'platform_chat_id' not in cs_cols:
                    db.session.execute(text('ALTER TABLE chat_sessions ADD COLUMN platform_chat_id VARCHAR(128)'))
                    db.session.commit()
            # 迁移：ChatMessage 添加 platform_message_id、platform_user_name
            if inspector.has_table('chat_messages'):
                cm_cols = [c['name'] for c in inspector.get_columns('chat_messages')]
                if 'platform_message_id' not in cm_cols:
                    db.session.execute(text('ALTER TABLE chat_messages ADD COLUMN platform_message_id VARCHAR(128)'))
                    db.session.commit()
                if 'platform_user_name' not in cm_cols:
                    db.session.execute(text('ALTER TABLE chat_messages ADD COLUMN platform_user_name VARCHAR(128)'))
                    db.session.commit()
                if 'chat_tool_name' not in cm_cols:
                    db.session.execute(text('ALTER TABLE chat_messages ADD COLUMN chat_tool_name VARCHAR(100)'))
                    db.session.commit()
                if 'model_name' not in cm_cols:
                    db.session.execute(text('ALTER TABLE chat_messages ADD COLUMN model_name VARCHAR(100)'))
                    db.session.commit()
            # 迁移：chat_tool_sessions -> chat_sessions（若存在旧表）
            if inspector.has_table('chat_tool_sessions'):
                from app.models.chat_session import ChatSession
                from app.models.chat_message import ChatMessage
                old_sessions = db.session.execute(text('SELECT id, chat_tool_id, chat_tool_user_id, model_id, title, created_at, updated_at FROM chat_tool_sessions')).fetchall()
                id_map = {}  # old_id -> (new_id, model_id)
                for row in old_sessions:
                    ns = ChatSession(
                        model_id=row[3], title=row[4],
                        source='chat_tool', chat_tool_id=row[1], chat_tool_user_id=row[2],
                        created_at=row[5], updated_at=row[6]
                    )
                    db.session.add(ns)
                    db.session.flush()
                    id_map[row[0]] = (ns.id, row[3])
                db.session.commit()
                if inspector.has_table('chat_tool_messages'):
                    old_msgs = db.session.execute(text('SELECT session_id, role, content, platform_message_id, created_at FROM chat_tool_messages')).fetchall()
                    for row in old_msgs:
                        mapped = id_map.get(row[0])
                        if mapped:
                            new_sid, model_id = mapped
                            m = ChatMessage(session_id=new_sid, model_id=model_id, role=row[1], content=row[2] or '',
                                            platform_message_id=row[3], created_at=row[4])
                            db.session.add(m)
                    db.session.commit()
                db.session.execute(text('DROP TABLE IF EXISTS chat_tool_messages'))
                db.session.execute(text('DROP TABLE IF EXISTS chat_tool_sessions'))
                db.session.commit()
            # 迁移：plan_task 添加 title
            if inspector.has_table('plan_task'):
                pt_cols = [c['name'] for c in inspector.get_columns('plan_task')]
                if 'title' not in pt_cols:
                    db.session.execute(text("ALTER TABLE plan_task ADD COLUMN title VARCHAR(200) NOT NULL DEFAULT '未命名任务'"))
                    db.session.commit()
                    db.session.execute(text("UPDATE plan_task SET title = substr(message_content, 1, 50) WHERE title = '未命名任务' AND message_content IS NOT NULL AND message_content != ''"))
                    db.session.commit()
                pt_cols = [c['name'] for c in inspector.get_columns('plan_task')]
                if 'cron_expression' not in pt_cols:
                    db.session.execute(text('ALTER TABLE plan_task ADD COLUMN cron_expression VARCHAR(80)'))
                    db.session.commit()
                if 'run_once' not in pt_cols:
                    db.session.execute(text('ALTER TABLE plan_task ADD COLUMN run_once BOOLEAN DEFAULT 0'))
                    db.session.commit()
                if 'last_run_status' not in pt_cols:
                    db.session.execute(text('ALTER TABLE plan_task ADD COLUMN last_run_status VARCHAR(20)'))
                    db.session.commit()
                if 'last_run_error' not in pt_cols:
                    db.session.execute(text('ALTER TABLE plan_task ADD COLUMN last_run_error TEXT'))
                    db.session.commit()

            # 迁移：plan_task 的 scheduled_time 改为可空（SQLite 需重建表）
            if inspector.has_table('plan_task') and 'sqlite' in str(db.engine.url):
                try:
                    pragma = db.session.execute(text('PRAGMA table_info(plan_task)')).fetchall()
                    sched_notnull = next((row[3] for row in pragma if row[1] == 'scheduled_time'), 0)
                except Exception:
                    sched_notnull = 0
                if sched_notnull:
                    try:
                        pt_cols = [c['name'] for c in inspector.get_columns('plan_task')]
                        has_title = 'title' in pt_cols
                        if has_title:
                            rows = db.session.execute(text(
                                'SELECT id, title, task_type, cron_expression, run_once, message_content, is_active, '
                                'created_at, updated_at, last_run_at, scheduled_time, days_of_week FROM plan_task'
                            )).fetchall()
                        else:
                            rows = db.session.execute(text(
                                'SELECT id, task_type, cron_expression, run_once, message_content, is_active, '
                                'created_at, updated_at, last_run_at, scheduled_time, days_of_week FROM plan_task'
                            )).fetchall()
                        db.session.execute(text('DROP TABLE plan_task'))
                        db.session.commit()
                        db.create_all()
                        from app.models.plan_task import PlanTask
                        for r in rows:
                            if has_title:
                                t = PlanTask(
                                    id=r[0], title=r[1] or '未命名任务', task_type=r[2], cron_expression=r[3], run_once=bool(r[4]),
                                    message_content=r[5], is_active=bool(r[6]), created_at=r[7], updated_at=r[8],
                                    last_run_at=r[9], scheduled_time=r[10], days_of_week=r[11]
                                )
                            else:
                                t = PlanTask(
                                    id=r[0], title=(r[4] or '')[:50] or '未命名任务', task_type=r[1], cron_expression=r[2], run_once=bool(r[3]),
                                    message_content=r[4], is_active=bool(r[5]), created_at=r[6], updated_at=r[7],
                                    last_run_at=r[8], scheduled_time=r[9], days_of_week=r[10]
                                )
                            db.session.add(t)
                        db.session.commit()
                    except Exception as ex:
                        db.session.rollback()
                        info(f'plan_task 迁移 scheduled_time 可空失败: {ex}')

            # 迁移：long_term_memory 添加 title 字段
            if inspector.has_table('long_term_memory'):
                ltm_cols = [c['name'] for c in inspector.get_columns('long_term_memory')]
                if 'title' not in ltm_cols:
                    db.session.execute(text('ALTER TABLE long_term_memory ADD COLUMN title VARCHAR(200)'))
                    db.session.commit()

            # 迁移：将会话中包含聊天工具消息（platform_message_id/platform_user_name）的旧会话标记为 source='chat_tool'，兼容历史数据
            if inspector.has_table('chat_sessions') and inspector.has_table('chat_messages'):
                try:
                    cm_cols = [c['name'] for c in inspector.get_columns('chat_messages')]
                    if 'platform_message_id' in cm_cols and 'platform_user_name' in cm_cols:
                        result = db.session.execute(text("""
                            UPDATE chat_sessions SET source = 'chat_tool'
                            WHERE source = 'chat' AND id IN (
                                SELECT DISTINCT session_id FROM chat_messages
                                WHERE session_id IS NOT NULL
                                  AND ((platform_message_id IS NOT NULL AND platform_message_id != '')
                                       OR (platform_user_name IS NOT NULL AND platform_user_name != ''))
                            )
                        """))
                        db.session.commit()
                        if hasattr(result, 'rowcount') and result.rowcount:
                            info(f"已迁移 {result.rowcount} 个聊天工具历史会话为 source=chat_tool")
                except Exception as ex:
                    info(f"迁移聊天工具历史会话失败: {ex}")

            # 迁移：plan_task 移除 chat_tool_id（若存在）
            if inspector.has_table('plan_task'):
                pt_cols = [c['name'] for c in inspector.get_columns('plan_task')]
                if 'chat_tool_id' in pt_cols:
                    try:
                        db.session.execute(text('ALTER TABLE plan_task DROP COLUMN chat_tool_id'))
                        db.session.commit()
                    except Exception:
                        # SQLite 旧版本不支持 DROP COLUMN，通过重建表迁移
                        pt_cols = [c['name'] for c in inspector.get_columns('plan_task')]
                        has_title = 'title' in pt_cols
                        if has_title:
                            rows = db.session.execute(text(
                                'SELECT id, title, task_type, scheduled_time, days_of_week, message_content, is_active, created_at, updated_at, last_run_at FROM plan_task'
                            )).fetchall()
                        else:
                            rows = db.session.execute(text(
                                'SELECT id, task_type, scheduled_time, days_of_week, message_content, is_active, created_at, updated_at, last_run_at FROM plan_task'
                            )).fetchall()
                        db.session.execute(text('DROP TABLE plan_task'))
                        db.session.commit()
                        db.create_all()
                        from app.models.plan_task import PlanTask
                        for r in rows:
                            if has_title:
                                t = PlanTask(id=r[0], title=r[1] or '未命名任务', task_type=r[2], scheduled_time=r[3], days_of_week=r[4],
                                            message_content=r[5], is_active=r[6], created_at=r[7], updated_at=r[8], last_run_at=r[9])
                            else:
                                t = PlanTask(id=r[0], title=(r[4] or '')[:50] or '未命名任务', task_type=r[1], scheduled_time=r[2], days_of_week=r[3],
                                            message_content=r[4], is_active=r[5], created_at=r[6], updated_at=r[7], last_run_at=r[8])
                            db.session.add(t)
                        db.session.commit()
        except Exception as e:
            import traceback
            traceback.print_exc()
            pass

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
        try:
            PlanTask.init_default_plan_tasks()
        except Exception as e:
            info(f"初始化默认计划任务跳过：{e}")

    # 初始化技能和工具（在表创建后，先工具后技能以关联）
    with app.app_context():
        try:
            Tool.init_system_tools()
        except Exception as e:
            info(f"初始化工具跳过：{e}")
        try:
            Skill.init_system_skills()
        except Exception as e:
            info(f"初始化技能跳过：{e}")

    # 初始化 workspace（若 soul.md、rules.md 不存在则创建默认文件，长期记忆已迁移至数据库）
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
    workspace_dir = os.path.join(project_root, 'workspace')
    try:
        from workspace_defaults import init_workspace_if_needed
        init_workspace_if_needed(workspace_dir)
    except Exception as e:
        info(f"初始化 workspace 跳过：{e}")

    # 将 defaults/MEMORY.md 导入长期记忆数据库（仅当表为空时）
    with app.app_context():
        try:
            from services.memory_service import init_long_term_memory_from_defaults
            n = init_long_term_memory_from_defaults()
            if n > 0:
                info(f"已从 defaults/MEMORY.md 导入 {n} 条长期记忆")
        except Exception as e:
            info(f"导入 defaults/MEMORY.md 到长期记忆跳过：{e}")

    # 注册蓝图（knowledge 需在 catch-all 之前注册）
    app.register_blueprint(test.test_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(system_bp)
    app.register_blueprint(models_bp, url_prefix='/api')
    app.register_blueprint(chat_bp, url_prefix='/api')

    # 导入并注册工具管理蓝图
    from api.tools import tools_bp
    from api.chat_tools import chat_tools_bp
    from api.plan_tasks import plan_tasks_bp
    from api.wechat_callback import wechat_callback_bp
    app.register_blueprint(tools_bp, url_prefix='/api')
    app.register_blueprint(chat_tools_bp, url_prefix='/api')
    app.register_blueprint(plan_tasks_bp, url_prefix='/api')
    app.register_blueprint(wechat_callback_bp, url_prefix='/api')
    app.register_blueprint(upload_bp, url_prefix='/api')

    app.register_blueprint(knowledge_bp, url_prefix='/api')

    # 头像静态文件服务（项目目录 uploads/avatars）
    uploads_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), '..', 'uploads', 'avatars')
    os.makedirs(uploads_dir, exist_ok=True)

    @app.route('/uploads/avatars/<path:filename>', methods=['GET'])
    def serve_avatar(filename):
        """提供头像静态文件"""
        return send_from_directory(uploads_dir, filename)

    # 提供前端静态文件服务 - 最后注册，确保能捕获所有未匹配路由
    @app.route('/')
    def serve_frontend():
        """提供前端首页"""
        return send_from_directory(frontend_build_dir, 'index.html')

    # 捕获所有未匹配的 GET 请求，返回前端页面（支持 React Router 的 history 模式）
    @app.route('/<path:path>', methods=['GET'])
    def serve_static(path):
        """提供前端静态文件或返回首页"""
        from flask import request, jsonify
        req_path = (request.path or path or '').lstrip('/')
        # /api 请求不应落入此处；若落入则返回 JSON 404（双重保险，避免返回 HTML）
        if req_path.startswith('api'):
            return jsonify({'error': '接口不存在'}), 404
        # 检查是否是实际存在的静态文件
        static_file_path = os.path.join(frontend_build_dir, path)
        if os.path.exists(static_file_path) and os.path.isfile(static_file_path):
            return send_from_directory(frontend_build_dir, path)
        # 否则返回首页，让 React Router 处理
        return send_from_directory(frontend_build_dir, 'index.html')

    return app
