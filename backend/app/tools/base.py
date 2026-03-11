"""
工具基类模块
定义工具的抽象基类
"""
from abc import ABC, abstractmethod
from typing import Any, Dict, Type


class BaseTool(ABC):
    """工具基类"""

    @property
    @abstractmethod
    def name(self) -> str:
        """工具名称"""
        pass

    @property
    @abstractmethod
    def description(self) -> str:
        """工具描述"""
        pass

    @property
    def parameters(self) -> Dict[str, Any]:
        """工具参数定义"""
        return {}

    @abstractmethod
    def execute(self, **kwargs) -> Any:
        """执行工具"""
        pass

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            'name': self.name,
            'description': self.description,
            'parameters': self.parameters
        }


class ToolRegistry:
    """工具注册器"""
    
    _tools: Dict[str, Dict[str, Any]] = {}
    
    @classmethod
    def register(cls, name: str, description: str = '', parameters: Dict[str, Any] = None, result_to_string=None):
        """
        工具注册装饰器
        result_to_string: 可选，将工具结果转为人类可读字符串 (result, success) -> str
        """
        def decorator(func):
            cls._tools[name] = {
                'func': func,
                'name': name,
                'description': description,
                'parameters': parameters or {
                    'type': 'object',
                    'properties': {},
                    'required': []
                },
                'result_to_string': result_to_string
            }
            return func
        return decorator
    
    @classmethod
    def get_tool(cls, name: str) -> Dict[str, Any]:
        """获取指定工具信息"""
        return cls._tools.get(name)
    
    @classmethod
    def get_all_tools(cls) -> Dict[str, Dict[str, Any]]:
        """获取所有注册的工具"""
        return cls._tools.copy()
    
    @classmethod
    def clear(cls):
        """清空所有注册的工具"""
        cls._tools = {}
