"""
聊天工具消息处理服务
将聊天工具收到的消息发送给 AI，并返回回复内容
使用统一会话逻辑（与前端、计划任务一致）
"""
from typing import Optional, Tuple

from app.models.chat_tool import ChatTool
from app.models.chat_tool_user import ChatToolUser
from app.models.chat_session import ChatSession
from app.models.chat_message import ChatMessage
from app.models.ai_model import AIModel
from app.models.base import db
from services.chat_service import chat_advanced_with_history, merge_messages_for_display, get_conversation_history
from services.unified_session_service import get_or_create_unified_session, NEW_SESSION_KEYWORD
from utils.datetime_utils import now_beijing
from utils.logger import logger


def _get_active_model_id() -> Optional[int]:
    """获取当前激活的模型 ID"""
    model = AIModel.query.filter_by(is_active=True).first()
    return model.id if model else None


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
    处理聊天工具消息：获取/创建统一会话、保存消息、调用 AI、保存回复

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

            model_id = _get_active_model_id()
            if not model_id:
                return False, None, '请先激活一个 AI 模型'

            tool = ChatTool.query.get(tool_id)
            if not tool:
                return False, None, '聊天工具不存在'

            # 确保 ChatToolUser 存在（用于 can_notify 主动通知）
            platform = getattr(tool, 'platform', None) or 'feishu'
            chat_tool_user = ChatToolUser.query.filter_by(
                chat_tool_id=tool_id, platform_user_id=platform_user_id
            ).first()
            if not chat_tool_user:
                chat_tool_user = ChatToolUser(
                    chat_tool_id=tool_id,
                    platform_user_id=platform_user_id,
                    platform_user_name=platform_user_name,
                    platform=platform,
                    last_message_at=now_beijing(),
                )
                db.session.add(chat_tool_user)
                db.session.commit()
            else:
                if platform_user_name is not None and platform_user_name != chat_tool_user.platform_user_name:
                    chat_tool_user.platform_user_name = platform_user_name or None
                chat_tool_user.last_message_at = now_beijing()
                db.session.commit()

            # 使用统一会话逻辑：匹配最新会话，跨天且上条消息超过1小时才新建
            # 会话标题与网页端一致：优先使用用户消息前 10 字，空则用「会话」
            initial_title = ((message_content or '').strip()[:10] or '会话') if message_content else '会话'
            session, err = get_or_create_unified_session(
                model_id=model_id,
                user_message=message_content,
                trigger_new_session=(message_content or '').strip() == NEW_SESSION_KEYWORD,
                initial_title=initial_title,
            )
            if err or not session:
                return False, None, err or '无法获取会话'

            # 若用户发送「新会话」，不将其作为实际消息内容发送给 AI
            content_to_send = message_content.strip()
            if content_to_send == NEW_SESSION_KEYWORD:
                content_to_send = '（用户开启了新会话）'

            # 保存用户消息（含聊天工具名称，供前端展示）
            # 根因：飞书子进程中 ChatMessage 构造函数曾报 invalid keyword argument，
            # 且先 add 再 set 可确保 SQLAlchemy 正确追踪并持久化 chat_tool_name
            chat_tool_name_val = tool.name if tool else None
            logger.debug('[聊天工具] chat_tool_name 准备写入 tool_id=%s tool.name=%r chat_tool_name=%r', tool_id, tool.name if tool else None, chat_tool_name_val)
            user_msg = ChatMessage(
                session_id=session.id,
                model_id=session.model_id,
                role='user',
                content=message_content,
                platform_message_id=platform_message_id,
                platform_user_name=platform_user_name,
            )
            db.session.add(user_msg)
            user_msg.chat_tool_name = chat_tool_name_val
            # 更新会话的 chat_tool_id，使 session.to_dict() 能返回 chat_tool_name
            session.chat_tool_id = tool_id
            session.source = 'chat_tool'
            db.session.commit()
            logger.debug('[聊天工具] chat_tool_name 已提交 user_msg.id=%s chat_tool_name=%r', user_msg.id, getattr(user_msg, 'chat_tool_name', None))

            history = get_conversation_history(session_id=session.id, limit=40)
            history = history[:-1]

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

            ai_msg = ChatMessage(
                session_id=session.id,
                model_id=session.model_id,
                role='assistant',
                content=reply
            )
            db.session.add(ai_msg)
            session.updated_at = now_beijing()
            db.session.commit()

            from services.chat_service import maybe_update_session_title
            maybe_update_session_title(session.id, session.model_id)

            reply_content = reply
            logger.info('[聊天工具] 消息处理完成 tool_id=%s session_id=%s', tool_id, session.id)
            return True, reply_content, None
    except Exception as e:
        logger.exception('[聊天工具] 处理消息失败: %s', e)
        return False, None, str(e)


def get_session_messages(session_id: int) -> list:
    """获取会话的消息列表（使用统一 ChatMessage，与前端 chat 格式一致）"""
    messages = ChatMessage.query.filter_by(
        session_id=session_id
    ).order_by(ChatMessage.created_at.asc()).all()
    msg_list = [m.to_dict() for m in messages]
    # debug: 聊天工具会话中用户消息缺失 chat_tool_name 时告警，便于排查前端不显示来源标签
    session = ChatSession.query.get(session_id)
    if session and session.source == 'chat_tool':
        for m in msg_list:
            if m.get('role') == 'user' and not m.get('chat_tool_name'):
                logger.warning('[聊天工具] 用户消息缺失 chat_tool_name session_id=%s msg_id=%s platform_message_id=%s', session_id, m.get('id'), m.get('platform_message_id'))
    merged = merge_messages_for_display(msg_list)
    return merged
