"""
聊天工具消息处理服务
将聊天工具收到的消息发送给 AI，并返回回复内容
负责会话划分逻辑
使用统一的 ChatSession、ChatMessage 表（与前端聊天一致）
消息刷新依赖用户手动刷新网页，不推送实时更新
"""
from typing import Optional, Tuple, Any
from app.models.chat_tool import ChatTool
from app.models.chat_tool_user import ChatToolUser
from app.models.chat_session import ChatSession
from app.models.chat_message import ChatMessage
from app.models.ai_model import AIModel
from app.models.base import db
from services.chat_service import chat_advanced_with_history, merge_messages_for_display, _get_conversation_history
from utils.datetime_utils import now_beijing, is_same_day, hours_between
from utils.logger import logger

# 会话划分：距离上条消息超过 1 小时且跨天


SESSION_SPLIT_HOURS = 1.0
NEW_SESSION_KEYWORD = '新会话'


def _get_active_model_id() -> Optional[int]:
    """获取当前激活的模型 ID"""
    model = AIModel.query.filter_by(is_active=True).first()
    return model.id if model else None


def _build_session_title(
    platform_user_name: Optional[str],
    chat_tool_name: str,
    is_group: bool = False,
    platform_chat_id: Optional[str] = None,
) -> str:
    """构建会话标题：私聊 [用户名]在[工具]的对话；群聊 群聊[后缀]在[工具]的对话"""
    tool = (chat_tool_name or '').strip() or '聊天工具'
    if is_group and platform_chat_id:
        suffix = platform_chat_id[-8:] if len(platform_chat_id) >= 8 else platform_chat_id
        return f'群聊({suffix})在{tool}的对话'
    user = (platform_user_name or '').strip() or '用户'
    return f'{user}在{tool}的对话'


def _should_start_new_session(
    last_session: Optional[ChatSession],
    user_message: str
) -> bool:
    """
    判断是否应开启新会话
    1. 用户发送「新会话」
    2. 距离上条消息超过 1 小时且已跨天
    """
    if not last_session:
        return True
    # 规则 1：用户发送「新会话」
    if (user_message or '').strip() == NEW_SESSION_KEYWORD:
        return True
    # 规则 2：距离上条消息超过 1 小时且跨天
    last_msg = ChatMessage.query.filter_by(
        session_id=last_session.id
    ).order_by(ChatMessage.created_at.desc()).first()
    if not last_msg or not last_msg.created_at:
        return False
    now = now_beijing()
    if not is_same_day(last_msg.created_at, now):
        if hours_between(last_msg.created_at, now) >= SESSION_SPLIT_HOURS:
            return True
    return False


def get_or_create_session(
    tool_id: int,
    platform_user_id: str,
    platform_user_name: Optional[str],
    user_message: str,
    chat_type: str = 'p2p',
    platform_chat_id: Optional[str] = None,
) -> Tuple[Optional[ChatSession], Optional[str]]:
    """
    获取或创建聊天工具会话
    私聊：一人一会话，按 (tool_id, chat_tool_user_id) 隔离
    群聊：一群一会话，按 (tool_id, platform_chat_id) 隔离
    新会话规则：发送「新会话」或 距离上条消息超过1小时且跨天
    
    Returns:
        (session, error_msg)
    """
    try:
        from app import create_app
        app = create_app()
        with app.app_context():
            tool = ChatTool.query.get(tool_id)
            if not tool:
                return None, '聊天工具不存在'
            model_id = _get_active_model_id()
            if not model_id:
                return None, '请先激活一个 AI 模型'

            is_group = (chat_type or 'p2p').lower() in ('group', 'topic_group')
            last_session = None

            if is_group and platform_chat_id:
                # 群聊：按 platform_chat_id 查找
                last_session = ChatSession.query.filter(
                    ChatSession.source == 'chat_tool',
                    ChatSession.chat_tool_id == tool_id,
                    ChatSession.platform_chat_id == platform_chat_id,
                ).order_by(ChatSession.updated_at.desc()).first()
            else:
                # 私聊：按 chat_tool_user_id 查找
                user = ChatToolUser.query.filter_by(
                    chat_tool_id=tool_id,
                    platform_user_id=platform_user_id
                ).first()
                if not user:
                    return None, '用户未注册'
                last_session = ChatSession.query.filter(
                    ChatSession.source == 'chat_tool',
                    ChatSession.chat_tool_id == tool_id,
                    ChatSession.chat_tool_user_id == user.id,
                    ChatSession.platform_chat_id.is_(None),
                ).order_by(ChatSession.updated_at.desc()).first()

            if _should_start_new_session(last_session, user_message):
                if is_group and platform_chat_id:
                    title = _build_session_title(None, tool.name, is_group=True, platform_chat_id=platform_chat_id)
                    session = ChatSession(
                        model_id=model_id,
                        title=title,
                        source='chat_tool',
                        chat_tool_id=tool_id,
                        chat_tool_user_id=None,
                        platform_chat_id=platform_chat_id,
                    )
                else:
                    user = ChatToolUser.query.filter_by(
                        chat_tool_id=tool_id,
                        platform_user_id=platform_user_id
                    ).first()
                    if not user:
                        return None, '用户未注册'
                    title = _build_session_title(platform_user_name, tool.name)
                    session = ChatSession(
                        model_id=model_id,
                        title=title,
                        source='chat_tool',
                        chat_tool_id=tool_id,
                        chat_tool_user_id=user.id,
                        platform_chat_id=None,
                    )
                db.session.add(session)
                db.session.commit()
                logger.info(
                    '[聊天工具] 创建新会话 tool_id=%s %s session_id=%s',
                    tool_id,
                    f'chat={platform_chat_id}' if is_group else f'user={platform_user_id}',
                    session.id,
                )
                return session, None
            return last_session, None
    except Exception as e:
        logger.exception('[聊天工具] 获取/创建会话失败: %s', e)
        return None, str(e)


def process_message_and_reply(
    tool_id: int,
    platform_user_id: str,
    platform_user_name: Optional[str],
    message_content: str,
    platform_message_id: Optional[str] = None,
    chat_type: str = 'p2p',
    platform_chat_id: Optional[str] = None,
) -> Tuple[bool, Optional[str], Optional[str]]:
    """
    处理聊天工具消息：获取/创建会话、保存消息、调用 AI、保存回复
    
    Returns:
        (success, reply_content, error_msg)
    """
    try:
        from app import create_app
        app = create_app()
        with app.app_context():
            # 去重：同一 platform_message_id 只处理一次（飞书可能重复推送）
            if platform_message_id:
                existing = ChatMessage.query.filter_by(platform_message_id=platform_message_id).first()
                if existing:
                    logger.info('[聊天工具] 跳过重复消息 platform_message_id=%s', platform_message_id)
                    return False, None, '消息已处理过'
            session, err = get_or_create_session(
                tool_id,
                platform_user_id,
                platform_user_name,
                message_content,
                chat_type=chat_type,
                platform_chat_id=platform_chat_id,
            )
            if err or not session:
                return False, None, err or '无法获取会话'
            # 若用户发送「新会话」，不将其作为实际消息内容发送给 AI
            content_to_send = message_content.strip()
            if content_to_send == NEW_SESSION_KEYWORD:
                content_to_send = '（用户开启了新会话）'
            # 保存用户消息（使用统一 ChatMessage）；群聊时保存发送者名称便于前端展示
            user_msg = ChatMessage(
                session_id=session.id,
                model_id=session.model_id,
                role='user',
                content=message_content,
                platform_message_id=platform_message_id,
                platform_user_name=platform_user_name,
            )
            db.session.add(user_msg)
            db.session.commit()
            # 获取历史消息（含工具调用链，与前端一致）
            history = _get_conversation_history(session_id=session.id, limit=40)
            history = history[:-1]  # 排除刚加的 user_msg（当前消息由 message 参数传入）
            # 调用 AI（带历史、工具和记忆，并保存工具调用到 ChatMessage）
            result = chat_advanced_with_history(
                model_id=session.model_id,
                message=content_to_send,
                history=history,
                enable_tools=True,
                enable_memory=True,
                max_history_messages=20,
                session_id=session.id,
                save_model_id=session.model_id
            )
            if not result.get('success'):
                return False, None, result.get('error', 'AI 回复失败')
            reply = (result.get('response') or '').strip()
            if not reply:
                reply = '（暂无回复）'
            # 保存 AI 回复到 ChatMessage（工具调用已在 chat_advanced_with_history 中保存）
            ai_msg = ChatMessage(
                session_id=session.id,
                model_id=session.model_id,
                role='assistant',
                content=reply
            )
            db.session.add(ai_msg)
            session.updated_at = now_beijing()
            db.session.commit()
            # 使用合并后的完整内容（含工具调用结果）发送给聊天工具，与前端展示一致
            merged = get_session_messages(session.id)
            assistant_msgs = [m for m in merged if m.get('role') == 'assistant']
            reply_content = assistant_msgs[-1]['content'] if assistant_msgs else reply
            logger.info('[聊天工具] 消息处理完成 tool_id=%s session_id=%s', tool_id, session.id)
            return True, reply_content, None
    except Exception as e:
        logger.exception('[聊天工具] 处理消息失败: %s', e)
        return False, None, str(e)


def get_session_messages(session_id: int) -> list:
    """获取聊天工具会话的消息列表（使用统一 ChatMessage，与前端 chat 格式一致）"""
    messages = ChatMessage.query.filter_by(
        session_id=session_id
    ).order_by(ChatMessage.created_at.asc()).all()
    msg_list = [m.to_dict() for m in messages]
    return merge_messages_for_display(msg_list)
