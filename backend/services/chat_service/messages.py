"""消息保存、历史、合并与会话标题"""
import json
import threading
from typing import Any, Dict, List, Optional

from app.models.base import db
from app.models.chat_session import ChatSession
from app.models.chat_message import ChatMessage
from app.models.ai_model import AIModel
from app.tools import get_tool
from app.tools.skill_executor import is_skill_tool
from utils.logger import logger
from utils.http_client import post_with_retry

from .constants import SESSION_TITLE_MAX_LEN
from .tools import (
    is_tool_call_content,
    normalize_tool_call_for_display,
    tool_result_to_markdown,
)


def get_conversation_history(session_id: int, limit: int = 20) -> List[Dict[str, str]]:
    """获取会话历史消息"""
    messages = ChatMessage.query.filter_by(
        session_id=session_id
    ).order_by(ChatMessage.created_at.desc()).limit(limit).all()
    messages.reverse()
    return [{'role': msg.role, 'content': msg.content} for msg in messages]


def save_message(
    session_id: int,
    model_id: int,
    role: str,
    content: str,
    model_name: Optional[str] = None
) -> ChatMessage:
    """保存聊天消息到数据库（含 model_name 便于展示和历史追溯）"""
    if model_name is None:
        model = AIModel.query.get(model_id)
        model_name = model.name if model else None
    message = ChatMessage(
        session_id=session_id,
        model_id=model_id,
        model_name=model_name,
        role=role,
        content=content
    )
    db.session.add(message)
    db.session.commit()
    return message


def save_tool_call_result(
    session_id: int,
    model_id: int,
    tool_name: str,
    arguments: Dict[str, Any],
    result: Any,
    success: bool
) -> None:
    """保存工具调用结果到聊天历史"""
    args = arguments or {}
    content = {'t': 'tc', 'n': tool_name, 'a': args}
    if success:
        content['r'] = result
    else:
        content['e'] = result.get('error') if isinstance(result, dict) else (result if result else '执行失败')

    if is_skill_tool(tool_name):
        try:
            if success and isinstance(result, dict):
                if 'tools' in result:
                    content['s'] = f"技能 {result.get('skill', '')} 下共有 {len(result['tools'])} 个工具"
                else:
                    sub_tool = args.get('tool_name')
                    if sub_tool:
                        sub_info = get_tool(sub_tool)
                        if sub_info and callable(sub_info.get('result_to_string')):
                            content['s'] = sub_info['result_to_string'](result, success)
                        else:
                            content['s'] = str(result.get('content', result)) if result else '执行成功'
                    else:
                        content['s'] = str(result) if result else '执行成功'
            else:
                content['s'] = result.get('error', str(result)) if isinstance(result, dict) else str(result)
        except Exception as e:
            logger.warning(f"技能工具 {tool_name} result_to_string 失败: {e}")
        if not content.get('s'):
            content['s'] = tool_result_to_markdown(tool_name, result, content.get('e'), '').replace('> ', '').replace('\n\n', '').strip() or '已执行'
    else:
        tool_info = get_tool(tool_name)
        if tool_info and callable(tool_info.get('result_to_string')):
            try:
                content['s'] = tool_info['result_to_string'](result, success)
            except Exception as e:
                logger.warning(f"工具 {tool_name} result_to_string 失败: {e}")
        if not content.get('s'):
            content['s'] = tool_result_to_markdown(tool_name, result, content.get('e'), '').replace('> ', '').replace('\n\n', '').strip() or '已执行'

    save_message(
        session_id=session_id,
        model_id=model_id,
        role='assistant',
        content=json.dumps(content, ensure_ascii=False)
    )


def save_tool_call(
    session_id: int,
    model_id: int,
    tool_name: str,
    arguments: Dict[str, Any],
    call_id: str
) -> None:
    """保存工具调用记录（等待用户交互的工具）"""
    content = {
        'type': 'tool_call_pending',
        'tool_name': tool_name,
        'arguments': arguments,
        'call_id': call_id,
        'status': 'pending'
    }
    save_message(
        session_id=session_id,
        model_id=model_id,
        role='assistant',
        content=json.dumps(content, ensure_ascii=False)
    )


# 正在生成标题的会话 ID 集合，防止同一会话重复触发
_title_generating: set = set()
_title_generating_lock = threading.Lock()


def maybe_update_session_title(session_id: int, model_id: int) -> None:
    """
    AI 回复完成后调用：当用户消息数刚好为 2 时，后台异步用 AI 生成会话标题。
    不阻塞对话，且同一会话不会重复触发。
    """
    try:
        session = ChatSession.query.get(session_id)
        if not session:
            return
        user_count = ChatMessage.query.filter_by(session_id=session_id, role='user').count()
        if user_count != 2:
            return
        # 去重：标题已非默认（已生成过）则跳过
        first_user = (
            ChatMessage.query.filter_by(session_id=session_id, role='user')
            .order_by(ChatMessage.created_at.asc())
            .first()
        )
        default_title = ((first_user.content or '').strip() or '')[:SESSION_TITLE_MAX_LEN] if first_user else ''
        current_title = (session.title or '').strip()
        if current_title and current_title != '会话' and current_title != default_title:
            return
        # 去重：该会话正在生成中则跳过
        with _title_generating_lock:
            if session_id in _title_generating:
                return
            _title_generating.add(session_id)

        def _run() -> None:
            try:
                from app import create_app
                app = create_app()
                with app.app_context():
                    _do_update_session_title(session_id, model_id)
            finally:
                with _title_generating_lock:
                    _title_generating.discard(session_id)

        t = threading.Thread(target=_run, daemon=True)
        t.start()
    except Exception as e:
        logger.warning(f"调度会话标题更新失败 session_id={session_id}: {e}")
        with _title_generating_lock:
            _title_generating.discard(session_id)


def _do_update_session_title(session_id: int, model_id: int) -> None:
    """后台执行：调用 AI 生成并更新会话标题"""
    try:
        session = ChatSession.query.get(session_id)
        if not session:
            return
        user_count = ChatMessage.query.filter_by(session_id=session_id, role='user').count()
        if user_count != 2:
            return
        first_user = (
            ChatMessage.query.filter_by(session_id=session_id, role='user')
            .order_by(ChatMessage.created_at.asc())
            .first()
        )
        default_title = ((first_user.content or '').strip() or '')[:SESSION_TITLE_MAX_LEN] if first_user else ''
        current_title = (session.title or '').strip()
        if current_title and current_title != '会话' and current_title != default_title:
            return
        model = AIModel.query.get(model_id)
        if not model:
            return
        msgs = ChatMessage.query.filter_by(session_id=session_id).order_by(
            ChatMessage.created_at.asc()
        ).limit(20).all()
        history_for_title = []
        for m in msgs:
            if m.role not in ('user', 'assistant'):
                continue
            c = (m.content or '').strip()
            if not c or is_tool_call_content(c):
                continue
            history_for_title.append({'role': m.role, 'content': c[:500]})
        if not history_for_title:
            return
        sys_prompt = "你是助手。根据对话内容生成简洁标题，不超过10个字。只回复标题，不要标点、不要解释。"
        messages = [
            {'role': 'system', 'content': sys_prompt},
            *[{'role': m['role'], 'content': m['content']} for m in history_for_title],
            {'role': 'user', 'content': '请为以上对话设置一个标题，不超过10个字，直接回复标题即可。'},
        ]
        api_base = (model.api_base or 'https://api.openai.com/v1').rstrip('/')
        headers = {
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {model.api_key}',
        }
        payload = {
            'model': model.name,
            'messages': messages,
            'max_tokens': 50,
            'temperature': 0.3,
            'stream': False,
        }
        resp = post_with_retry(
            f'{api_base}/chat/completions',
            headers=headers,
            json=payload,
            timeout=60,
            max_retries=0,
        )
        if resp.status_code != 200:
            return
        result = resp.json()
        content = (result.get('choices', [{}])[0].get('message', {}).get('content') or '').strip()
        if not content:
            return
        title = content.replace('"', '').replace('「', '').replace('」', '').strip()[:SESSION_TITLE_MAX_LEN]
        if title:
            session.title = title
            from utils.datetime_utils import now_beijing
            session.updated_at = now_beijing()
            db.session.commit()
            logger.info(f"会话标题已更新 - session_id={session_id}, title={title}")
    except Exception as e:
        logger.warning(f"更新会话标题失败 session_id={session_id}: {e}")


def merge_messages_for_display(messages: List[Dict]) -> List[Dict]:
    """将同一轮 AI 回复合并为单条消息，工具调用输出结构化格式供前端 ToolCallDisplay 渲染"""
    result = []
    i = 0
    while i < len(messages):
        msg = messages[i]
        role = msg.get('role', '')
        content = msg.get('content', '')
        if role == 'user' or role != 'assistant':
            result.append(msg)
            i += 1
            continue
        parts = []
        start_i = i
        while i < len(messages) and messages[i].get('role') == 'assistant':
            m = messages[i]
            c = m.get('content') or ''
            if is_tool_call_content(c):
                try:
                    j = json.loads(c)
                    norm = normalize_tool_call_for_display(j)
                    tool_name = norm.get('tool_name', '')
                    err = norm.get('error')
                    status = 'failed' if err else 'completed'
                    parts.append({
                        'k': 'tool',
                        'tool_name': tool_name,
                        'arguments': norm.get('arguments') or {},
                        'status': status,
                        'result': norm.get('result'),
                        'error': err,
                        'summary': norm.get('summary'),
                    })
                except Exception:
                    if c.strip():
                        parts.append({'k': 'text', 'c': c})
            else:
                if c.strip():
                    parts.append({'k': 'text', 'c': c})
            i += 1
        if not parts:
            continue
        first_msg = messages[start_i]
        extra = {k: v for k, v in first_msg.items() if k not in ('role', 'content')}
        # 输出结构化 JSON，与流式消息格式一致，前端用 ToolCallDisplay 渲染
        merged_content = json.dumps({'t': 'a', 'p': parts}, ensure_ascii=False)
        result.append({'role': 'assistant', 'content': merged_content, **extra})
    return result
