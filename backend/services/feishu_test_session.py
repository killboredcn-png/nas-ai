"""
飞书测试会话管理
点击开始测试后，建立长连接等待用户发消息，收到后回复「测试成功」
使用 multiprocessing 在独立进程中运行 WebSocket 客户端，避免与 Flask-SocketIO 的 event loop 冲突
"""
import json
import uuid
import time
import multiprocessing
import requests
from typing import Dict, Any, Optional
from utils.logger import logger

FEISHU_API_BASE = 'https://open.feishu.cn/open-apis'

# 使用 Manager 创建跨进程共享的会话存储
_manager: Optional[multiprocessing.Manager] = None
_sessions: Optional[Any] = None  # Manager().dict() 代理
# session_id -> Process，用于停止时终止子进程
_processes: Dict[str, multiprocessing.Process] = {}


def _get_sessions():
    """延迟初始化 Manager 和 sessions（需在主进程调用）"""
    global _manager, _sessions
    if _sessions is None:
        _manager = multiprocessing.Manager()
        _sessions = _manager.dict()
    return _sessions


# 会话过期时间（秒）
SESSION_TTL = 180


def _get_token(app_id: str, app_secret: str) -> Optional[str]:
    """获取 tenant_access_token"""
    url = f'{FEISHU_API_BASE}/auth/v3/tenant_access_token/internal'
    try:
        resp = requests.post(url, json={
            'app_id': app_id.strip(),
            'app_secret': app_secret.strip(),
        }, timeout=10)
        data = resp.json()
        if resp.status_code == 200 and data.get('tenant_access_token'):
            return data['tenant_access_token']
    except Exception as e:
        logger.warning(f'飞书获取 token 失败: {e}')
    return None


def _get_user_info(app_id: str, app_secret: str, user_id: str, user_id_type: str = 'open_id') -> Optional[str]:
    """通过 open_id/user_id/union_id 获取飞书用户名称"""
    if not user_id:
        return None
    token = _get_token(app_id, app_secret)
    if not token:
        return None
    url = f'{FEISHU_API_BASE}/contact/v3/users/{user_id}'
    headers = {'Authorization': f'Bearer {token}'}
    try:
        resp = requests.get(url, headers=headers, params={'user_id_type': user_id_type}, timeout=10)
        data = resp.json()
        if resp.status_code == 200 and data.get('code') == 0:
            user = data.get('data', {}).get('user', {})
            return user.get('name') or user.get('en_name') or None
        if data.get('code') != 0:
            logger.warning(f'飞书获取用户信息失败: code={data.get("code")} msg={data.get("msg")}，请确认应用已开启「以应用身份读取通讯录」权限')
    except Exception as e:
        logger.warning(f'飞书获取用户信息失败: {e}')
    return None


def _get_sender_ids(sender: dict) -> list:
    """从 sender_id 中提取 (id, type) 列表，兼容 snake_case 与 camelCase"""
    if not isinstance(sender, dict):
        return []
    # 兼容多种字段名格式
    ids = []
    for key, uid_type in [('open_id', 'open_id'), ('user_id', 'user_id'), ('union_id', 'union_id'),
                          ('openId', 'open_id'), ('userId', 'user_id'), ('unionId', 'union_id')]:
        val = sender.get(key)
        if val and isinstance(val, str):
            ids.append((val, uid_type))
    return ids


def _reply_message(app_id: str, app_secret: str, message_id: str, content: str) -> bool:
    """回复消息"""
    token = _get_token(app_id, app_secret)
    if not token:
        return False
    url = f'{FEISHU_API_BASE}/im/v1/messages/{message_id}/reply'
    headers = {
        'Authorization': f'Bearer {token}',
        'Content-Type': 'application/json',
    }
    payload = {
        'content': json.dumps({'text': content}, ensure_ascii=False),
        'msg_type': 'text',
    }
    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=10)
        data = resp.json()
        return resp.status_code == 200 and data.get('code') == 0
    except Exception as e:
        logger.warning(f'飞书回复消息失败: {e}')
        return False


def _extract_message_from_event(data: Any) -> Optional[Dict[str, Any]]:
    """从事件数据中提取消息内容，支持 lark-oapi 对象和 dict"""
    try:
        # 尝试用 lark_oapi 的 JSON.marshal 序列化
        ev = None
        try:
            import lark_oapi as lark
            if hasattr(lark, 'JSON') and hasattr(lark.JSON, 'marshal'):
                raw = lark.JSON.marshal(data)
                if isinstance(raw, str):
                    ev = json.loads(raw)
                else:
                    ev = raw
                ev = ev.get('event', ev) if isinstance(ev, dict) else ev
        except Exception:
            pass

        if not ev and hasattr(data, 'event'):
            ev = data.event
        if not ev and isinstance(data, dict):
            ev = data.get('event', data)

        if not ev:
            return None

        # 转为 dict 便于处理
        if not isinstance(ev, dict):
            try:
                import lark_oapi as lark
                ev = json.loads(lark.JSON.marshal(ev))
            except Exception:
                ev = getattr(ev, '__dict__', {}) or {}

        msg = ev.get('message') or ev
        if not isinstance(msg, dict):
            msg = getattr(msg, '__dict__', {}) or {}

        msg_id = msg.get('message_id')
        content_raw = msg.get('content', '')
        msg_type = msg.get('message_type', 'text')

        text = ''
        if content_raw:
            try:
                c = json.loads(content_raw) if isinstance(content_raw, str) else content_raw
                text = c.get('text', str(c))
            except Exception:
                text = str(content_raw)

        sender = ev.get('sender', {})
        if not isinstance(sender, dict):
            sender = getattr(sender, '__dict__', {}) or {}
        sender_id = sender.get('sender_id', {})
        if not isinstance(sender_id, dict):
            sender_id = getattr(sender_id, '__dict__', {}) or {}

        return {
            'message_id': msg_id,
            'message_type': msg_type,
            'content': text,
            'sender': sender_id,
        }
    except Exception as e:
        logger.warning(f'解析飞书事件失败: {e}')
        return None


def _run_ws_client_worker(session_id: str, app_id: str, app_secret: str, sessions_proxy: Any) -> None:
    """
    在独立进程中运行飞书 WebSocket 客户端
    使用 multiprocessing 避免与主进程的 event loop 冲突（Flask-SocketIO 等）
    """
    try:
        import lark_oapi as lark
    except ImportError:
        sessions_proxy[session_id] = dict(sessions_proxy.get(session_id, {}), **{
            'status': 'error',
            'error': '请安装 lark-oapi: pip install lark-oapi>=1.4.0',
        })
        return

    app_id = app_id.strip()
    app_secret = app_secret.strip()

    def handle_message(data: Any) -> None:
        s = sessions_proxy.get(session_id)
        if not s or s.get('status') != 'waiting':
            return

        info = _extract_message_from_event(data)
        if not info:
            logger.warning('[聊天工具] 飞书消息解析失败，无法提取内容 session=%s', session_id[:8])
            return

        msg_id = info.get('message_id')
        text = info.get('content', '')
        sender = dict(info.get('sender', {}))
        logger.info(
            '[聊天工具] 收到飞书消息 session=%s message_id=%s sender=%s content=%s',
            session_id[:8], msg_id, sender, (text[:100] + '...' if len(text) > 100 else text) if text else '(空)'
        )
        for uid, uid_type in _get_sender_ids(sender):
            user_name = _get_user_info(app_id, app_secret, uid, uid_type)
            if user_name:
                sender['name'] = user_name
                break

        s = dict(sessions_proxy.get(session_id, {}))
        s['status'] = 'received'
        s['received_message'] = {'message_id': msg_id, 'content': text, 'sender': sender}
        s['received_at'] = time.time()
        sessions_proxy[session_id] = s

        ok = _reply_message(app_id, app_secret, msg_id, '测试成功')
        s = dict(sessions_proxy.get(session_id, {}))
        s['status'] = 'replied' if ok else 'reply_failed'
        s['reply_success'] = ok
        if not ok:
            s['error'] = '回复消息失败'
        sessions_proxy[session_id] = s
        logger.info('[聊天工具] 飞书测试回复 %s message_id=%s', '成功' if ok else '失败', msg_id)

    try:
        handler = lark.EventDispatcherHandler.builder('', '').register_p2_im_message_receive_v1(handle_message).build()
        cli = lark.ws.Client(app_id, app_secret, event_handler=handler, log_level=lark.LogLevel.WARNING)

        s = dict(sessions_proxy.get(session_id, {}))
        s['status'] = 'waiting'
        sessions_proxy[session_id] = s

        cli.start()
    except Exception as e:
        logger.exception(f'飞书 WebSocket 连接异常: {e}')
        s = dict(sessions_proxy.get(session_id, {}))
        s['status'] = 'error'
        s['error'] = str(e)
        sessions_proxy[session_id] = s


def start_test(app_id: str, app_secret: str) -> Dict[str, Any]:
    """
    开始飞书测试会话
    在独立进程中启动 WebSocket 客户端，避免 event loop 冲突
    """
    if not app_id or not app_secret:
        return {'success': False, 'error': '请填写 App ID 和 App Secret'}

    try:
        import lark_oapi as lark
    except ImportError:
        return {'success': False, 'error': '请安装 lark-oapi: pip install lark-oapi>=1.4.0'}

    sessions = _get_sessions()
    session_id = str(uuid.uuid4())
    sessions[session_id] = {
        'status': 'starting',
        'app_id': app_id.strip(),
        'app_secret': app_secret.strip(),
        'received_message': None,
        'error': None,
        'reply_success': None,
        'created_at': time.time(),
    }

    p = multiprocessing.Process(
        target=_run_ws_client_worker,
        args=(session_id, app_id, app_secret, sessions),
        daemon=True,
    )
    p.start()
    _processes[session_id] = p

    # 等待连接建立（子进程会设置 waiting 或 error）
    for _ in range(30):
        time.sleep(0.5)
        s = sessions.get(session_id)
        if not s:
            break
        st = s.get('status')
        if st == 'waiting':
            return {'success': True, 'session_id': session_id}
        if st == 'error':
            return {'success': True, 'session_id': session_id}

    return {'success': True, 'session_id': session_id}


def get_status(session_id: str) -> Optional[Dict[str, Any]]:
    """获取测试会话状态"""
    sessions = _get_sessions()
    s = sessions.get(session_id)
    if not s:
        return None
    now = time.time()
    if now - s.get('created_at', 0) > SESSION_TTL:
        sessions.pop(session_id, None)
        return None
    return {
        'status': s.get('status'),
        'received_message': s.get('received_message'),
        'error': s.get('error'),
        'reply_success': s.get('reply_success'),
    }


def stop_test(session_id: str) -> None:
    """停止测试：终止 WebSocket 子进程并清理会话"""
    sessions = _get_sessions()
    sessions.pop(session_id, None)
    p = _processes.pop(session_id, None)
    if p and p.is_alive():
        try:
            p.terminate()
            p.join(timeout=3)
            if p.is_alive():
                p.kill()
        except Exception as e:
            logger.warning(f'终止飞书测试进程失败: {e}')
