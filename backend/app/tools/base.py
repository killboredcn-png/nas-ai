from app.models.base import db
from datetime import datetime
from utils.logger import logger


class AITool(db.Model):
    """AI 工具定义模型"""
    __tablename__ = 'ai_tools'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)  # 工具名称
    description = db.Column(db.Text)  # 工具描述
    function_name = db.Column(db.String(100), nullable=False)  # 对应的 Python 函数名
    parameters = db.Column(db.JSON)  # 参数定义 (JSON 格式)
    is_active = db.Column(db.Boolean, default=True)  # 是否启用
    is_frequent = db.Column(db.Boolean, default=False)  # 是否常用工具
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'function_name': self.function_name,
            'parameters': self.parameters,
            'is_active': self.is_active,
            'is_frequent': self.is_frequent,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }

    def __repr__(self):
        return f'<AITool {self.name}>'


class ToolRegistry:
    """工具注册表"""
    _tools = {}

    @classmethod
    def register(cls, name, description, parameters=None):
        """注册工具的装饰器"""
        def decorator(func):
            cls._tools[name] = {
                'function': func,
                'name': name,
                'description': description,
                'parameters': parameters or {}
            }
            logger.debug(f"工具已注册：{name}")
            return func
        return decorator

    @classmethod
    def get_tool(cls, name):
        """获取工具函数"""
        tool = cls._tools.get(name)
        if tool:
            return tool['function']
        return None

    @classmethod
    def get_tool_info(cls, name):
        """获取工具信息"""
        return cls._tools.get(name)

    @classmethod
    def list_tools(cls):
        """列出所有已注册的工具"""
        return list(cls._tools.values())

    @classmethod
    def execute(cls, name, **kwargs):
        """执行工具"""
        tool = cls._tools.get(name)
        if not tool:
            raise ValueError(f"工具不存在：{name}")
        
        logger.info(f"执行工具：{name}, 参数：{kwargs}")
        result = tool['function'](**kwargs)
        logger.info(f"工具执行完成：{name}, 结果：{result[:200] if isinstance(result, str) else result}")
        return result


# 初始化工具表
def init_tools():
    """初始化工具数据库表"""
    tools_data = [
        {
            'name': 'get_current_time',
            'description': '获取当前北京时间',
            'function_name': 'get_current_time',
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
            'description': '列举指定目录下的文件和文件夹',
            'function_name': 'list_directory',
            'parameters': {
                'type': 'object',
                'properties': {
                    'path': {
                        'type': 'string',
                        'description': '要列举的目录路径'
                    },
                    'include_hidden': {
                        'type': 'boolean',
                        'description': '是否包含隐藏文件（以.开头的文件）',
                        'default': False
                    }
                },
                'required': ['path']
            }
        }
    ]

    for tool_data in tools_data:
        tool = AITool.query.filter_by(name=tool_data['name']).first()
        if not tool:
            tool = AITool(**tool_data)
            db.session.add(tool)
            logger.info(f"工具已添加到数据库：{tool_data['name']}")
    
    db.session.commit()
