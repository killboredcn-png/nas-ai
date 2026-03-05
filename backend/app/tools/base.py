"""
工具基类模块
定义工具的抽象基类
"""
from abc import ABC, abstractmethod
from typing import Any, Dict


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
