"""
系统工具模块
"""
from app.tools.base import ToolRegistry


# 导入其他工具模块，确保它们被注册
from app.tools import datetime_tools, file_tools


def get_all_tools():
    """获取所有工具实例"""
    # 获取所有注册的工具类
    all_tool_classes = ToolRegistry.get_all_tools()
    # 返回工具实例字典
    return {name: tool_cls() for name, tool_cls in all_tool_classes.items()}


def get_tool(name: str):
    """获取指定工具实例"""
    tool_cls = ToolRegistry.get_tool(name)
    if tool_cls:
        return tool_cls()
    return None

# 导出统一的工具注册表
TOOLS_REGISTRY = ToolRegistry.get_all_tools()

