"""
飞书聊天工具消息接收服务
- 生产模式：已启用的飞书工具建立持久 WebSocket，收到消息时保存用户
- 测试模式：复用生产连接或独立进程，收到消息时保存用户并回复「测试成功」
同一 app_id 仅维持一个连接，避免重复建连
同一会话（私聊/群聊）内消息按顺序处理，AI 未回复完时新消息排队等待
"""
import json
import re
import threading
import uuid
import time
import multiprocessing
import requests
from datetime import datetime
from typing import Dict, Any, Optional
from utils.logger import logger

FEISHU_API_BASE = 'https://open.feishu.cn/open-apis'

_manager: Optional[multiprocessing.Manager] = None
_sessions: Optional[Any] = None
_production_ready: Optional[Any] = None  # Manager().dict() 代理，tool_id -> True 表示连接就绪
_production_processes: Dict[int, multiprocessing.Process] = {}
_test_processes: Dict[str, multiprocessing.Process] = {}
SESSION_TTL = 180

# 同一会话内串行处理：每个 (tool_id, chat_key) 一把锁，保证按顺序回复
_chat_locks: Dict[tuple, threading.Lock] = {}
_chat_locks_mutex = threading.Lock()


def _get_chat_lock(tool_id: int, chat_key: str) -> threading.Lock:
    """获取会话锁，同一 chat_key 的消息将串行处理"""
    with _chat_locks_mutex:
        key = (tool_id, chat_key)
        if key not in _chat_locks:
            _chat_locks[key] = threading.Lock()
        return _chat_locks[key]


def _get_sessions():
    global _manager, _sessions
    if _sessions is None:
        _manager = multiprocessing.Manager()
        _sessions = _manager.dict()
    return _sessions


def _get_production_ready():
    """获取跨进程共享的「飞书连接就绪」状态，tool_id -> True 表示可接收消息"""
    global _production_ready
    if _production_ready is None:
        _get_sessions()
        _production_ready = _manager.dict()
    return _production_ready


def get_feishu_connection_status() -> Dict[int, bool]:
    """返回各飞书工具的连接就绪状态，供前端展示「启用中」/「已启用」"""
    ready_proxy = _get_production_ready()
    result = {}
    for tid, p in list(_production_processes.items()):
        if p and p.is_alive():
            result[tid] = bool(ready_proxy.get(tid))
        else:
            result[tid] = False
    return result


def _get_token(app_id: str, app_secret: str) -> Optional[str]:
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
            name = user.get('name') or user.get('en_name') or None
            return name
        if data.get('code') != 0:
            logger.warning(f'飞书获取用户信息失败: code={data.get("code")} msg={data.get("msg")}')
    except Exception as e:
        logger.warning(f'飞书获取用户信息失败: {e}')
    return None


_bot_open_id_cache: Dict[str, Optional[str]] = {}  # (app_id,) -> bot open_id


def _get_bot_open_id(app_id: str, app_secret: str) -> Optional[str]:
    """获取机器人 open_id，用于判断群聊中是否 @ 了本机器人。结果会缓存。"""
    cache_key = app_id
    if cache_key in _bot_open_id_cache:
        return _bot_open_id_cache[cache_key]
    token = _get_token(app_id, app_secret)
    if not token:
        _bot_open_id_cache[cache_key] = None
        return None
    url = f'{FEISHU_API_BASE}/bot/v3/info'
    headers = {'Authorization': f'Bearer {token}'}
    try:
        resp = requests.get(url, headers=headers, timeout=10)
        data = resp.json()
        if resp.status_code == 200 and data.get('code') == 0:
            bot = data.get('data', {}).get('bot', {})
            oid = bot.get('open_id')
            _bot_open_id_cache[cache_key] = oid
            return oid
    except Exception as e:
        logger.debug('飞书获取机器人信息失败(将用 content 判断): %s', e)
    _bot_open_id_cache[cache_key] = None
    return None


def _strip_at_mentions(content: str) -> str:
    """去掉群聊 @ 消息中的 @ 占位符，不传给 AI。支持 @_user_N 及 <at ...>@_user_N</at> 格式"""
    if not content:
        return content
    # 去掉 <at user_id="xxx">@_user_N</at> 整段
    s = re.sub(r'<at[^>]*>@_user_\d+</at>\s*', '', content)
    # 去掉独立的 @_user_N
    s = re.sub(r'\s*@_user_\d+\s*', ' ', s)
    return s.strip()


def _is_bot_mentioned_in_group(info: dict, app_id: str, app_secret: str) -> bool:
    """
    判断群聊消息是否 @ 了本机器人。
    优先用 mentions 数组 + bot open_id；若无法获取 bot id，则用 content 中是否含 @_user_ 作为启发式判断。
    """
    mentions = info.get('mentions') or []
    bot_open_id = _get_bot_open_id(app_id, app_secret)
    if bot_open_id:
        for m in mentions:
            if not isinstance(m, dict):
                continue
            mid = m.get('id') or m.get('open_id')
            if mid == bot_open_id:
                return True
        return False
    # 无法获取 bot id 时：content 中含 @_user_ 表示有 @ 提及（飞书 @ 的占位格式）
    content = (info.get('content') or '') or ''
    return '@_user_' in content


def _get_sender_ids(sender: dict) -> list:
    if not isinstance(sender, dict):
        return []
    ids = []
    for key, uid_type in [('open_id', 'open_id'), ('user_id', 'user_id'), ('union_id', 'union_id'),
                          ('openId', 'open_id'), ('userId', 'user_id'), ('unionId', 'union_id')]:
        val = sender.get(key)
        if val and isinstance(val, str):
            ids.append((val, uid_type))
    return ids


def _convert_markdown_for_feishu(content: str) -> str:
    """
    将 markdown 转为飞书支持的格式。
    飞书 lark_md 不支持 > 引用语法，工具调用结果使用的 > 块需转为 - 列表。
    仅转换行首单个 >（避免误伤代码块中的 >>> 等）。
    参考：https://open.feishu.cn/document/feishu-cards/card-json-v2-components/content-components/rich-text
    """
    if not content:
        return content
    lines = content.split('\n')
    result = []
    for line in lines:
        stripped = line.lstrip()
        # 仅转换 "> " 或 ">xxx"，不转换 ">>" ">>>"（代码块中的 Python 提示符等）
        if stripped.startswith('>') and not stripped.startswith('>>'):
            indent = line[: len(line) - len(stripped)]
            rest = stripped[1:].lstrip()  # 去掉首个 >
            result.append(indent + ('- ' + rest if rest else '-'))
        else:
            result.append(line)
    return '\n'.join(result)


def _reply_message(app_id: str, app_secret: str, message_id: str, content: str) -> bool:
    """
    回复飞书消息，使用 interactive 类型支持 Markdown 渲染
    content 为 Markdown 文本，会包裹在 elements[].tag=markdown 结构中
    工具调用等 > 引用会先转为飞书支持的 - 列表格式
    注意：回复会引用原消息，私聊时建议用 _send_message 避免引用
    """
    token = _get_token(app_id, app_secret)
    if not token:
        return False
    content = _convert_markdown_for_feishu(content or '')
    url = f'{FEISHU_API_BASE}/im/v1/messages/{message_id}/reply'
    headers = {'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'}
    # interactive 类型 + markdown 组件，飞书支持加粗、列表、代码块等
    card_content = {
        'elements': [{'tag': 'markdown', 'content': content}]
    }
    payload = {
        'msg_type': 'interactive',
        'content': json.dumps(card_content, ensure_ascii=False),
    }
    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=10)
        data = resp.json()
        if resp.status_code != 200 or data.get('code') != 0:
            logger.warning(f'飞书回复消息失败: status={resp.status_code} code={data.get("code")} msg={data.get("msg")}')
            return False
        return True
    except Exception as e:
        logger.warning(f'飞书回复消息失败: {e}')
        return False


def _send_message(app_id: str, app_secret: str, receive_id: str, content: str) -> bool:
    """
    向用户发送消息（不引用任何消息），私聊时使用此接口避免引用用户消息
    使用 interactive 类型支持 Markdown 渲染，与 _reply_message 格式一致
    """
    token = _get_token(app_id, app_secret)
    if not token:
        return False
    content = _convert_markdown_for_feishu(content or '')
    url = f'{FEISHU_API_BASE}/im/v1/messages'
    params = {'receive_id_type': 'open_id'}
    headers = {'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'}
    card_content = {
        'elements': [{'tag': 'markdown', 'content': content}]
    }
    payload = {
        'receive_id': receive_id,
        'msg_type': 'interactive',
        'content': json.dumps(card_content, ensure_ascii=False),
    }
    try:
        resp = requests.post(url, params=params, headers=headers, json=payload, timeout=10)
        data = resp.json()
        if resp.status_code != 200 or data.get('code') != 0:
            logger.warning(f'飞书发送消息失败: status={resp.status_code} code={data.get("code")} msg={data.get("msg")} receive_id={receive_id}')
            return False
        return True
    except Exception as e:
        logger.warning(f'飞书发送消息失败: {e}')
        return False


def _extract_message_from_event(data: Any) -> Optional[Dict[str, Any]]:
    try:
        ev = None
        try:
            import lark_oapi as lark
            if hasattr(lark, 'JSON') and hasattr(lark.JSON, 'marshal'):
                raw = lark.JSON.marshal(data)
                ev = json.loads(raw) if isinstance(raw, str) else raw
                ev = ev.get('event', ev) if isinstance(ev, dict) else ev
        except Exception:
            pass
        if not ev and hasattr(data, 'event'):
            ev = data.event
        if not ev and isinstance(data, dict):
            ev = data.get('event', data)
        if not ev:
            return None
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
        chat_id = msg.get('chat_id') or ev.get('chat_id')
        chat_type = (msg.get('chat_type') or ev.get('chat_type') or 'p2p').lower()
        # create_time: 消息发送时间，毫秒；用于过滤连接就绪前的历史消息
        create_time_raw = msg.get('create_time') or ev.get('create_time')
        create_time_sec = None
        if create_time_raw is not None:
            try:
                ms = int(str(create_time_raw).strip())
                create_time_sec = ms / 1000.0
            except (ValueError, TypeError):
                pass
        content_raw = msg.get('content', '')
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
        # mentions: 被 @ 的用户/机器人列表，群聊中 @ 机器人时会有
        mentions = msg.get('mentions') or ev.get('mentions') or []
        if not isinstance(mentions, list):
            mentions = []
        return {
            'message_id': msg_id,
            'content': text,
            'sender': sender_id,
            'chat_id': chat_id,
            'chat_type': chat_type,
            'mentions': mentions,
            'create_time': create_time_sec,
        }
    except Exception as e:
        logger.warning(f'解析飞书事件失败: {e}')
        return None


def _save_chat_tool_user(tool_id: int, platform_user_id: str, platform_user_name: Optional[str], platform: str):
    """在子进程中保存用户到数据库（使用北京时间）"""
    try:
        from app import create_app
        from app.models.chat_tool import ChatTool
        from app.models.chat_tool_user import ChatToolUser
        from app.models.base import db
        from utils.datetime_utils import now_beijing
        app = create_app()
        with app.app_context():
            tool = ChatTool.query.get(tool_id)
            if not tool:
                return
            user = ChatToolUser.query.filter_by(chat_tool_id=tool_id, platform_user_id=platform_user_id).first()
            now = now_beijing()
            if user:
                if platform_user_name is not None:
                    user.platform_user_name = platform_user_name or None
                user.last_message_at = now
            else:
                user = ChatToolUser(
                    chat_tool_id=tool_id,
                    platform_user_id=platform_user_id,
                    platform_user_name=platform_user_name,
                    platform=platform,
                    can_notify=False,
                    last_message_at=now,
                )
                db.session.add(user)
            db.session.commit()
    except Exception as e:
        logger.exception(f'保存聊天工具用户失败 tool_id=%s: {e}', tool_id)


def _run_production_worker(tool_id: int, app_id: str, app_secret: str, sessions_proxy: Any, ready_proxy: Any) -> None:
    """生产模式：持久连接，收到消息时保存用户；测试会话回复「测试成功」，否则发送 AI 并回复"""
    try:
        import lark_oapi as lark
    except ImportError:
        logger.error('请安装 lark-oapi: pip install lark-oapi>=1.4.0')
        return
    app_id = app_id.strip()
    app_secret = app_secret.strip()

    def handle_message(data: Any) -> None:
        # 诊断：收到任何回调都会打日志，若无此日志说明连接未收到事件（可能被其他实例抢占）
        logger.info('[聊天工具] 飞书事件回调 tool_id=%s', tool_id)
        info = _extract_message_from_event(data)
        if not info:
            logger.warning('[聊天工具] 飞书消息解析失败 tool_id=%s', tool_id)
            return
        # 忽略连接就绪前发送的历史消息（飞书可能在连接建立时推送积压消息）
        ready_at = ready_proxy.get(tool_id) or 0
        msg_create_time = info.get('create_time')
        if ready_at and msg_create_time is not None and msg_create_time < ready_at - 1:
            logger.info(
                '[聊天工具] 忽略连接就绪前的历史消息 tool_id=%s message_id=%s',
                tool_id, info.get('message_id')
            )
            return
        msg_id = info.get('message_id')
        text = info.get('content', '')
        sender = dict(info.get('sender', {}))
        logger.info(
            '[聊天工具] 收到飞书消息 tool_id=%s message_id=%s sender=%s content=%s',
            tool_id, msg_id, sender, (text[:100] + '...' if len(text) > 100 else text) if text else '(空)'
        )
        # 群聊仅处理 @ 机器人的消息，私聊处理全部
        chat_type = info.get('chat_type') or 'p2p'
        is_group = chat_type in ('group', 'topic_group')
        if is_group and not _is_bot_mentioned_in_group(info, app_id, app_secret):
            logger.info('[聊天工具] 跳过群聊非 @ 消息（需 @ 机器人）tool_id=%s message_id=%s', tool_id, msg_id)
            return
        platform_user_name = None
        for uid, uid_type in _get_sender_ids(sender):
            platform_user_name = _get_user_info(app_id, app_secret, uid, uid_type)
            if platform_user_name:
                sender['name'] = platform_user_name
                break
        if not platform_user_name:
            logger.info('[聊天工具] 未获取到用户名称 sender=%s (可能缺少通讯录权限)', sender)
        open_id = sender.get('open_id') or sender.get('openId') or sender.get('user_id') or sender.get('userId')
        if open_id:
            _save_chat_tool_user(tool_id, open_id, platform_user_name, 'feishu')
        # 检查是否为测试会话（测试会话仅回复「测试成功」，不发送 AI）
        test_session_id = None
        for sid, s in list(sessions_proxy.items()):
            if isinstance(s, dict) and s.get('tool_id') == tool_id and s.get('status') == 'waiting':
                test_session_id = sid
                break
        if test_session_id:
            s = dict(sessions_proxy.get(test_session_id, {}))
            s['status'] = 'received'
            s['received_message'] = {'message_id': msg_id, 'content': text, 'sender': sender}
            s['received_at'] = time.time()
            sessions_proxy[test_session_id] = s
            # 私聊不引用用户消息，群聊用回复
            if not is_group and open_id:
                ok = _send_message(app_id, app_secret, open_id, '测试成功')
            else:
                ok = _reply_message(app_id, app_secret, msg_id, '测试成功')
            s = dict(sessions_proxy.get(test_session_id, {}))
            s['status'] = 'replied' if ok else 'reply_failed'
            s['reply_success'] = ok
            if not ok:
                s['error'] = '回复消息失败'
            sessions_proxy[test_session_id] = s
            logger.info('[聊天工具] 飞书测试回复 %s message_id=%s', '成功' if ok else '失败', msg_id)
        else:
            # 生产模式：先回复「AI正在思考中」避免用户感觉消息未发出，再异步处理 AI 并回复
            chat_id = info.get('chat_id')
            chat_type = info.get('chat_type') or 'p2p'
            is_group = chat_type in ('group', 'topic_group')
            chat_key = chat_id if (is_group and chat_id) else (open_id or '')
            if open_id or (is_group and chat_id):
                if not is_group and open_id:
                    _send_message(app_id, app_secret, open_id, 'AI正在思考中，请稍候~')
                else:
                    _reply_message(app_id, app_secret, msg_id, 'AI正在思考中，请稍候~')
                message_content = _strip_at_mentions(text or '') if is_group else (text or '')
                def _do_process_with_lock():
                    lock = _get_chat_lock(tool_id, chat_key)
                    with lock:
                        from services.chat_tool_service import process_message_and_reply
                        success, reply_content, err = process_message_and_reply(
                            tool_id=tool_id,
                            platform_user_id=open_id or '',
                            platform_user_name=platform_user_name,
                            message_content=message_content,
                            platform_message_id=msg_id,
                            chat_type=chat_type,
                            platform_chat_id=chat_id,
                        )
                        if success and reply_content:
                            if not is_group and open_id:
                                ok = _send_message(app_id, app_secret, open_id, reply_content)
                            else:
                                ok = _reply_message(app_id, app_secret, msg_id, reply_content)
                            logger.info('[聊天工具] 飞书 AI 回复 %s message_id=%s', '成功' if ok else '失败', msg_id)
                        elif err == '消息已处理过':
                            pass
                        elif err:
                            err_msg = err or 'AI 处理失败'
                            if not is_group and open_id:
                                _send_message(app_id, app_secret, open_id, f'抱歉，处理失败：{err_msg}')
                            else:
                                _reply_message(app_id, app_secret, msg_id, f'抱歉，处理失败：{err_msg}')
                            logger.warning('[聊天工具] 飞书 AI 处理失败: %s', err_msg)

                threading.Thread(target=_do_process_with_lock, daemon=True).start()

    try:
        handler = lark.EventDispatcherHandler.builder('', '').register_p2_im_message_receive_v1(handle_message).build()
        cli = lark.ws.Client(app_id, app_secret, event_handler=handler, log_level=lark.LogLevel.WARNING)
        # 子进程：WebSocket 客户端已就绪，即将连接飞书；记录就绪时间供过滤历史消息
        ready_at = time.time()
        ready_proxy[tool_id] = ready_at
        logger.info('[聊天工具] 飞书生产接收器已启动 tool_id=%s（连接就绪，可接收消息）', tool_id)
        cli.start()
    except Exception as e:
        logger.exception(f'飞书生产接收器异常 tool_id={tool_id}: {e}')


def _run_test_only_worker(session_id: str, tool_id: int, app_id: str, app_secret: str, sessions_proxy: Any) -> None:
    """仅测试模式：工具未启用时独立进程，收到消息时保存用户并更新测试会话"""
    try:
        import lark_oapi as lark
    except ImportError:
        sessions_proxy[session_id] = dict(sessions_proxy.get(session_id, {}), **{
            'status': 'error', 'error': '请安装 lark-oapi: pip install lark-oapi>=1.4.0',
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
            logger.warning('[聊天工具] 飞书消息解析失败 session=%s', session_id[:8])
            return
        # 忽略连接就绪前发送的历史消息
        msg_create_time = info.get('create_time')
        if ready_at and msg_create_time is not None and msg_create_time < ready_at - 1:
            logger.info(
                '[聊天工具] 忽略连接就绪前的历史消息(测试) session=%s message_id=%s',
                session_id[:8], info.get('message_id')
            )
            return
        msg_id = info.get('message_id')
        text = info.get('content', '')
        sender = dict(info.get('sender', {}))
        logger.info(
            '[聊天工具] 收到飞书消息(测试) session=%s message_id=%s sender=%s content=%s',
            session_id[:8], msg_id, sender, (text[:100] + '...' if len(text) > 100 else text) if text else '(空)'
        )
        chat_type = info.get('chat_type') or 'p2p'
        is_group = chat_type in ('group', 'topic_group')
        if is_group and not _is_bot_mentioned_in_group(info, app_id, app_secret):
            logger.info('[聊天工具] 跳过群聊非 @ 消息(测试)（需 @ 机器人）session=%s', session_id[:8])
            return
        open_id = sender.get('open_id') or sender.get('openId') or sender.get('user_id') or sender.get('userId')
        for uid, uid_type in _get_sender_ids(sender):
            user_name = _get_user_info(app_id, app_secret, uid, uid_type)
            if user_name:
                sender['name'] = user_name
                break
        if not sender.get('name'):
            logger.info('[聊天工具] 未获取到用户名称(测试) sender=%s (可能缺少通讯录权限)', sender)
        platform_user_name = sender.get('name')
        if open_id:
            _save_chat_tool_user(tool_id, open_id, platform_user_name, 'feishu')
        s = dict(sessions_proxy.get(session_id, {}))
        s['status'] = 'received'
        s['received_message'] = {'message_id': msg_id, 'content': text, 'sender': sender}
        s['received_at'] = time.time()
        sessions_proxy[session_id] = s
        # 私聊不引用用户消息，群聊用回复
        if not is_group and open_id:
            ok = _send_message(app_id, app_secret, open_id, '测试成功')
        else:
            ok = _reply_message(app_id, app_secret, msg_id, '测试成功')
        s = dict(sessions_proxy.get(session_id, {}))
        s['status'] = 'replied' if ok else 'reply_failed'
        s['reply_success'] = ok
        if not ok:
            s['error'] = '回复消息失败'
        sessions_proxy[session_id] = s
        logger.info('[聊天工具] 飞书测试回复 %s message_id=%s', '成功' if ok else '失败', msg_id)

    ready_at = 0.0  # 连接就绪时间，用于过滤历史消息
    try:
        handler = lark.EventDispatcherHandler.builder('', '').register_p2_im_message_receive_v1(handle_message).build()
        cli = lark.ws.Client(app_id, app_secret, event_handler=handler, log_level=lark.LogLevel.WARNING)
        s = dict(sessions_proxy.get(session_id, {}))
        s['status'] = 'waiting'
        sessions_proxy[session_id] = s
        ready_at = time.time()
        cli.start()
    except Exception as e:
        logger.exception(f'飞书测试进程异常: {e}')
        s = dict(sessions_proxy.get(session_id, {}))
        s['status'] = 'error'
        s['error'] = str(e)
        sessions_proxy[session_id] = s


def sync_production_receivers() -> None:
    """同步生产接收器：为已启用的飞书工具启动连接，为已禁用的停止；打印企业微信回调就绪状态"""
    from app import create_app
    from app.models.chat_tool import ChatTool
    app = create_app()
    with app.app_context():
        enabled = {
            t.id: ((t.config or {}).get('app_id', '').strip(), (t.config or {}).get('app_secret', '').strip())
            for t in ChatTool.query.filter_by(platform='feishu', is_active=True).all()
            if (t.config or {}).get('app_id') and (t.config or {}).get('app_secret')
        }
        # 企业微信为回调模式，无需启动进程，仅打印已启用工具状态
        for t in ChatTool.query.filter_by(platform='wecom', is_active=True).all():
            logger.info('[聊天工具] 企业微信回调已就绪 tool_id=%s', t.id)
    to_stop = set(_production_processes.keys()) - set(enabled.keys())
    to_start = {k: v for k, v in enabled.items() if k not in _production_processes}
    ready_proxy = _get_production_ready()
    for tid in to_stop:
        p = _production_processes.pop(tid, None)
        ready_proxy.pop(tid, None)
        if p and p.is_alive():
            try:
                p.terminate()
                p.join(timeout=3)
                if p.is_alive():
                    p.kill()
            except Exception as e:
                logger.warning(f'停止飞书接收器 tool_id={tid}: {e}')
        logger.info('[聊天工具] 飞书接收器已停止 tool_id=%s', tid)
    sessions = _get_sessions()
    for tid, creds in to_start.items():
        app_id, app_secret = creds
        if not app_id or not app_secret:
            continue
        p = multiprocessing.Process(
            target=_run_production_worker,
            args=(tid, app_id, app_secret, sessions, ready_proxy),
            daemon=True,
        )
        p.start()
        _production_processes[tid] = p
        # 主进程：子进程已 spawn；子进程需 20-60 秒完成初始化，出现「飞书生产接收器已启动」后才可接收消息
        logger.info('[聊天工具] 飞书接收器已启动 tool_id=%s', tid)


def start_test(tool_id: int, app_id: str, app_secret: str) -> Dict[str, Any]:
    """
    开始飞书测试。
    若该工具的生产接收器已运行，则注册测试会话复用连接；否则启动独立测试进程。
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
        'tool_id': tool_id,
        'app_id': app_id.strip(),
        'app_secret': app_secret.strip(),
        'received_message': None,
        'error': None,
        'reply_success': None,
        'created_at': time.time(),
    }
    if tool_id in _production_processes and _production_processes[tool_id].is_alive():
        sessions[session_id]['status'] = 'waiting'
        logger.info('[聊天工具] 飞书测试会话已注册(复用生产连接) session=%s tool_id=%s', session_id[:8], tool_id)
        return {'success': True, 'session_id': session_id}
    p = multiprocessing.Process(
        target=_run_test_only_worker,
        args=(session_id, tool_id, app_id, app_secret, sessions),
        daemon=True,
    )
    p.start()
    _test_processes[session_id] = p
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


def get_test_status(session_id: str) -> Optional[Dict[str, Any]]:
    sessions = _get_sessions()
    s = sessions.get(session_id)
    if not s:
        return None
    if time.time() - s.get('created_at', 0) > SESSION_TTL:
        sessions.pop(session_id, None)
        _test_processes.pop(session_id, None)
        return None
    return {
        'status': s.get('status'),
        'received_message': s.get('received_message'),
        'error': s.get('error'),
        'reply_success': s.get('reply_success'),
    }


def stop_test(session_id: str) -> None:
    sessions = _get_sessions()
    sessions.pop(session_id, None)
    p = _test_processes.pop(session_id, None)
    if p and p.is_alive():
        try:
            p.terminate()
            p.join(timeout=3)
            if p.is_alive():
                p.kill()
        except Exception as e:
            logger.warning(f'终止飞书测试进程失败: {e}')
