"""
飞书聊天工具适配器
提供接收能力验证和发送消息测试
"""
import json
import requests
from typing import Dict, Any, Optional, Tuple
from utils.logger import logger


FEISHU_API_BASE = 'https://open.feishu.cn/open-apis'


def get_tenant_access_token(app_id: str, app_secret: str) -> Tuple[bool, Optional[str], Optional[str]]:
    """
    获取飞书 tenant_access_token，用于验证凭证和调用 API
    
    Args:
        app_id: 应用 App ID
        app_secret: 应用 App Secret
        
    Returns:
        (success, token_or_error, error_detail)
    """
    if not app_id or not app_secret:
        return False, None, '请填写 App ID 和 App Secret'
    
    url = f'{FEISHU_API_BASE}/auth/v3/tenant_access_token/internal'
    payload = {
        'app_id': app_id.strip(),
        'app_secret': app_secret.strip(),
    }
    
    try:
        resp = requests.post(url, json=payload, timeout=10)
        data = resp.json()
        
        if resp.status_code != 200:
            code = data.get('code', resp.status_code)
            msg = data.get('msg', '请求失败')
            return False, None, f'获取凭证失败: {msg} (code: {code})'
        
        token = data.get('tenant_access_token')
        if not token:
            return False, None, '响应中未包含 access_token'
        
        return True, token, None
    except requests.exceptions.Timeout:
        return False, None, '请求超时，请检查网络'
    except requests.exceptions.RequestException as e:
        logger.warning(f'飞书获取 token 请求异常: {e}')
        return False, None, f'请求失败: {str(e)}'
    except Exception as e:
        logger.exception(f'飞书获取 token 异常: {e}')
        return False, None, f'处理失败: {str(e)}'


def test_receive(app_id: str, app_secret: str) -> Dict[str, Any]:
    """
    测试接收能力：验证凭证是否有效
    飞书接收消息通过长连接 WebSocket 实现，凭证有效即可建立连接接收消息
    
    Args:
        app_id: 应用 App ID
        app_secret: 应用 App Secret
        
    Returns:
        { success: bool, message: str }
    """
    ok, token, err = get_tenant_access_token(app_id, app_secret)
    if not ok:
        return {'success': False, 'message': err or '凭证验证失败'}
    
    return {
        'success': True,
        'message': '凭证验证成功，应用可正常建立长连接接收消息'
    }


def test_send(
    app_id: str,
    app_secret: str,
    receive_id: str,
    receive_id_type: str = 'open_id',
    content: str = 'NAS AI 飞书连接测试消息'
) -> Dict[str, Any]:
    """
    测试发送能力：向指定用户或群组发送测试消息
    
    Args:
        app_id: 应用 App ID
        app_secret: 应用 App Secret
        receive_id: 接收者 ID（open_id / user_id / chat_id / email）
        receive_id_type: 接收者类型
        content: 测试消息内容
        
    Returns:
        { success: bool, message: str }
    """
    if not receive_id or not receive_id.strip():
        return {'success': False, 'message': '请填写测试接收 ID（如 open_id、user_id 或 chat_id）'}
    
    ok, token, err = get_tenant_access_token(app_id, app_secret)
    if not ok:
        return {'success': False, 'message': err or '凭证验证失败'}
    
    rt = (receive_id_type or 'open_id').strip().lower()
    if rt not in ('open_id', 'user_id', 'chat_id', 'email'):
        rt = 'open_id'
    
    url = f'{FEISHU_API_BASE}/im/v1/messages'
    params = {'receive_id_type': rt}
    headers = {
        'Authorization': f'Bearer {token}',
        'Content-Type': 'application/json',
    }
    payload = {
        'receive_id': receive_id.strip(),
        'msg_type': 'text',
        'content': json.dumps({'text': content}, ensure_ascii=False),
    }
    
    try:
        resp = requests.post(url, params=params, headers=headers, json=payload, timeout=10)
        data = resp.json()
        
        if resp.status_code == 200 and data.get('code') == 0:
            return {
                'success': True,
                'message': '测试消息发送成功'
            }
        
        code = data.get('code', resp.status_code)
        msg = data.get('msg', '发送失败')
        return {'success': False, 'message': f'发送失败: {msg} (code: {code})'}
        
    except requests.exceptions.Timeout:
        return {'success': False, 'message': '请求超时，请检查网络'}
    except requests.exceptions.RequestException as e:
        logger.warning(f'飞书发送消息请求异常: {e}')
        return {'success': False, 'message': f'请求失败: {str(e)}'}
    except Exception as e:
        logger.exception(f'飞书发送消息异常: {e}')
        return {'success': False, 'message': f'处理失败: {str(e)}'}
