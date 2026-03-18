"""
AI 聊天服务模块
提供高级流式聊天入口：带记忆、工具和上下文
"""
from .chat_simple import chat_simple
from .chat_advanced import chat_advanced, chat_advanced_with_history
from .chat_stream import chat_stream_advanced
from .memory import load_soul_memory, load_rules_memory, load_memories_for_chat
from .context import get_system_context, build_system_messages
from .tools import build_tools_schema
from .messages import (
    merge_messages_for_display,
    get_conversation_history,
    save_message,
    save_tool_call,
    save_tool_call_result,
    maybe_update_session_title,
)

__all__ = [
    'chat_simple',
    'chat_advanced',
    'chat_advanced_with_history',
    'chat_stream_advanced',
    'merge_messages_for_display',
    'get_conversation_history',
    'save_message',
    'save_tool_call',
    'save_tool_call_result',
    'maybe_update_session_title',
    'load_soul_memory',
    'load_rules_memory',
    'load_memories_for_chat',
    'get_system_context',
    'build_system_messages',
    'build_tools_schema',
]
