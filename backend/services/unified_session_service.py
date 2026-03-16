"""
统一会话服务
所有会话（前端、聊天工具、计划任务）遵循同一逻辑：
- 消息匹配最新会话，除非满足新建条件
- 新会话条件：1) 用户主动「新会话」或点击新建  2) 跨天且距离上条消息超过1小时
- 否则：放入最新会话（企业微信、飞书、计划任务共用同一会话池）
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


def get_or_create_chat_tool_session(
    model_id: int,
    chat_tool_id: int,
    platform_user_id: str,
    platform_user_name: Optional[str],
    platform_chat_id: Optional[str] = None,
    user_message: Optional[str] = None,
    trigger_new_session: bool = False,
    platform: str = 'feishu',
) -> Tuple[Optional[ChatSession], Optional[str]]:
    """
    获取或创建聊天工具专用会话（source=chat_tool）
    按 (model_id, chat_tool_id, platform_chat_id 或 chat_tool_user_id) 查找
    """
    from app.models.chat_tool_user import ChatToolUser

    chat_tool_user = ChatToolUser.query.filter_by(
        chat_tool_id=chat_tool_id, platform_user_id=platform_user_id
    ).first()
    if not chat_tool_user:
        chat_tool_user = ChatToolUser(
            chat_tool_id=chat_tool_id,
            platform_user_id=platform_user_id,
            platform_user_name=platform_user_name,
            platform=platform,
        )
        db.session.add(chat_tool_user)
        db.session.commit()
    elif platform_user_name is not None and platform_user_name != chat_tool_user.platform_user_name:
        chat_tool_user.platform_user_name = platform_user_name or None
        db.session.commit()

    q = ChatSession.query.filter_by(
        model_id=model_id,
        source='chat_tool',
        chat_tool_id=chat_tool_id,
    )
    if platform_chat_id:
        q = q.filter_by(platform_chat_id=platform_chat_id)
    else:
        q = q.filter_by(chat_tool_user_id=chat_tool_user.id)
    last_session = q.order_by(ChatSession.updated_at.desc()).first()

    if not _should_start_new_session(last_session, user_message, trigger_new_session):
        return last_session, None

    title = ((platform_user_name or '').strip() or '会话')[:10]
    session = ChatSession(
        model_id=model_id,
        title=title or '会话',
        source='chat_tool',
        chat_tool_id=chat_tool_id,
        chat_tool_user_id=chat_tool_user.id if not platform_chat_id else None,
        platform_chat_id=platform_chat_id,
    )
    db.session.add(session)
    db.session.commit()
    logger.info('[统一会话] 新建聊天工具会话 session_id=%s chat_tool_id=%s', session.id, chat_tool_id)
    return session, None
