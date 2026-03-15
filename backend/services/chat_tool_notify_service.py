"""
聊天工具主动通知服务
向所有已启动的聊天工具中可主动通知的用户发送消息（私聊）
消息保存到统一会话中
"""
from typing import Dict, Any, Optional, Tuple

from app.models.chat_tool import ChatTool
from app.models.chat_tool_user import ChatToolUser
from app.models.chat_message import ChatMessage
from app.models.ai_model import AIModel
from app.models.base import db
from utils.datetime_utils import now_beijing
from utils.logger import logger
from services.unified_session_service import get_or_create_unified_session


def _get_active_model_id() -> Optional[int]:
    """获取当前激活的模型 ID"""
    model = AIModel.query.filter_by(is_active=True).first()
    return model.id if model else None


def _send_feishu_message(config: dict, platform_user_id: str, content: str) -> Tuple[bool, Optional[str]]:
    """通过飞书发送消息给用户"""
    from services.feishu_adapter import get_tenant_access_token, FEISHU_API_BASE
    import json
    import requests

    app_id = (config.get('app_id') or '').strip()
    app_secret = (config.get('app_secret') or '').strip()
    if not app_id or not app_secret:
        return False, '飞书未配置 app_id 或 app_secret'

    ok, token, err = get_tenant_access_token(app_id, app_secret)
    if not ok or not token:
        return False, err or '获取飞书 token 失败'

    url = f'{FEISHU_API_BASE}/im/v1/messages'
    params = {'receive_id_type': 'open_id'}
    headers = {
        'Authorization': f'Bearer {token}',
        'Content-Type': 'application/json',
    }
    payload = {
        'receive_id': platform_user_id,
        'msg_type': 'text',
        'content': json.dumps({'text': content[:2048]}, ensure_ascii=False),
    }
    try:
        resp = requests.post(url, params=params, headers=headers, json=payload, timeout=10)
        data = resp.json()
        if resp.status_code == 200 and data.get('code') == 0:
            return True, None
        return False, data.get('msg', '发送失败')
    except Exception as e:
        logger.exception('[飞书] 发送消息异常: %s', e)
        return False, str(e)


def _send_wecom_message(config: dict, platform_user_id: str, content: str) -> Tuple[bool, Optional[str]]:
    """通过企业微信发送消息给用户"""
    from services.wecom_receiver import _get_access_token, _send_text_message, _markdown_to_plain_text

    corpid = (config.get('corpid') or '').strip()
    corpsecret = (config.get('corpsecret') or '').strip()
    agent_id = (config.get('agent_id') or '').strip()
    proxy_url = (config.get('proxy_url') or '').strip() or None

    if not corpid or not corpsecret or not agent_id:
        return False, '企业微信未配置 corpid、corpsecret 或 agent_id'

    token = _get_access_token(corpid, corpsecret, proxy_url)
    if not token:
        return False, '获取企业微信 token 失败'

    plain_content = _markdown_to_plain_text(content)
    ok = _send_text_message(token, agent_id, platform_user_id, plain_content[:2048], proxy_url)
    return ok, None if ok else '发送失败'


def send_message_to_chat_tool_users(message: str) -> Dict[str, Any]:
    """
    向所有已启动的聊天工具中可主动通知的用户发送消息（私聊）
    消息保存到统一会话中，并通过平台 API 发送给各用户

    1. 获取统一会话，保存 assistant 消息
    2. 遍历所有 is_active 的 ChatTool 及 can_notify 用户，通过平台 API 发送
    """
    if not message or not str(message).strip():
        return {'success': False, 'sent_count': 0, 'failed_count': 0, 'details': [], 'error': '消息内容不能为空'}

    message = str(message).strip()
    model_id = _get_active_model_id()
    if not model_id:
        return {'success': False, 'sent_count': 0, 'failed_count': 0, 'details': [], 'error': '请先激活一个 AI 模型'}

    session, err = get_or_create_unified_session(model_id=model_id, user_message=None, trigger_new_session=False)
    if err or not session:
        return {'success': False, 'sent_count': 0, 'failed_count': 0, 'details': [], 'error': err or '无法获取会话'}

    # 保存消息到统一会话（assistant 角色）
    ai_msg = ChatMessage(session_id=session.id, model_id=session.model_id, role='assistant', content=message)
    db.session.add(ai_msg)
    session.updated_at = now_beijing()
    db.session.commit()

    tools = ChatTool.query.filter_by(is_active=True).all()
    details = []
    sent_count = 0
    failed_count = 0

    for tool in tools:
        config = tool.config or {}
        platform = (tool.platform or '').lower()

        if platform == 'dingtalk':
            continue
        if platform not in ('feishu', 'wecom'):
            continue

        users = ChatToolUser.query.filter_by(chat_tool_id=tool.id, can_notify=True).all()

        for user in users:
            platform_user_id = (user.platform_user_id or '').strip()
            if not platform_user_id:
                details.append({'tool_name': tool.name, 'user_name': user.platform_user_name or '?', 'success': False, 'error': '用户 ID 为空'})
                failed_count += 1
                continue

            try:
                if platform == 'feishu':
                    ok, send_err = _send_feishu_message(config, platform_user_id, message)
                else:
                    ok, send_err = _send_wecom_message(config, platform_user_id, message)

                if ok:
                    details.append({'tool_name': tool.name, 'user_name': user.platform_user_name or platform_user_id, 'success': True})
                    sent_count += 1
                else:
                    details.append({'tool_name': tool.name, 'user_name': user.platform_user_name or platform_user_id, 'success': False, 'error': send_err or '发送失败'})
                    failed_count += 1
            except Exception as e:
                logger.exception('[聊天工具通知] 发送异常 tool=%s user=%s: %s', tool.name, platform_user_id, e)
                details.append({'tool_name': tool.name, 'user_name': user.platform_user_name or platform_user_id, 'success': False, 'error': str(e)})
                failed_count += 1

    return {
        'success': failed_count == 0,
        'sent_count': sent_count,
        'failed_count': failed_count,
        'details': details,
    }
