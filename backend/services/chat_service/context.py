"""上下文构建相关"""
from typing import Any, Dict, List

from utils.logger import logger


def get_current_time_str() -> str:
    """获取当前北京时间（CST）字符串"""
    from utils.datetime_utils import now_beijing
    return now_beijing().strftime('%Y-%m-%d %H:%M:%S')


def get_system_context() -> str:
    """获取系统上下文信息"""
    try:
        from app.models.system_context import SystemContext
        contexts = SystemContext.query.filter_by(is_active=True).all()
        if not contexts:
            return "## 系统上下文\n\n### 运行环境\n- 应用名称：NAS AI\n- 运行位置：NAS 设备\n- 主要功能：帮助用户管理和使用 NAS 设备"

        context_str = "## 系统上下文\n\n### 运行环境\n- 应用名称：NAS AI\n- 运行位置：NAS 设备\n- 主要功能：帮助用户管理和使用 NAS 设备\n\n### 系统配置\n"
        for ctx in contexts:
            context_str += f"- {ctx.name}：{ctx.value}\n"
        return context_str
    except Exception as e:
        logger.error(f"获取系统上下文失败：{e}")
        return "## 系统上下文\n\n### 运行环境\n- 应用名称：NAS AI\n- 运行位置：NAS 设备\n- 主要功能：帮助用户管理和使用 NAS 设备"


def build_system_messages(
    message: str,
    chat_mode: str = 'chat',
    enable_memory: bool = True,
) -> List[Dict[str, Any]]:
    """
    构建统一的系统消息列表（含当前时间、系统上下文、记忆等）
    供网页端、聊天工具、计划任务等所有入口统一使用，确保 AI 始终知道当前时间
    """
    system_messages: List[Dict[str, Any]] = []
    if enable_memory:
        from .memory import load_soul_memory, load_rules_memory, load_memories_for_chat
        soul = load_soul_memory()
        if soul:
            system_messages.append({'role': 'system', 'content': f"# AI 灵魂记忆\n\n{soul}"})
        rules = load_rules_memory()
        if rules:
            system_messages.append({'role': 'system', 'content': f"# AI 沟通规则\n\n{rules}"})
        short_term, long_term = load_memories_for_chat(message)
        if short_term or long_term:
            parts = []
            if short_term:
                parts.append(f"# 短期记忆（近期每日记录）\n\n{short_term}")
            if long_term:
                parts.append(f"# 长期记忆\n\n{long_term}")
            if parts:
                system_messages.append({'role': 'system', 'content': "\n\n".join(parts)})
    system_messages.append({'role': 'system', 'content': get_system_context()})
    system_messages.append({
        'role': 'system',
        'content': f"【当前时间】{get_current_time_str()} 北京时间。当用户询问时间时，必须直接使用此时间回答，切勿使用训练数据或其他推测。"
    })
    if chat_mode == 'task':
        system_messages.append({'role': 'system', 'content': "## 当前模式：任务模式\n\n你正在帮助用户执行具体任务。"})
    else:
        system_messages.append({'role': 'system', 'content': "## 当前模式：聊天模式\n\n你正在与用户进行日常对话。"})
    return system_messages
