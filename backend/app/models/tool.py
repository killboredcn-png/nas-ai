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
                'name': 'get_current_time',
                'description': '获取当前北京时间（Asia/Shanghai 时区）',
                'category': 'time',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'format': {
                            'type': 'string',
                            'description': '时间格式，例如：%Y-%m-%d %H:%M:%S',
                            'default': '%Y-%m-%d %H:%M:%S'
                        }
                    }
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
        ]

        # 检查表是否存在
        try:
            cls.query.first()
        except Exception:
            # 表不存在，直接返回
            return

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
