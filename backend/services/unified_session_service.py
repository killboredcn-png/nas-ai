"""
统一会话服务
所有会话（前端、聊天工具、计划任务）遵循同一逻辑：
- 消息有 session_id 时直接使用该会话
- 无 session_id 时：若用户点击新会话则新建；否则查 chat_messages 中 id 最大的消息，
  若该消息跨天且距离现在超过1小时则新建，否则使用该消息的 session_id
"""
from typing import Optional, Tuple

from app.models.chat_session import ChatSession
from app.models.chat_message import ChatMessage
from app.models.base import db
from utils.datetime_utils import now_beijing, is_same_day, hours_between
from utils.logger import logger

SESSION_SPLIT_HOURS = 1.0
NEW_SESSION_KEYWORD = '新会话'


def get_or_create_unified_session(
    model_id: int,
    user_message: Optional[str] = None,
    trigger_new_session: bool = False,
    initial_title: Optional[str] = None,
) -> Tuple[Optional[ChatSession], Optional[str]]:
    """
    获取或创建统一会话（按 model_id）
    前端、聊天工具、计划任务均使用此逻辑

    逻辑：
    - trigger_new_session（前端点击新会话后发送）：直接新建
    - 否则：查 chat_messages 中 id 最大的一条消息，若其时间跨天且距现在超过1小时则新建，否则使用其 session_id

    Args:
        model_id: 模型 ID
        user_message: 用户消息内容，用于判断「新会话」关键词
        trigger_new_session: 是否强制新建（如用户点击新建）
        initial_title: 新建会话时的标题

    Returns:
        (session, error_msg)
    """
    # 1. 用户主动新会话（前端点击新会话后发送，或发送「新会话」关键词）
    if trigger_new_session or ((user_message or '').strip() == NEW_SESSION_KEYWORD):
        session = _create_session(model_id, initial_title, source='chat')
        return session, None

    # 2. 查 chat_messages 中 id 最大的一条消息（按 model_id 限定，避免跨模型混用）
    last_msg = ChatMessage.query.filter_by(model_id=model_id).order_by(
        ChatMessage.id.desc()
    ).first()

    if not last_msg or not last_msg.session_id:
        session = _create_session(model_id, initial_title, source='chat')
        return session, None

    # 3. 检查该消息时间：跨天 且 距现在超过1小时 → 新建；否则使用其 session_id
    now = now_beijing()
    if not last_msg.created_at:
        session = ChatSession.query.get(last_msg.session_id)
        return session, None

    if is_same_day(last_msg.created_at, now):
        # 同一天，不新建
        session = ChatSession.query.get(last_msg.session_id)
        return session, None

    if hours_between(last_msg.created_at, now) < SESSION_SPLIT_HOURS:
        # 跨天但不足1小时，不新建
        session = ChatSession.query.get(last_msg.session_id)
        return session, None

    # 跨天且超过1小时，新建
    session = _create_session(model_id, initial_title, source='chat')
    return session, None


def _should_start_new_session(
    last_session: Optional[ChatSession],
    user_message: Optional[str],
    trigger_new_session: bool = False,
) -> bool:
    """供 get_or_create_chat_tool_session 使用：按会话的最后一条消息判断是否新建"""
    if trigger_new_session or ((user_message or '').strip() == NEW_SESSION_KEYWORD):
        return True
    if not last_session:
        return True
    last_msg = ChatMessage.query.filter_by(session_id=last_session.id).order_by(
        ChatMessage.id.desc()
    ).first()
    if not last_msg or not last_msg.created_at:
        return False
    now = now_beijing()
    if not is_same_day(last_msg.created_at, now) and hours_between(last_msg.created_at, now) >= SESSION_SPLIT_HOURS:
        return True
    return False


def _create_session(model_id: int, initial_title: Optional[str], source: str = 'chat') -> ChatSession:
    """创建新会话"""
    title = ((initial_title or '').strip() or '会话')[:10]
    session = ChatSession(
        model_id=model_id,
        title=title or '会话',
        source=source,
    )
    db.session.add(session)
    db.session.commit()
    logger.info('[统一会话] 新建 session_id=%s model_id=%s', session.id, model_id)
    return session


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

    # 会话标题与网页端一致：优先使用用户消息前 10 字，空则用「会话」
    title = ((user_message or '').strip()[:10] or '会话') if user_message else '会话'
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
