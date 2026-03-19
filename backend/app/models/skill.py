"""
技能数据模型
技能可包含多个工具，AI 在聊天中通过技能调用工具
"""
import os
import re
from app.models.base import db

# 项目根目录（backend/app/models -> backend -> project_root）


def _now_beijing():
    from utils.datetime_utils import now_beijing
    return now_beijing()


_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
_WORKSPACE_DIR = os.path.normpath(os.path.join(_PROJECT_ROOT, 'workspace'))
_LOGS_DIR = os.path.normpath(os.path.join(_PROJECT_ROOT, 'backend', 'logs'))

# 文件操作技能默认 allowed_dirs：workspace + 项目日志目录 可读写
FILE_SKILL_DEFAULT_ALLOWED_DIRS = f"{_WORKSPACE_DIR} rw\n{_LOGS_DIR} rw"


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
        default=_now_beijing,
        comment='创建时间（北京时间）'
    )
    updated_at = db.Column(
        db.DateTime,
        default=_now_beijing,
        onupdate=_now_beijing,
        comment='更新时间（北京时间）'
    )

    # 关联工具
    tools = db.relationship(
        'Tool',
        backref='skill',
        lazy='dynamic',
        foreign_keys='Tool.skill_id'
    )

    # 证书技能需脱敏的 config 字段（API 返回时脱敏，不向前端暴露明文）
    SENSITIVE_CONFIG_KEYS = {'contact_username', 'contact_phone', 'contact_email'}

    @staticmethod
    def _mask_sensitive_config_value(value: str, key: str) -> str:
        """对敏感字段做部分脱敏"""
        if not value or not isinstance(value, str):
            return value or ''
        v = value.strip()
        if not v:
            return ''
        if key == 'contact_username':
            if len(v) <= 1:
                return '*'
            return v[0] + '*' * min(len(v) - 1, 3)
        if key == 'contact_phone':
            if len(v) <= 7:
                return '*' * min(len(v), 4)
            return v[:3] + '****' + v[-4:]
        if key == 'contact_email':
            at = v.find('@')
            if at <= 0:
                return '***@***'
            return v[0] + '***' + v[at:]
        return '****'

    @staticmethod
    def _mask_database_url_password(url: str) -> str:
        """将 database_url 中的密码替换为密文占位符，如 postgresql://user:****@host:5432/db"""
        if not url or not isinstance(url, str):
            return url or ''
        # 匹配 postgresql://user:password@ 或 postgresql+psycopg2://user:password@
        return re.sub(r'(://[^:]+):([^@]+)@', r'\1:****@', url.strip())

    def _config_for_api(self) -> dict:
        """返回供 API 使用的 config，敏感字段已脱敏"""
        cfg = dict(self.config or {})
        if self.slug == 'certificate':
            # 移除已废弃的群晖配置（不再使用）
            for k in list(cfg.keys()):
                if k.startswith('synology_'):
                    cfg.pop(k, None)
            for key in self.SENSITIVE_CONFIG_KEYS:
                if key in cfg and cfg[key]:
                    cfg[key] = self._mask_sensitive_config_value(str(cfg[key]), key)
        elif self.slug == 'postgres':
            # database_url 中密码脱敏，编辑时显示密文
            if 'database_url' in cfg and cfg['database_url']:
                cfg['database_url'] = self._mask_database_url_password(str(cfg['database_url']))
        return cfg

    @property
    def is_configured(self) -> bool:
        """
        检查技能的关键参数是否已配置。
        若 config_schema 有 required 字段，则 config 中必须包含所有 required 的 key 且值为非空。
        无 required 或 required 为空时，视为已配置。
        """
        schema = self.config_schema or {}
        required = schema.get('required')
        if not required:
            return True
        config = self.config or {}
        for key in required:
            val = config.get(key)
            if val is None or (isinstance(val, str) and not val.strip()):
                return False
        return True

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
            'config': self._config_for_api(),
            'is_active': self.is_active,
            'is_configured': self.is_configured,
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
                            'description': '允许操作的目录或文件列表，一行一个，格式：路径 权限。权限 r=只读，rw=读写。目录会允许其下所有子路径；文件则仅允许该文件本身。例如：\n/Volumes/PortableSSD/download rw\n/Volumes/PortableSSD/config.json rw',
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
                'name': '时间',
                'slug': 'time',
                'description': '获取当前北京时间。直接调用即可获取准确时间',
                'sort_order': 0,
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
                'description': 'MoviePilot：订阅管理、站点列表、媒体搜索、资源搜索、添加下载、Bangumi 日历、豆瓣热映、TMDB 流行等',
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
            {
                'name': 'Docker',
                'slug': 'docker',
                'description': 'Docker 容器管理：查询容器、启动/停止/重启容器、通过 compose 文件创建/更新容器',
                'sort_order': 7,
                'config_schema': {
                    'type': 'object',
                    'properties': {
                        'docker_socket': {
                            'type': 'string',
                            'description': 'Docker socket 文件路径，如 /var/run/docker.sock。支持 unix:// 或 tcp:// 格式，如 unix:///var/run/docker.sock'
                        }
                    },
                    'required': ['docker_socket']
                }
            },
            {
                'name': '记忆',
                'slug': 'memory',
                'description': '长期记忆管理：新增、查询标题、查询、删除记忆片段。记忆会在对话中按关键字和相似度自动加载',
                'sort_order': 8,
            },
            {
                'name': 'Postgres',
                'slug': 'postgres',
                'description': 'Postgres 数据库操作：创建数据库和用户、查询所有数据库/表、执行 SQL、查询表结构',
                'sort_order': 9,
                'config_schema': {
                    'type': 'object',
                    'properties': {
                        'database_url': {
                            'type': 'string',
                            'description': 'Postgres 连接串 postgresql://user:pass@host:5432/dbname。查询类工具必填；创建数据库/用户时需单独传参'
                        }
                    },
                    'required': ['database_url']
                }
            },
            {
                'name': '证书',
                'slug': 'certificate',
                'description': '阿里云 DV 证书申请与本地证书管理（新增/更新/查询）',
                'sort_order': 10,
                'config_schema': {
                    'type': 'object',
                    'properties': {
                        'aliyun_access_key_id': {
                            'type': 'string',
                            'description': '阿里云 AccessKey ID'
                        },
                        'aliyun_access_key_secret': {
                            'type': 'string',
                            'description': '阿里云 AccessKey Secret'
                        },
                        'contact_username': {
                            'type': 'string',
                            'description': '证书申请联系人姓名',
                            'sensitive': True,
                        },
                        'contact_phone': {
                            'type': 'string',
                            'description': '证书申请联系人手机号',
                            'sensitive': True,
                        },
                        'contact_email': {
                            'type': 'string',
                            'description': '证书申请联系人邮箱',
                            'sensitive': True,
                        },
                        'aliyun_region_id': {
                            'type': 'string',
                            'description': '可选，阿里云区域 ID（默认 cn-hangzhou）'
                        },
                        'certs_dir': {
                            'type': 'string',
                            'description': '可选，证书导出目录（默认 workspace/certificates）'
                        },
                    },
                    'required': ['aliyun_access_key_id', 'aliyun_access_key_secret', 'contact_username', 'contact_phone', 'contact_email']
                }
            },
            {
                'name': '网络',
                'slug': 'web',
                'description': '网页抓取：传入 URL 地址，抓取网页内容，解析清洗，并提取主要内容返回',
                'sort_order': 11,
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

        # 关联工具到技能
        file_skill = cls.query.filter_by(name='文件操作').first()
        if file_skill:
            for name in ['list_directory', 'read_file', 'write_file', 'move_file', 'create_file', 'create_directory', 'delete_file', 'delete_directory']:
                Tool.query.filter_by(name=name).update({'skill_id': file_skill.id})
            # 初始化 allowed_dirs：workspace + 项目日志目录 可读写
            if not file_skill.config or not file_skill.config.get('allowed_dirs'):
                file_skill.config = file_skill.config or {}
                file_skill.config['allowed_dirs'] = FILE_SKILL_DEFAULT_ALLOWED_DIRS
            else:
                # 已有配置时，确保项目日志目录在允许列表中
                allowed = file_skill.config.get('allowed_dirs', '')
                norm_logs = os.path.normpath(os.path.abspath(_LOGS_DIR))
                has_logs = False
                for line in allowed.strip().splitlines():
                    line = line.strip()
                    if not line or line.startswith('#'):
                        continue
                    idx = line.rfind(' ')
                    if idx > 0:
                        path_part = line[:idx].strip()
                        try:
                            if os.path.normpath(os.path.abspath(path_part)) == norm_logs:
                                has_logs = True
                                break
                        except (OSError, ValueError):
                            pass
                if not has_logs:
                    file_skill.config['allowed_dirs'] = (allowed.rstrip() + '\n' + f'{_LOGS_DIR} rw').lstrip()
        emby_skill = cls.query.filter_by(name='Emby').first()
        if emby_skill:
            for name in ['emby_search_media', 'emby_list_libraries', 'emby_get_recently_added', 'emby_get_item_detail']:
                Tool.query.filter_by(name=name).update({'skill_id': emby_skill.id})
        tmdb_skill = cls.query.filter_by(name='TMDB').first()
        if tmdb_skill:
            for name in ['tmdb_search', 'tmdb_movie_recommendations', 'tmdb_trending', 'tmdb_movie_detail', 'tmdb_tv_detail']:
                Tool.query.filter_by(name=name).update({'skill_id': tmdb_skill.id})
        moviepilot_skill = cls.query.filter_by(name='MoviePilot').first()
        if moviepilot_skill:
            for name in ['moviepilot_subscribe_list', 'moviepilot_subscribe_detail', 'moviepilot_subscribe_add',
             'moviepilot_site_list', 'moviepilot_media_detail', 'moviepilot_search_title', 'moviepilot_download_add',
             'moviepilot_douban_showing']:
                Tool.query.filter_by(name=name).update({'skill_id': moviepilot_skill.id})
        chat_tool_skill = cls.query.filter_by(name='聊天工具').first()
        if chat_tool_skill:
            for name in ['chat_tool_list', 'send_chat_tool_message']:
                Tool.query.filter_by(name=name).update({'skill_id': chat_tool_skill.id})
        time_skill = cls.query.filter_by(name='时间').first()
        if time_skill:
            for name in ['get_current_time']:
                Tool.query.filter_by(name=name).update({'skill_id': time_skill.id})
        plan_task_skill = cls.query.filter_by(name='计划任务').first()
        if plan_task_skill:
            for name in ['plan_task_list', 'plan_task_add', 'plan_task_update', 'plan_task_delete']:
                Tool.query.filter_by(name=name).update({'skill_id': plan_task_skill.id})
        docker_skill = cls.query.filter_by(name='Docker').first()
        if docker_skill:
            for name in ['docker_container_list', 'docker_container_start', 'docker_container_stop',
                         'docker_container_restart', 'docker_container_delete', 'docker_container_inspect', 'docker_container_logs',
                         'docker_container_create_from_compose', 'docker_container_update_from_compose',
                         'docker_image_list', 'docker_image_pull', 'docker_image_delete', 'docker_image_prune', 'docker_image_update_from_compose']:
                Tool.query.filter_by(name=name).update({'skill_id': docker_skill.id})
        memory_skill = cls.query.filter_by(name='记忆').first()
        if memory_skill:
            for name in ['memory_add', 'memory_update', 'memory_query', 'memory_list_titles', 'memory_delete']:
                Tool.query.filter_by(name=name).update({'skill_id': memory_skill.id})
        postgres_skill = cls.query.filter_by(name='Postgres').first()
        if postgres_skill:
            for name in ['postgres_create_db_user', 'postgres_list_databases', 'postgres_list_tables', 'postgres_query_sql', 'postgres_describe_table']:
                Tool.query.filter_by(name=name).update({'skill_id': postgres_skill.id})
        certificate_skill = cls.query.filter_by(name='证书').first()
        if certificate_skill:
            for name in ['certificate_apply_free_cert_aliyun', 'certificate_add', 'certificate_update', 'certificate_list']:
                Tool.query.filter_by(name=name).update({'skill_id': certificate_skill.id})
        web_skill = cls.query.filter_by(name='网络').first()
        if web_skill:
            for name in ['web_fetch', 'web_request']:
                Tool.query.filter_by(name=name).update({'skill_id': web_skill.id})
        db.session.commit()
