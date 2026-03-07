"""
初始化数据库表结构
"""
import sys
import os

# 添加项目根目录到Python路径
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from config import Config

# 直接创建SQLAlchemy实例，不依赖app/__init__.py
db = SQLAlchemy()

# 定义必要的模型
class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    avatar_url = db.Column(db.String(255), nullable=True)
    is_admin = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=db.func.current_timestamp())
    updated_at = db.Column(db.DateTime, default=db.func.current_timestamp(), onupdate=db.func.current_timestamp())
    
    def set_password(self, password):
        from werkzeug.security import generate_password_hash
        self.password_hash = generate_password_hash(password)

class Tool(db.Model):
    __tablename__ = 'tool'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.Text, nullable=True)
    category = db.Column(db.String(50), nullable=True)
    tool_type = db.Column(db.String(50), nullable=True)
    parameters = db.Column(db.JSON, nullable=True)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=db.func.current_timestamp())
    updated_at = db.Column(db.DateTime, default=db.func.current_timestamp(), onupdate=db.func.current_timestamp())
    
    @classmethod
    def init_system_tools(cls):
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

        for tool_data in system_tools:
            existing = cls.query.filter_by(name=tool_data['name']).first()
            if not existing:
                tool = cls(**tool_data)
                db.session.add(tool)
            else:
                existing.description = tool_data['description']
                existing.category = tool_data['category']
                existing.tool_type = tool_data['tool_type']
                existing.parameters = tool_data['parameters']

        db.session.commit()

def init_db():
    """
    初始化数据库
    """
    print("正在初始化数据库...")
    
    # 创建Flask应用
    app = Flask(__name__)
    app.config.from_object(Config)
    
    # 初始化数据库
    db.init_app(app)
    
    with app.app_context():
        # 删除所有表
        print("删除现有表...")
        db.drop_all()
        
        # 创建所有表
        print("创建新表...")
        db.create_all()
        
        # 检查users表结构
        print("检查users表结构...")
        from sqlalchemy import inspect
        inspector = inspect(db.engine)
        columns = inspector.get_columns('users')
        print("users表字段:")
        for column in columns:
            print(f"  {column['name']}: {column['type']}")
        
        # 检查tool表结构
        print("检查tool表结构...")
        columns = inspector.get_columns('tool')
        print("tool表字段:")
        for column in columns:
            print(f"  {column['name']}: {column['type']}")
        
        # 创建admin用户
        print("创建admin用户...")
        admin_user = User(
            username=Config.ADMIN_USERNAME,
            is_admin=True
        )
        admin_user.set_password(Config.ADMIN_PASSWORD)
        db.session.add(admin_user)
        db.session.commit()
        
        # 初始化系统工具
        print("初始化系统工具...")
        Tool.init_system_tools()
        
        print("✅ 数据库初始化完成！")

if __name__ == '__main__':
    init_db()