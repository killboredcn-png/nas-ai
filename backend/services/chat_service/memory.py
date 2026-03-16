"""记忆加载相关"""
import os
from typing import Tuple

from utils.logger import logger

from .constants import SOUL_MEMORY_PATH, RULES_MEMORY_PATH


def load_soul_memory() -> str:
    """加载灵魂记忆文件内容"""
    try:
        if os.path.exists(SOUL_MEMORY_PATH):
            with open(SOUL_MEMORY_PATH, 'r', encoding='utf-8') as f:
                return f.read().strip()
    except Exception as e:
        logger.warning(f"加载灵魂记忆文件失败：{e}")
    return ""


def load_rules_memory() -> str:
    """加载规则记忆文件内容"""
    try:
        if os.path.exists(RULES_MEMORY_PATH):
            with open(RULES_MEMORY_PATH, 'r', encoding='utf-8') as f:
                return f.read().strip()
    except Exception as e:
        logger.warning(f"加载规则记忆文件失败：{e}")
    return ""


def load_memories_for_chat(user_message: str) -> Tuple[str, str]:
    """
    加载记忆用于对话
    Returns:
        (short_term_str, long_term_str)
    """
    from services.memory_service import load_short_term_memories, load_long_term_memories_for_chat
    short_term = load_short_term_memories()
    long_term = load_long_term_memories_for_chat(user_message or '') if user_message else ''
    return short_term, long_term
