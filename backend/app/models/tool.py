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
                'category': 'system',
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
                'category': 'system',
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
                'name': 'user_confirm',
                'description': '向用户请求确认，用户可以选择同意或拒绝',
                'category': 'user_interaction',
                'tool_type': 'chat',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'message': {
                            'type': 'string',
                            'description': '需要用户确认的消息内容',
                            'required': True
                        }
                    },
                    'required': ['message']
                }
            },
            {
                'name': 'ask_user',
                'description': '向用户提问，用户可以输入回答或选择选项',
                'category': 'user_interaction',
                'tool_type': 'chat',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'question': {
                            'type': 'string',
                            'description': '要向用户提出的问题',
                            'required': True
                        },
                        'options': {
                            'type': 'array',
                            'items': {
                                'type': 'string'
                            },
                            'description': '可选的回答选项列表，用户可以从中选择',
                            'required': False
                        }
                    },
                    'required': ['question']
                }
            },
            {
                'name': 'execute_shell_command',
                'description': '在本地系统执行 shell 命令，返回命令的输出结果。支持执行各种系统命令，如文件操作、进程管理等。',
                'category': 'system',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'command': {
                            'type': 'string',
                            'description': '要执行的 shell 命令，例如："ls -la"、"pwd"、"echo hello"'
                        },
                        'timeout': {
                            'type': 'integer',
                            'description': '命令执行的超时时间（秒），默认为 30 秒',
                            'default': 30
                        },
                        'shell': {
                            'type': 'boolean',
                            'description': '是否使用 shell 执行（默认为 true，支持管道、重定向等特性）',
                            'default': True
                        }
                    },
                    'required': ['command']
                }
            },
            {
                'name': 'get_current_directory',
                'description': '获取当前工作目录的路径',
                'category': 'system',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {}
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
