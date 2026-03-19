"""
系统工具模块
"""
from app.tools.base import ToolRegistry


# 导入其他工具模块，确保它们被注册
from app.tools import file_tools, emby_tools, tmdb_tools, moviepilot_tools, chat_tool_tools, plan_task_tools, docker_tools, memory_tools, certificate_tools, time_tools, postgres_tools, web_tools


def get_all_tools():
    """获取所有工具信息字典"""
    # 获取所有注册的工具
    return ToolRegistry.get_all_tools()


def get_tool(name: str):
    """获取指定工具信息"""
    return ToolRegistry.get_tool(name)


# 导出统一的工具注册表
TOOLS_REGISTRY = ToolRegistry.get_all_tools()

