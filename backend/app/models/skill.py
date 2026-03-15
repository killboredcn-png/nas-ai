"""
技能数据模型
技能可包含多个工具，AI 在聊天中通过技能调用工具
"""
import os
from datetime import datetime, timezone
from app.models.base import db

# 项目根目录（backend/app/models -> backend -> project_root）
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
_WORKSPACE_DIR = os.path.normpath(os.path.join(_PROJECT_ROOT, 'workspace'))

# 文件操作技能默认 allowed_dirs：workspace 可读写（soul.md、rules.md、MEMORY.md、memory/ 等）
FILE_SKILL_DEFAULT_ALLOWED_DIRS = f"{_WORKSPACE_DIR} rw"


class Skill(db.Model):
    """
    技能模型
    技能是一组相关工具的集合，AI 只能看到技能，通过调用技能工具来查询或执行下属工具
    """
    __tablename__ = 'skill'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False, comment='技能名称')
    slug = db.Column(db.String(50), unique=True, nullable=False, comment='技能标识，用于 AI 工具名，如 time、file')
    description = db.Column(db.Text, nullable=True, comment='技能描述')
    config_schema = db.Column(db.JSON, nullable=True, comment='配置项 schema，定义该技能需要的参数如 server_url、api_key')
    config = db.Column(db.JSON, nullable=True, comment='配置项实际值，如 {"server_url":"http://...","api_key":"xxx"}')
    is_active = db.Column(db.Boolean, default=True, comment='是否启用')
    sort_order = db.Column(db.Integer, default=0, comment='排序顺序')
    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        comment='创建时间'
    )
    updated_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        comment='更新时间'
    )

    # 关联工具
    tools = db.relationship(
        'Tool',
        backref='skill',
        lazy='dynamic',
        foreign_keys='Tool.skill_id'
    )

    def to_dict(self, all_tools=False):
        """
        转换为字典
        all_tools: 管理页面用 True 返回全部工具（含停用）；AI 用 False 仅返回启用的工具
        """
        from app.models.tool import Tool
        tools_query = self.tools.order_by(Tool.name)
        if not all_tools:
            tools_query = tools_query.filter_by(is_active=True)
        return {
            'id': self.id,
            'name': self.name,
            'slug': self.slug,
            'description': self.description,
            'config_schema': self.config_schema,
            'config': self.config,
            'is_active': self.is_active,
            'sort_order': self.sort_order,
            'tools': [t.to_dict() for t in tools_query.all()],
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }

    @classmethod
    def init_system_skills(cls):
        """初始化系统技能"""
        from app.models.tool import Tool

        skills_data = [
            {
                'name': '文件操作',
                'slug': 'file',
                'description': '文件系统操作：列举目录、查看、修改、移动、创建、删除文件等',
                'sort_order': 2,
                'config_schema': {
                    'type': 'object',
                    'properties': {
                        'allowed_dirs': {
                            'type': 'string',
                            'description': '允许操作的目录列表，一行一个，格式：路径 权限。权限 r=只读，rw=读写。例如：\n/Volumes/PortableSSD/download rw\n/Volumes/PortableSSD/tmp r',
                            'format': 'textarea'
                        }
                    }
                }
            },
            {
                'name': 'Emby',
                'slug': 'emby',
                'description': 'Emby 媒体服务器管理：搜索媒体、查看媒体库、最近添加、媒体详情等',
                'sort_order': 3,
                'config_schema': {
                    'type': 'object',
                    'properties': {
                        'server_url': {
                            'type': 'string',
                            'description': 'Emby 服务器地址，如 http://192.168.1.100:8096'
                        },
                        'api_key': {
                            'type': 'string',
                            'description': 'Emby API 密钥'
                        },
                        'user_id': {
                            'type': 'string',
                            'description': '可选，用于媒体库、最近添加等。不填则自动获取首个用户'
                        }
                    },
                    'required': ['server_url', 'api_key']
                }
            },
            {
                'name': 'TMDB',
                'slug': 'tmdb',
                'description': 'TMDB 电影数据库：搜索电影/剧集、获取推荐、热门内容、详情等',
                'sort_order': 4,
                'config_schema': {
                    'type': 'object',
                    'properties': {
                        'api_key': {
                            'type': 'string',
                            'description': 'TMDB API 密钥（Bearer Token）。在 https://www.themoviedb.org/settings/api 获取'
                        }
                    },
                    'required': ['api_key']
                }
            },
            {
                'name': '聊天工具',
                'slug': 'chat_tool',
                'description': '使用聊天工具跟用户交互',
                'sort_order': 1,
            },
            {
                'name': '计划任务',
                'slug': 'plan_task',
                'description': '管理计划任务：支持向 AI 发送消息或向用户发送消息。可新增、更新、删除、查询计划任务',
                'sort_order': 6,
            },
            {
                'name': 'MoviePilot',
                'slug': 'moviepilot',
                'description': 'MoviePilot 订阅管理：查询订阅列表、搜索订阅、获取详情、热门订阅、新增订阅、刷新订阅等',
                'sort_order': 5,
                'config_schema': {
                    'type': 'object',
                    'properties': {
                        'server_url': {
                            'type': 'string',
                            'description': 'MoviePilot 服务器地址，如 https://api.movie-pilot.org 或自建地址 http://192.168.1.100:3001'
                        },
                        'api_key': {
                            'type': 'string',
                            'description': 'MoviePilot API Token（即系统设置中的 API_TOKEN），在 设置 -> 安全 中查看'
                        }
                    },
                    'required': ['api_key']
                }
            },
        ]

        try:
            cls.query.first()
        except Exception:
            return

        for s in skills_data:
            existing = cls.query.filter_by(name=s['name']).first()
            if not existing:
                skill = cls(**{k: v for k, v in s.items() if k in ['name', 'slug', 'description', 'sort_order', 'config_schema']})
                db.session.add(skill)
            else:
                existing.description = s['description']
                existing.sort_order = s.get('sort_order', existing.sort_order)
                if 'slug' in s:
                    existing.slug = s['slug']
                if 'config_schema' in s:
                    existing.config_schema = s['config_schema']

        db.session.commit()

        # 删除已废弃的时间技能
        time_skill = cls.query.filter_by(slug='time').first()
        if time_skill:
            Tool.query.filter_by(skill_id=time_skill.id).update({'skill_id': None})
            db.session.delete(time_skill)
            db.session.commit()

        # 关联工具到技能
        file_skill = cls.query.filter_by(name='文件操作').first()
        if file_skill:
            for name in ['list_directory', 'read_file', 'write_file', 'move_file', 'create_file', 'delete_file']:
                Tool.query.filter_by(name=name).update({'skill_id': file_skill.id})
            # 初始化 allowed_dirs：workspace 可读写（含 soul.md、rules.md、MEMORY.md、memory/）
            if not file_skill.config or not file_skill.config.get('allowed_dirs'):
                file_skill.config = file_skill.config or {}
                file_skill.config['allowed_dirs'] = FILE_SKILL_DEFAULT_ALLOWED_DIRS
        emby_skill = cls.query.filter_by(name='Emby').first()
        if emby_skill:
            for name in ['emby_get_server_info', 'emby_search_media', 'emby_list_libraries', 'emby_get_recently_added', 'emby_get_item_detail']:
                Tool.query.filter_by(name=name).update({'skill_id': emby_skill.id})
        tmdb_skill = cls.query.filter_by(name='TMDB').first()
        if tmdb_skill:
            for name in ['tmdb_search', 'tmdb_movie_recommendations', 'tmdb_trending', 'tmdb_movie_detail', 'tmdb_tv_detail']:
                Tool.query.filter_by(name=name).update({'skill_id': tmdb_skill.id})
        moviepilot_skill = cls.query.filter_by(name='MoviePilot').first()
        if moviepilot_skill:
            for name in ['moviepilot_subscribe_list', 'moviepilot_subscribe_search', 'moviepilot_subscribe_detail', 'moviepilot_subscribe_popular', 'moviepilot_subscribe_add', 'moviepilot_subscribe_refresh']:
                Tool.query.filter_by(name=name).update({'skill_id': moviepilot_skill.id})
        chat_tool_skill = cls.query.filter_by(name='聊天工具').first()
        if chat_tool_skill:
            for name in ['chat_tool_list', 'send_chat_tool_message']:
                Tool.query.filter_by(name=name).update({'skill_id': chat_tool_skill.id})
        plan_task_skill = cls.query.filter_by(name='计划任务').first()
        if plan_task_skill:
            for name in ['plan_task_list', 'plan_task_add', 'plan_task_update', 'plan_task_delete']:
                Tool.query.filter_by(name=name).update({'skill_id': plan_task_skill.id})
        db.session.commit()
