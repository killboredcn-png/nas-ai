"""
工具数据模型
用于存储可用工具的信息
"""
from datetime import datetime, timezone
from app.models.base import db


class Tool(db.Model):
    """
    工具模型
    用于存储系统中可用的工具信息
    """
    __tablename__ = 'tool'

    id = db.Column(db.Integer, primary_key=True)
    skill_id = db.Column(db.Integer, db.ForeignKey('skill.id'), nullable=True, comment='所属技能 ID')
    name = db.Column(db.String(100), unique=True, nullable=False, comment='工具名称')
    description = db.Column(db.Text, nullable=True, comment='工具描述')
    category = db.Column(db.String(50), nullable=True, comment='工具分类')
    tool_type = db.Column(db.String(50), nullable=True, comment='工具类型：chat（聊天工具）、general（通用工具）')
    parameters = db.Column(db.JSON, nullable=True, comment='工具参数定义')
    is_active = db.Column(db.Boolean, default=True, comment='是否启用')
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

    def to_dict(self):
        """转换为字典"""
        return {
            'id': self.id,
            'skill_id': self.skill_id,
            'name': self.name,
            'description': self.description,
            'category': self.category,
            'tool_type': self.tool_type,
            'parameters': self.parameters,
            'is_active': self.is_active,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }

    @classmethod
    def init_system_tools(cls):
        """初始化系统工具"""
        system_tools = [
            {
                'name': 'chat_tool_list',
                'description': '查询所有聊天工具列表，返回工具名称、平台、是否启用等信息',
                'category': 'chat_tool',
                'tool_type': 'general',
                'parameters': {'type': 'object', 'properties': {}, 'required': []}
            },
            {
                'name': 'send_chat_tool_message',
                'description': '向用户发送消息',
                'category': 'chat_tool',
                'tool_type': 'chat',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'message': {
                            'type': 'string',
                            'description': '要发送给用户的消息内容',
                        },
                    },
                    'required': ['message'],
                }
            },
            {
                'name': 'list_directory',
                'description': '列举指定目录下的文件和子目录，返回名称、类型（文件/目录）、大小等信息',
                'category': 'file',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'path': {
                            'type': 'string',
                            'description': '要列举的目录的完整路径，例如：/home/user/documents 或 /tmp'
                        },
                        'include_hidden': {
                            'type': 'boolean',
                            'description': '是否显示隐藏文件（以.开头的文件），默认为 false',
                            'default': False
                        }
                    },
                    'required': ['path']
                }
            },
            {
                'name': 'read_file',
                'description': '读取指定文件的文本内容',
                'category': 'file',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'path': {
                            'type': 'string',
                            'description': '要读取的文件的完整路径'
                        },
                        'encoding': {
                            'type': 'string',
                            'description': '文件编码，默认为 utf-8',
                            'default': 'utf-8'
                        }
                    },
                    'required': ['path']
                }
            },
            {
                'name': 'write_file',
                'description': '向指定文件写入内容，若文件存在则覆盖',
                'category': 'file',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'path': {
                            'type': 'string',
                            'description': '要写入的文件的完整路径'
                        },
                        'content': {
                            'type': 'string',
                            'description': '要写入的文本内容'
                        },
                        'encoding': {
                            'type': 'string',
                            'description': '文件编码，默认为 utf-8',
                            'default': 'utf-8'
                        }
                    },
                    'required': ['path', 'content']
                }
            },
            {
                'name': 'move_file',
                'description': '移动或重命名文件/目录。支持批量：传入 operations 数组；或单次：传入 source 和 destination',
                'category': 'file',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'source': {
                            'type': 'string',
                            'description': '单次移动时的源路径'
                        },
                        'destination': {
                            'type': 'string',
                            'description': '单次移动时的目标路径'
                        },
                        'operations': {
                            'type': 'array',
                            'description': '批量移动：每项为 {source, destination}',
                            'items': {
                                'type': 'object',
                                'properties': {
                                    'source': {'type': 'string'},
                                    'destination': {'type': 'string'}
                                },
                                'required': ['source', 'destination']
                            }
                        }
                    }
                }
            },
            {
                'name': 'create_file',
                'description': '创建新文件或空目录',
                'category': 'file',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'path': {
                            'type': 'string',
                            'description': '要创建的文件或目录的完整路径'
                        },
                        'is_directory': {
                            'type': 'boolean',
                            'description': '是否创建目录',
                            'default': False
                        }
                    },
                    'required': ['path']
                }
            },
            {
                'name': 'delete_file',
                'description': '删除指定文件或目录。目录需设置 recursive=True 才能删除非空目录',
                'category': 'file',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'path': {
                            'type': 'string',
                            'description': '要删除的文件或目录的完整路径'
                        },
                        'recursive': {
                            'type': 'boolean',
                            'description': '删除目录时是否递归删除（含子目录和文件），默认为 False',
                            'default': False
                        }
                    },
                    'required': ['path']
                }
            },
            {
                'name': 'emby_get_server_info',
                'description': '获取 Emby 媒体服务器信息，包括服务器名称、版本等',
                'category': 'emby',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {},
                    'required': []
                }
            },
            {
                'name': 'emby_search_media',
                'description': '在 Emby 媒体库中搜索电影、剧集、音乐等，支持按关键词搜索',
                'category': 'emby',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'search_term': {'type': 'string', 'description': '搜索关键词'},
                        'include_item_types': {'type': 'string', 'description': '媒体类型：Movie、Series、Episode 等'},
                        'limit': {'type': 'integer', 'description': '返回数量上限', 'default': 20}
                    },
                    'required': ['search_term']
                }
            },
            {
                'name': 'emby_list_libraries',
                'description': '列出 Emby 所有媒体库（电影、剧集、音乐等）',
                'category': 'emby',
                'tool_type': 'general',
                'parameters': {'type': 'object', 'properties': {}, 'required': []}
            },
            {
                'name': 'emby_get_recently_added',
                'description': '获取 Emby 最近添加的媒体',
                'category': 'emby',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'include_item_types': {'type': 'string', 'description': '媒体类型过滤'},
                        'limit': {'type': 'integer', 'description': '返回数量', 'default': 20}
                    },
                    'required': []
                }
            },
            {
                'name': 'emby_get_item_detail',
                'description': '获取 Emby 中指定媒体项的详细信息',
                'category': 'emby',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'item_id': {'type': 'string', 'description': '媒体项 ID'}
                    },
                    'required': ['item_id']
                }
            },
            {
                'name': 'tmdb_search',
                'description': '在 TMDB 中搜索电影、剧集或综合搜索',
                'category': 'tmdb',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'query': {'type': 'string', 'description': '搜索关键词'},
                        'search_type': {'type': 'string', 'description': 'movie/tv/multi', 'default': 'multi'},
                        'page': {'type': 'integer', 'description': '页码', 'default': 1},
                        'language': {'type': 'string', 'description': '语言', 'default': 'zh-CN'}
                    },
                    'required': ['query']
                }
            },
            {
                'name': 'tmdb_movie_recommendations',
                'description': '根据电影 ID 获取 TMDB 推荐的相关电影',
                'category': 'tmdb',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'movie_id': {'type': 'integer', 'description': '电影 TMDB ID'},
                        'page': {'type': 'integer', 'default': 1},
                        'language': {'type': 'string', 'default': 'zh-CN'}
                    },
                    'required': ['movie_id']
                }
            },
            {
                'name': 'tmdb_trending',
                'description': '获取 TMDB 热门电影、剧集或综合热门内容',
                'category': 'tmdb',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'time_window': {'type': 'string', 'description': 'day/week', 'default': 'day'},
                        'media_type': {'type': 'string', 'description': 'all/movie/tv', 'default': 'all'},
                        'page': {'type': 'integer', 'default': 1},
                        'language': {'type': 'string', 'default': 'zh-CN'}
                    },
                    'required': []
                }
            },
            {
                'name': 'tmdb_movie_detail',
                'description': '获取 TMDB 中指定电影的详细信息',
                'category': 'tmdb',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'movie_id': {'type': 'integer', 'description': '电影 TMDB ID'},
                        'language': {'type': 'string', 'default': 'zh-CN'}
                    },
                    'required': ['movie_id']
                }
            },
            {
                'name': 'tmdb_tv_detail',
                'description': '获取 TMDB 中指定剧集的详细信息',
                'category': 'tmdb',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'tv_id': {'type': 'integer', 'description': '剧集 TMDB ID'},
                        'language': {'type': 'string', 'default': 'zh-CN'}
                    },
                    'required': ['tv_id']
                }
            },
            {
                'name': 'moviepilot_subscribe_list',
                'description': '查询 MoviePilot 所有订阅列表，支持分页和类型过滤',
                'category': 'moviepilot',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'page': {'type': 'integer', 'description': '页码', 'default': 1},
                        'page_size': {'type': 'integer', 'description': '每页数量', 'default': 20},
                        'type': {'type': 'string', 'description': '订阅类型：movie/tv'}
                    },
                    'required': []
                }
            },
            {
                'name': 'moviepilot_subscribe_search',
                'description': '在 MoviePilot 中搜索订阅',
                'category': 'moviepilot',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'keyword': {'type': 'string', 'description': '搜索关键词'},
                        'page': {'type': 'integer', 'default': 1},
                        'page_size': {'type': 'integer', 'default': 20}
                    },
                    'required': ['keyword']
                }
            },
            {
                'name': 'moviepilot_subscribe_detail',
                'description': '获取 MoviePilot 中指定订阅的详细信息',
                'category': 'moviepilot',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'subscribe_id': {'type': 'string', 'description': '订阅 ID'}
                    },
                    'required': ['subscribe_id']
                }
            },
            {
                'name': 'moviepilot_subscribe_popular',
                'description': '获取 MoviePilot 热门订阅（基于用户共享数据）',
                'category': 'moviepilot',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'page': {'type': 'integer', 'default': 1},
                        'page_size': {'type': 'integer', 'default': 20}
                    },
                    'required': []
                }
            },
            {
                'name': 'moviepilot_subscribe_add',
                'description': '在 MoviePilot 中新增订阅，可指定保存路径、开始集数',
                'category': 'moviepilot',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'tmdbid': {'type': 'string', 'description': 'TMDB ID'},
                        'type': {'type': 'string', 'description': '媒体类型：movie/tv'},
                        'season': {'type': 'integer', 'description': '剧集专用，订阅指定季'},
                        'save_path': {'type': 'string', 'description': '保存路径，下载文件的存储目录'},
                        'start_episode': {'type': 'integer', 'description': '开始集数，剧集专用，从第几集开始订阅'}
                    },
                    'required': ['tmdbid', 'type']
                }
            },
            {
                'name': 'moviepilot_subscribe_refresh',
                'description': '刷新 MoviePilot 订阅',
                'category': 'moviepilot',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'subscribe_id': {'type': 'string', 'description': '可选，指定订阅 ID 刷新'}
                    },
                    'required': []
                }
            },
            {
                'name': 'plan_task_list',
                'description': '查询所有计划任务（含任务类型、cron、消息内容、是否启用）',
                'category': 'plan_task',
                'tool_type': 'general',
                'parameters': {'type': 'object', 'properties': {}, 'required': []}
            },
            {
                'name': 'plan_task_add',
                'description': '新增计划任务。task_type: message=向AI发送，notify_user=向用户发送。cron_expression 为 5 段 cron',
                'category': 'plan_task',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'task_type': {'type': 'string', 'description': '任务类型：message=向AI发送，notify_user=向用户发送', 'enum': ['message', 'notify_user']},
                        'message_content': {'type': 'string', 'description': '消息内容'},
                        'cron_expression': {'type': 'string', 'description': 'cron 表达式，5 段：分 时 日 月 周，如 0 9 * * * 每天 9:00'},
                        'run_once': {'type': 'boolean', 'description': '是否仅执行一次'}
                    },
                    'required': ['message_content', 'cron_expression']
                }
            },
            {
                'name': 'plan_task_update',
                'description': '更新计划任务，可修改 task_type、message_content、cron_expression、run_once、is_active',
                'category': 'plan_task',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'task_id': {'type': 'integer', 'description': '计划任务 ID'},
                        'task_type': {'type': 'string', 'description': '任务类型', 'enum': ['message', 'notify_user']},
                        'message_content': {'type': 'string', 'description': '消息内容'},
                        'cron_expression': {'type': 'string', 'description': 'cron 表达式'},
                        'run_once': {'type': 'boolean', 'description': '是否仅执行一次'},
                        'is_active': {'type': 'boolean', 'description': '是否启用'}
                    },
                    'required': ['task_id']
                }
            },
            {
                'name': 'plan_task_delete',
                'description': '删除计划任务',
                'category': 'plan_task',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'task_id': {'type': 'integer', 'description': '计划任务 ID'}
                    },
                    'required': ['task_id']
                }
            },
        ]

        # 检查表是否存在
        try:
            cls.query.first()
        except Exception:
            # 表不存在，直接返回
            return

        # 删除已废弃的工具
        for name in ('get_current_time', 'plan_task_chat_tools'):
            t = cls.query.filter_by(name=name).first()
            if t:
                db.session.delete(t)
        db.session.commit()

        for tool_data in system_tools:
            existing = cls.query.filter_by(name=tool_data['name']).first()
            if not existing:
                tool = cls(**tool_data)
                db.session.add(tool)
            else:
                # 更新现有工具信息
                existing.description = tool_data['description']
                existing.category = tool_data['category']
                existing.parameters = tool_data['parameters']

        db.session.commit()
