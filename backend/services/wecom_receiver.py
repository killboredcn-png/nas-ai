"""
企业微信消息接收处理
解析回调消息，调用 AI 处理并主动发送回复（因被动回复需 5 秒内响应，AI 可能超时）
支持 HTTP 代理，用于 NAS 内网部署时通过云服务器转发请求，满足企业微信 IP 白名单要求
text 类型不支持 Markdown 渲染，需将 Markdown 转为纯文本
"""
import os
import re
import threading
from typing import Optional, Dict

import requests

from utils.logger import logger

WECOM_API_BASE = 'https://qyapi.weixin.qq.com'


def _markdown_to_plain_text(content: str) -> str:
    """
    将 Markdown 转为纯文本，供企业微信 text 消息使用。
    企业微信 text 类型会原样显示，不支持 Markdown 渲染。
    尽量用 emoji/符号替代 markdown 语法，提升可读性。
    """
    if not content or not isinstance(content, str):
        return content or ''
    s = content
    # 代码块 ```lang\n...\n``` 或 ```\n...\n``` -> 保留内容
    s = re.sub(r'```\w*\n(.*?)```', r'\1', s, flags=re.DOTALL)
    # 行内代码 `code` -> code
    s = re.sub(r'`([^`]+)`', r'\1', s)
    # 链接 [text](url) -> text (url)
    s = re.sub(r'\[([^\]]+)\]\(([^)]+)\)', r'\1 (\2)', s)
    # 图片 ![alt](url) -> alt
    s = re.sub(r'!\[([^\]]*)\]\([^)]+\)', r'\1', s)
    # 加粗 **text** 或 __text__
    s = re.sub(r'\*\*([^*]+)\*\*', r'\1', s)
    s = re.sub(r'__([^_]+)__', r'\1', s)
    # 斜体 *text* 或 _text_（避免误伤单词中的下划线）
    s = re.sub(r'\*([^*]+)\*', r'\1', s)
    s = re.sub(r'(?<!\w)_([^_]+)_(?!\w)', r'\1', s)
    # 删除线 ~~text~~ -> text
    s = re.sub(r'~~([^~]+)~~', r'\1', s)
    # 标题 # ## ### -> 用 emoji 替代
    s = re.sub(r'^#\s+', '📌 ', s, flags=re.MULTILINE)
    s = re.sub(r'^#{2}\s+', '🔹 ', s, flags=re.MULTILINE)
    s = re.sub(r'^#{3,6}\s+', '▪️ ', s, flags=re.MULTILINE)
    # 引用 > -> 💬
    s = re.sub(r'^>\s*', '💬 ', s, flags=re.MULTILINE)
    # 复选框 - [ ] -> ☐，- [x] 或 - [X] -> ☑（先于普通列表处理）
    s = re.sub(r'^(\s*)[-*]\s+\[ \]\s+', r'\1☐ ', s, flags=re.MULTILINE)
    s = re.sub(r'^(\s*)[-*]\s+\[[xX]\]\s+', r'\1☑ ', s, flags=re.MULTILINE)
    # 无序列表 - 或 * 开头 -> •
    s = re.sub(r'^(\s*)[-*]\s+', r'\1• ', s, flags=re.MULTILINE)
    # 表格分隔符 |...| -> 简化，用空格分隔
    lines = s.split('\n')
    result = []
    for line in lines:
        if '|' in line and line.strip().startswith('|'):
            cells = [c.strip() for c in line.split('|') if c.strip() and not re.match(r'^[-:]+$', c.strip())]
            if cells:
                result.append('  '.join(cells))
            continue
        result.append(line)
    s = '\n'.join(result)
    # 删除 HTML 标签
    s = re.sub(r'<[^>]+>', '', s)
    # 水平线 --- 或 *** -> 省略或换行
    s = re.sub(r'^[-*_]{3,}\s*$', '', s, flags=re.MULTILINE)
    # 多余空行合并
    s = re.sub(r'\n{3,}', '\n\n', s)
    return s.strip()

# 用户名称缓存，避免重复调用通讯录 API
_wecom_user_name_cache: Dict[str, Optional[str]] = {}


def _get_proxies(proxy_url: Optional[str] = None) -> Optional[Dict[str, str]]:
    """
    获取请求代理配置。优先使用配置的 proxy_url，其次环境变量 WECOM_HTTP_PROXY。
    用于 NAS+FRP 场景：请求经云服务器转发，使出口 IP 为白名单内 IP。
    """
    url = (proxy_url or '').strip() or os.environ.get('WECOM_HTTP_PROXY', '').strip()
    if not url:
        return None
    if not url.startswith(('http://', 'https://', 'socks5://')):
        url = 'http://' + url
    return {'http': url, 'https': url}


def _get_access_token(corpid: str, corpsecret: str, proxy_url: Optional[str] = None) -> Optional[str]:
    """获取企业微信 access_token"""
    if not corpid or not corpsecret:
        return None
    url = f'{WECOM_API_BASE}/cgi-bin/gettoken'
    proxies = _get_proxies(proxy_url)
    try:
        resp = requests.get(
            url,
            params={'corpid': corpid, 'corpsecret': corpsecret},
            proxies=proxies,
            timeout=15,
        )
        data = resp.json()
        if data.get('errcode') == 0:
            return data.get('access_token')
        logger.warning('[企业微信] 获取 token 失败: %s', data.get('errmsg', ''))
    except Exception as e:
        logger.warning('[企业微信] 获取 token 异常: %s', e)
    return None


def _send_text_message(
    access_token: str,
    agent_id: str,
    user_id: str,
    content: str,
    proxy_url: Optional[str] = None,
) -> bool:
    """发送文本消息给指定用户"""
    url = f'{WECOM_API_BASE}/cgi-bin/message/send'
    payload = {
        'touser': user_id,
        'msgtype': 'text',
        'agentid': int(agent_id) if agent_id.isdigit() else agent_id,
        'text': {'content': content[:2048]},  # 企业微信文本限制 2048 字节
    }
    proxies = _get_proxies(proxy_url)
    try:
        resp = requests.post(
            url,
            params={'access_token': access_token},
            json=payload,
            proxies=proxies,
            timeout=15,
        )
        data = resp.json()
        if data.get('errcode') == 0:
            return True
        logger.warning('[企业微信] 发送消息失败: %s', data.get('errmsg', ''))
    except Exception as e:
        logger.warning('[企业微信] 发送消息异常: %s', e)
    return False


def _get_wecom_user_info(
    corpid: str,
    corpsecret: str,
    userid: str,
    proxy_url: Optional[str] = None,
) -> Optional[str]:
    """
    根据 userid 获取成员姓名，与飞书类似。
    使用「读取成员」API，需应用可见范围内包含该成员。
    结果会缓存。
    """
    if not userid:
        return None
    cache_key = f'{corpid}:{userid}'
    if cache_key in _wecom_user_name_cache:
        return _wecom_user_name_cache[cache_key]
    token = _get_access_token(corpid, corpsecret, proxy_url)
    if not token:
        _wecom_user_name_cache[cache_key] = None
        return None
    url = f'{WECOM_API_BASE}/cgi-bin/user/get'
    proxies = _get_proxies(proxy_url)
    try:
        resp = requests.get(
            url,
            params={'access_token': token, 'userid': userid},
            proxies=proxies,
            timeout=10,
        )
        data = resp.json()
        if data.get('errcode') == 0:
            name = data.get('name')
            _wecom_user_name_cache[cache_key] = name
            return name
        if data.get('errcode') not in (60011, 60003):  # 非权限/可见范围问题时不刷屏
            logger.warning('[企业微信] 获取用户信息失败: %s', data.get('errmsg', ''))
    except Exception as e:
        logger.debug('[企业微信] 获取用户信息异常: %s', e)
    _wecom_user_name_cache[cache_key] = None
    return None


def _extract_xml_tag(xml: str, tag: str) -> Optional[str]:
    """从 XML 中提取 CDATA 内容"""
    m = re.search(rf'<{tag}><!\[CDATA\[(.*?)\]\]></{tag}>', xml, re.DOTALL)
    return m.group(1).strip() if m else None


def handle_wecom_message(tool_id: int, plain_xml: str) -> None:
    """
    处理企业微信回调消息（异步执行，避免阻塞响应）
    解析 XML，提取文本消息，调用 AI，并主动发送回复
    """
    def _do_handle():
        try:
            from app import create_app
            from app.models.chat_tool import ChatTool
            from app.models.chat_tool_user import ChatToolUser
            from utils.datetime_utils import now_beijing
            from services.chat_tool_service import process_message_and_reply

            app = create_app()
            with app.app_context():
                tool = ChatTool.query.get(tool_id)
                if not tool or tool.platform != 'wecom':
                    return
                config = tool.config or {}

                msg_type = _extract_xml_tag(plain_xml, 'MsgType')
                if msg_type == 'event':
                    # 事件类型暂不处理
                    return

                if msg_type != 'text':
                    # 仅处理文本消息
                    return

                from_user = _extract_xml_tag(plain_xml, 'FromUserName')
                content = _extract_xml_tag(plain_xml, 'Content')
                msg_id = _extract_xml_tag(plain_xml, 'MsgId')

                if not from_user or not content:
                    return

                # 获取用户名（与飞书类似，调用通讯录 API）
                proxy_url = (config.get('proxy_url') or '').strip()
                corpid = (config.get('corpid') or '').strip()
                corpsecret = (config.get('corpsecret') or '').strip()
                platform_user_name = _get_wecom_user_info(corpid, corpsecret, from_user, proxy_url)

                # 保存/更新用户
                user = ChatToolUser.query.filter_by(
                    chat_tool_id=tool_id,
                    platform_user_id=from_user,
                ).first()
                if not user:
                    user = ChatToolUser(
                        chat_tool_id=tool_id,
                        platform_user_id=from_user,
                        platform_user_name=platform_user_name,
                        platform='wecom',
                        can_notify=False,
                        last_message_at=now_beijing(),
                    )
                    from app.models.base import db
                    db.session.add(user)
                    db.session.commit()
                elif platform_user_name is not None and user.platform_user_name != platform_user_name:
                    user.platform_user_name = platform_user_name
                    from app.models.base import db
                    db.session.commit()

                # 先回复「AI正在思考中」避免用户感觉消息未发出
                agent_id = (config.get('agent_id') or '').strip()
                if corpid and corpsecret and agent_id:
                    token = _get_access_token(corpid, corpsecret, proxy_url)
                    if token:
                        _send_text_message(token, agent_id, from_user, 'AI正在思考中，请稍候~', proxy_url)

                # 调用 AI 处理
                user_name = platform_user_name or (user.platform_user_name if user else None)
                success, reply_content, err = process_message_and_reply(
                    tool_id=tool_id,
                    platform_user_id=from_user,
                    platform_user_name=user_name,
                    message_content=content,
                    platform_message_id=msg_id,
                    chat_type='p2p',
                )

                if not success or not reply_content:
                    reply_content = err or '处理失败，请稍后重试'

                # 企业微信 text 类型不支持 Markdown 渲染，转为纯文本
                reply_plain = _markdown_to_plain_text(reply_content)

                # 主动发送 AI 回复（支持代理，用于 NAS+FRP 场景满足 IP 白名单）
                if corpid and corpsecret and agent_id:
                    token = _get_access_token(corpid, corpsecret, proxy_url)
                    if token:
                        _send_text_message(token, agent_id, from_user, reply_plain, proxy_url)
                    else:
                        logger.warning('[企业微信] 无法获取 token，回复未发送')
                else:
                    logger.warning('[企业微信] 缺少 corpid/corpsecret/agent_id，回复未发送')

        except Exception as e:
            logger.exception('[企业微信] 处理消息异常: %s', e)

    # 异步执行，不阻塞回调响应
    t = threading.Thread(target=_do_handle, daemon=True)
    t.start()
