"""
系统工具模块
"""
from datetime import datetime
import os
from app.tools.base import BaseTool


class GetCurrentTimeTool(BaseTool):
    """获取当前时间工具"""

    @property
    def name(self) -> str:
        return "get_current_time"

    @property
    def description(self) -> str:
        return "获取当前北京时间，返回格式化的日期和时间字符串"

    @property
    def parameters(self):
        return {
            "type": "object",
            "properties": {
                "format": {
                    "type": "string",
                    "description": "时间格式，默认：%Y-%m-%d %H:%M:%S",
                    "default": "%Y-%m-%d %H:%M:%S"
                }
            },
            "required": []
        }

    def execute(self, **kwargs) -> str:
        """
        获取当前时间
        
        Args:
            format: 时间格式字符串
            
        Returns:
            格式化的时间字符串
        """
        time_format = kwargs.get('format', '%Y-%m-%d %H:%M:%S')
        now = datetime.now()
        return now.strftime(time_format)


class ListDirectoryTool(BaseTool):
    """列举目录工具"""

    @property
    def name(self) -> str:
        return "list_directory"

    @property
    def description(self) -> str:
        return "列举指定目录下的文件和子目录，返回名称、类型（文件/目录）、大小等信息。当用户想要查看某个目录的内容时使用此工具。"

    @property
    def parameters(self):
        return {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "要列举的目录的完整路径，例如：/home/user/documents 或 /tmp"
                },
                "show_hidden": {
                    "type": "boolean",
                    "description": "是否显示隐藏文件（以.开头的文件），默认为 false",
                    "default": False
                }
            },
            "required": ["path"]
        }

    def execute(self, **kwargs) -> dict:
        """
        列举目录内容
        
        Args:
            path: 目录路径
            show_hidden: 是否显示隐藏文件
            
        Returns:
            包含文件和目录列表的字典
        """
        path = kwargs.get('path', '')
        show_hidden = kwargs.get('show_hidden', False)

        # 检查必需参数
        if not path:
            return {
                'error': '缺少必需参数：path。请提供要列举的目录的完整路径，例如：/home/user/documents 或 /tmp 或 /Volumes/PortableSSD/zm'
            }

        # 安全检查：限制访问范围
        allowed_prefixes = ['/volume1', '/volume2', '/share', '/tmp', '/home', '/Volumes/PortableSSD']
        is_allowed = any(path.startswith(prefix) for prefix in allowed_prefixes)
        
        if not is_allowed and not path.startswith('/'):
            # 相对路径，基于当前工作目录
            path = os.path.abspath(path)
            is_allowed = any(path.startswith(prefix) for prefix in allowed_prefixes)

        if not is_allowed:
            return {
                'error': f'不允许访问该路径：{path}',
                'allowed_prefixes': allowed_prefixes
            }

        if not os.path.exists(path):
            return {'error': f'目录不存在：{path}'}

        if not os.path.isdir(path):
            return {'error': f'不是目录：{path}'}

        try:
            items = []
            for entry in os.scandir(path):
                # 跳过隐藏文件
                if not show_hidden and entry.name.startswith('.'):
                    continue

                try:
                    stat = entry.stat()
                    item = {
                        'name': entry.name,
                        'path': entry.path,
                        'is_file': entry.is_file(),
                        'is_dir': entry.is_dir(),
                        'size': stat.st_size if entry.is_file() else None,
                        'modified_time': datetime.fromtimestamp(stat.st_mtime).isoformat()
                    }
                    items.append(item)
                except (PermissionError, OSError) as e:
                    items.append({
                        'name': entry.name,
                        'path': entry.path,
                        'error': str(e)
                    })

            # 排序：目录在前，文件在后
            items.sort(key=lambda x: (not x.get('is_dir', False), x['name'].lower()))

            return {
                'path': path,
                'total': len(items),
                'items': items
            }
        except PermissionError as e:
            return {'error': f'没有权限访问该目录：{str(e)}'}
        except OSError as e:
            return {'error': f'访问目录失败：{str(e)}'}


class UserConfirmationTool(BaseTool):
    """二次用户确认工具"""

    @property
    def name(self) -> str:
        return "user_confirmation"

    @property
    def description(self) -> str:
        return "在聊天中向用户发送确认请求，用户可以点击同意或拒绝。仅在聊天模式下可用，任务模式下不可用。"

    @property
    def parameters(self):
        return {
            "type": "object",
            "properties": {
                "message": {
                    "type": "string",
                    "description": "要询问用户的确认消息，例如：'您确定要执行此操作吗？'",
                    "required": True
                }
            },
            "required": ["message"]
        }

    def execute(self, **kwargs) -> dict:
        """
        执行用户确认操作
        
        Args:
            message: 要询问用户的确认消息
            
        Returns:
            包含确认请求信息的字典
        """
        message = kwargs.get('message', '')
        
        if not message:
            return {
                'error': '缺少必需参数：message。请提供要询问用户的确认消息。'
            }
        
        return {
            'type': 'confirmation_request',
            'message': message,
            'options': ['同意', '拒绝']
        }


# 工具注册表
TOOLS_REGISTRY = {
    'get_current_time': GetCurrentTimeTool,
    'list_directory': ListDirectoryTool,
    'user_confirmation': UserConfirmationTool,
}


def get_all_tools():
    """获取所有工具实例"""
    return {name: tool_cls() for name, tool_cls in TOOLS_REGISTRY.items()}


def get_tool(name: str):
    """获取指定工具实例"""
    tool_cls = TOOLS_REGISTRY.get(name)
    if tool_cls:
        return tool_cls()
    return None
