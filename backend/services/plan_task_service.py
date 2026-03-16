"""
计划任务执行服务
支持两种类型：message=向 AI 发送消息，notify_user=向用户发送消息
"""
from typing import Optional, Tuple

from app.models.plan_task import PlanTask, TASK_TYPE_MESSAGE, TASK_TYPE_NOTIFY_USER
from app.models.chat_message import ChatMessage
from app.models.ai_model import AIModel
from app.models.base import db
from utils.datetime_utils import now_beijing
from utils.logger import logger
from services.unified_session_service import get_or_create_unified_session
from services.chat_service import chat_advanced_with_history, _get_conversation_history


def _get_active_model_id() -> Optional[int]:
    """获取当前激活的模型 ID"""
    model = AIModel.query.filter_by(is_active=True).first()
    return model.id if model else None


def _record_task_run(task: PlanTask, success: bool, error_msg: Optional[str] = None) -> None:
    """记录任务执行结果"""
    task.last_run_at = now_beijing()
    task.last_run_status = 'success' if success else 'failed'
    task.last_run_error = None if success else (error_msg or '未知错误')
    db.session.commit()


def _execute_message_task(task: PlanTask) -> Tuple[bool, Optional[str]]:
    """执行「向 AI 发送消息」类型任务"""
    model_id = _get_active_model_id()
    if not model_id:
        _record_task_run(task, False, '请先激活一个 AI 模型')
        return False, '请先激活一个 AI 模型'

    message_content = (task.message_content or '').strip()
    if not message_content:
        _record_task_run(task, False, '消息内容为空')
        return False, '消息内容为空'

    session, err = get_or_create_unified_session(
        model_id=model_id,
        user_message=message_content,
        trigger_new_session=False,
    )
    if err or not session:
        _record_task_run(task, False, err or '无法获取会话')
        return False, err or '无法获取会话'

    # 保存用户消息（模拟用户发送给 AI）
    user_msg = ChatMessage(
        session_id=session.id,
        model_id=session.model_id,
        role='user',
        content=message_content,
        platform_user_name='计划任务',
    )
    db.session.add(user_msg)
    db.session.commit()

    history = _get_conversation_history(session_id=session.id, limit=40)
    history = history[:-1]

    result = chat_advanced_with_history(
        model_id=session.model_id,
        message=message_content,
        history=history,
        enable_tools=True,
        enable_memory=True,
        max_history_messages=20,
        session_id=session.id,
        save_model_id=session.model_id,
    )

    if not result.get('success'):
        err_msg = result.get('error', 'AI 处理失败')
        _record_task_run(task, False, err_msg)
        return False, err_msg

    reply = (result.get('response') or '').strip()
    ai_msg = ChatMessage(
        session_id=session.id,
        model_id=session.model_id,
        role='assistant',
        content=reply or '（暂无回复）',
    )
    db.session.add(ai_msg)
    session.updated_at = now_beijing()
    _record_task_run(task, True)

    from services.chat_service import _maybe_update_session_title
    _maybe_update_session_title(session.id, session.model_id)

    logger.info('[计划任务] 执行完成 task_id=%s session_id=%s', task.id, session.id)
    return True, None


def _execute_notify_user_task(task: PlanTask) -> Tuple[bool, Optional[str]]:
    """执行「向用户发送消息」类型任务"""
    from services.chat_tool_notify_service import send_message_to_chat_tool_users

    message_content = (task.message_content or '').strip()
    if not message_content:
        _record_task_run(task, False, '消息内容为空')
        return False, '消息内容为空'

    result = send_message_to_chat_tool_users(message_content)

    if result.get('error'):
        _record_task_run(task, False, result.get('error'))
        return False, result.get('error')
    sent = result.get('sent_count', 0)
    failed = result.get('failed_count', 0)
    if sent == 0 and failed > 0:
        details = result.get('details', [])
        errs = [d.get('error', '') for d in details if d.get('error')]
        err_msg = errs[0] if errs else '发送失败'
        _record_task_run(task, False, err_msg)
        return False, err_msg
    if sent == 0:
        err_msg = '没有可通知的用户，请先在聊天工具中配置可通知用户'
        _record_task_run(task, False, err_msg)
        return False, err_msg

    _record_task_run(task, True)
    logger.info('[计划任务] 向用户发送完成 task_id=%s sent=%s failed=%s', task.id, sent, failed)
    return True, None


def execute_plan_task(task: PlanTask) -> Tuple[bool, Optional[str]]:
    """
    执行计划任务，按 task_type 分支处理

    Returns:
        (success, error_msg)
    """
    try:
        task_type = (task.task_type or TASK_TYPE_MESSAGE).strip()
        if task_type == TASK_TYPE_NOTIFY_USER:
            return _execute_notify_user_task(task)
        return _execute_message_task(task)
    except Exception as e:
        logger.exception('[计划任务] 执行失败 task_id=%s: %s', task.id, e)
        _record_task_run(task, False, str(e))
        return False, str(e)
