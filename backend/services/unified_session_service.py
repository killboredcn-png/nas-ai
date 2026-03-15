"""
统一会话服务
所有会话（前端、聊天工具、计划任务）遵循同一逻辑：
- 新会话条件：1) 用户主动「新会话」或点击新建  2) 跨天且距离上条消息超过1小时
- 否则：放入最新会话
"""
from typing import Optional, Tuple

from app.models.chat_session import ChatSession
from app.models.chat_message import ChatMessage
from app.models.base import db
from utils.datetime_utils import now_beijing, is_same_day, hours_between
from utils.logger import logger

SESSION_SPLIT_HOURS = 1.0
NEW_SESSION_KEYWORD = '新会话'


def _should_start_new_session(
    last_session: Optional[ChatSession],
    user_message: Optional[str],
    trigger_new_session: bool = False,
) -> bool:
    """
    判断是否应开启新会话
    1. 用户主动触发（新会话、点击新建）
    2. 跨天且距离上条消息超过 1 小时
    """
    if trigger_new_session:
        return True
    if (user_message or '').strip() == NEW_SESSION_KEYWORD:
        return True
    if not last_session:
        return True
    last_msg = ChatMessage.query.filter_by(session_id=last_session.id).order_by(
        ChatMessage.created_at.desc()
    ).first()
    if not last_msg or not last_msg.created_at:
        return False
    now = now_beijing()
    if not is_same_day(last_msg.created_at, now):
        if hours_between(last_msg.created_at, now) >= SESSION_SPLIT_HOURS:
            return True
    return False


def get_or_create_unified_session(
    model_id: int,
    user_message: Optional[str] = None,
    trigger_new_session: bool = False,
    initial_title: Optional[str] = None,
) -> Tuple[Optional[ChatSession], Optional[str]]:
    """
    获取或创建统一会话（按 model_id）
    前端、聊天工具、计划任务均使用此逻辑

    Args:
        model_id: 模型 ID
        user_message: 用户消息内容，用于判断「新会话」关键词
        trigger_new_session: 是否强制新建（如用户点击新建）
        initial_title: 新建会话时的标题

    Returns:
        (session, error_msg)
    """
    last_session = ChatSession.query.filter_by(model_id=model_id).order_by(
        ChatSession.updated_at.desc()
    ).first()

    if not _should_start_new_session(last_session, user_message, trigger_new_session):
        return last_session, None

    title = ((initial_title or '').strip() or '会话')[:10]
    session = ChatSession(
        model_id=model_id,
        title=title or '会话',
        source='chat',
    )
    db.session.add(session)
    db.session.commit()
    logger.info('[统一会话] 新建 session_id=%s model_id=%s', session.id, model_id)
    return session, None
