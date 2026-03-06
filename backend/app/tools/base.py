"""
工具基类模块
定义工具的抽象基类和工具注册表
"""
from abc import ABC, abstractmethod
from typing import Any, Dict, Callable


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
    """工具注册表
    用于注册和管理所有工具
    """
    
    # 工具注册表，存储所有注册的工具
    _registry = {}
    
    @classmethod
    def register(cls, name: str, description: str, parameters: Dict[str, Any]):
        """装饰器：注册工具函数
        
        Args:
            name: 工具名称
            description: 工具描述
            parameters: 工具参数定义
        """
        def decorator(func: Callable):
            # 创建工具包装器，使其符合 BaseTool 接口
            class FunctionToolWrapper(BaseTool):
                @property
                def name(self) -> str:
                    return name
                
                @property
                def description(self) -> str:
                    return description
                
                @property
                def parameters(self) -> Dict[str, Any]:
                    return parameters
                
                def execute(self, **kwargs) -> Any:
                    return func(**kwargs)
            
            # 注册工具
            cls._registry[name] = FunctionToolWrapper
            return func
        return decorator
    
    @classmethod
    def get_all_tools(cls):
        """获取所有注册的工具类"""
        return cls._registry
    
    @classmethod
    def get_tool(cls, name: str):
        """获取指定名称的工具类"""
        return cls._registry.get(name)
    
    @classmethod
    def register_tool_class(cls, tool_cls):
        """注册工具类"""
        if issubclass(tool_cls, BaseTool):
            cls._registry[tool_cls().name] = tool_cls
