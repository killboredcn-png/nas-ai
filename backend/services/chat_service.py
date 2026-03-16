"""AI 聊天服务模块
提供高级流式聊天入口：带记忆、工具和上下文
"""
from typing import Any, Dict, List, Optional, Generator, Tuple
from datetime import datetime
import os
import time
import json
import requests

from app.models.ai_model import AIModel
from app.models.chat_session import ChatSession
from app.models.chat_message import ChatMessage
from app.models.system_context import SystemContext
from app.models.base import db
from app.tools import get_all_tools, get_tool
from app.tools.skill_executor import (
    build_skills_tools_schema,
    execute_skill_tool,
    is_skill_tool,
    get_skill_slug_from_tool_name,
)
from utils.logger import logger
from utils.http_client import post_with_retry


# 记忆文件路径（均在 workspace/ 下，AI 可读写，不提交 git）
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
WORKSPACE_DIR = os.path.join(PROJECT_ROOT, 'workspace')
SOUL_MEMORY_PATH = os.path.join(WORKSPACE_DIR, 'soul.md')
RULES_MEMORY_PATH = os.path.join(WORKSPACE_DIR, 'rules.md')
MEMORY_LONG_TERM_PATH = os.path.join(WORKSPACE_DIR, 'MEMORY.md')
MEMORY_DAILY_DIR = os.path.join(WORKSPACE_DIR, 'memory')


def _load_soul_memory() -> str:
    """
    加载灵魂记忆文件内容
    
    Returns:
        灵魂记忆内容字符串
    """
    try:
        if os.path.exists(SOUL_MEMORY_PATH):
            with open(SOUL_MEMORY_PATH, 'r', encoding='utf-8') as f:
                return f.read().strip()
    except Exception as e:
        logger.warning(f"加载灵魂记忆文件失败：{e}")
    return ""


def _load_rules_memory() -> str:
    """
    加载规则记忆文件内容
    
    Returns:
        规则记忆内容字符串
    """
    try:
        if os.path.exists(RULES_MEMORY_PATH):
            with open(RULES_MEMORY_PATH, 'r', encoding='utf-8') as f:
                return f.read().strip()
    except Exception as e:
        logger.warning(f"加载规则记忆文件失败：{e}")
    return ""


def _load_long_term_memory() -> str:
    """
    加载长期记忆 MEMORY.md（类似 OpenClaw 的精选记忆）
    
    Returns:
        长期记忆内容字符串
    """
    try:
        if os.path.exists(MEMORY_LONG_TERM_PATH):
            with open(MEMORY_LONG_TERM_PATH, 'r', encoding='utf-8') as f:
                return f.read().strip()
    except Exception as e:
        logger.warning(f"加载长期记忆失败：{e}")
    return ""


def _load_recent_daily_memories() -> str:
    """
    加载近期每日记忆（今天和昨天的 memory/YYYY-MM-DD.md）
    
    Returns:
        近期每日记忆内容字符串
    """
    try:
        if not os.path.isdir(MEMORY_DAILY_DIR):
            return ""
        from datetime import timedelta
        now = datetime.now()
        today = now.strftime('%Y-%m-%d')
        yesterday = (now - timedelta(days=1)).strftime('%Y-%m-%d')
        parts = []
        for date_str in [yesterday, today]:
            path = os.path.join(MEMORY_DAILY_DIR, f'{date_str}.md')
            if os.path.exists(path):
                with open(path, 'r', encoding='utf-8') as f:
                    content = f.read().strip()
                    if content:
                        parts.append(f"### {date_str}\n{content}")
        if parts:
            return "\n\n".join(parts)
    except Exception as e:
        logger.warning(f"加载每日记忆失败：{e}")
    return ""


def _get_current_time_str() -> str:
    """获取当前北京时间字符串"""
    try:
        from pytz import timezone
        beijing_tz = timezone('Asia/Shanghai')
        now = datetime.now(beijing_tz)
        return now.strftime('%Y-%m-%d %H:%M:%S')
    except Exception:
        from utils.datetime_utils import now_beijing
        return now_beijing().strftime('%Y-%m-%d %H:%M:%S')


def _get_system_context() -> str:
    """
    获取系统上下文信息，从数据库读取
    
    Returns:
        系统上下文描述
    """
    try:
        # 从数据库获取所有活跃的系统上下文
        contexts = SystemContext.query.filter_by(is_active=True).all()
        if not contexts:
            return "## 系统上下文\n\n### 运行环境\n- 应用名称：NAS AI\n- 运行位置：NAS 设备\n- 主要功能：帮助用户管理和使用 NAS 设备"
        
        # 构建系统上下文内容
        context_str = "## 系统上下文\n\n### 运行环境\n- 应用名称：NAS AI\n- 运行位置：NAS 设备\n- 主要功能：帮助用户管理和使用 NAS 设备\n\n### 系统配置\n"
        
        for ctx in contexts:
            context_str += f"- {ctx.name}：{ctx.value}\n"
        
        return context_str
    except Exception as e:
        logger.error(f"获取系统上下文失败：{e}")
        # 返回默认上下文
        return "## 系统上下文\n\n### 运行环境\n- 应用名称：NAS AI\n- 运行位置：NAS 设备\n- 主要功能：帮助用户管理和使用 NAS 设备"


def _build_tools_schema() -> List[Dict[str, Any]]:
    """
    构建技能工具 schema 列表，用于 AI 模型调用
    AI 只能看到技能，通过技能工具查询或执行下属工具
    """
    return build_skills_tools_schema()


def _execute_tool(tool_name: str, arguments: Dict[str, Any]) -> Tuple[bool, Any]:
    """
    执行工具函数
    支持技能工具（skill_xxx）和普通工具
    """
    try:
        if is_skill_tool(tool_name):
            slug = get_skill_slug_from_tool_name(tool_name)
            action = arguments.get('action', 'query')
            sub_tool = arguments.get('tool_name')
            sub_args = arguments.get('arguments') or {}
            success, result = execute_skill_tool(slug, action, sub_tool, sub_args)
            logger.info(f"技能工具执行 - 技能：{slug}, action：{action}, 成功：{success}")
            return success, result

        tools_dict = get_all_tools()
        tool_info = tools_dict.get(tool_name) if isinstance(tools_dict, dict) else None
        if not tool_info:
            logger.warning(f"未找到工具：{tool_name}")
            return False, f"工具 '{tool_name}' 不存在"
        tool_func = tool_info.get('func')
        if not tool_func:
            logger.warning(f"工具 {tool_name} 没有关联的函数")
            return False, f"工具 '{tool_name}' 不可执行"
        raw = tool_func(**arguments)
        # 工具若返回 (success, data) 元组，则直接透传，便于 result_to_string 正确解析
        if isinstance(raw, tuple) and len(raw) == 2:
            return raw[0], raw[1]
        logger.info(f"工具执行成功 - 工具：{tool_name}, 结果：{raw}")
        return True, raw
    except Exception as e:
        logger.error(f"工具执行失败 - 工具：{tool_name}, 错误：{str(e)}")
        return False, f"执行失败：{str(e)}"


SESSION_TITLE_MSG_THRESHOLD = 5
SESSION_TITLE_MAX_LEN = 10


def _maybe_update_session_title(session_id: int, model_id: int) -> None:
    """
    当会话消息数达到 5 条以上时，调用 AI 生成标题并更新。
    该请求和 AI 回复不保存到数据库，不作为历史传给 AI，不在前端渲染。
    """
    try:
        session = ChatSession.query.get(session_id)
        if not session:
            return
        count = ChatMessage.query.filter_by(session_id=session_id).count()
        # 仅在消息数刚好达到 5 条时触发一次，之后不再调用
        if count != SESSION_TITLE_MSG_THRESHOLD:
            return
        model = AIModel.query.get(model_id)
        if not model:
            return
        # 获取对话历史（排除工具调用类 content，仅用于标题生成上下文）
        msgs = ChatMessage.query.filter_by(session_id=session_id).order_by(
            ChatMessage.created_at.asc()
        ).limit(20).all()
        history_for_title = []
        for m in msgs:
            if m.role not in ('user', 'assistant'):
                continue
            c = (m.content or '').strip()
            if not c:
                continue
            if _is_tool_call_content(c):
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
        api_base = model.api_base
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
            timeout=15,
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


def _get_conversation_history(
    session_id: int,
    limit: int = 20
) -> List[Dict[str, str]]:
    """
    获取会话历史消息
    
    Args:
        session_id: 会话 ID
        limit: 获取消息数量限制
        
    Returns:
        消息列表
    """
    messages = ChatMessage.query.filter_by(
        session_id=session_id
    ).order_by(ChatMessage.created_at.desc()).limit(limit).all()
    
    messages.reverse()
    return [{'role': msg.role, 'content': msg.content} for msg in messages]


def _is_tool_call_content(content: str) -> bool:
    """判断 content 是否为工具调用消息（支持旧格式 type 和新格式 t）"""
    try:
        if not content or not isinstance(content, str) or not content.strip().startswith('{'):
            return False
        j = json.loads(content)
        return j.get('type') == 'tool_call' or j.get('t') == 'tc'
    except Exception:
        return False


def _normalize_tool_call_for_display(j: Dict) -> Dict:
    """将紧凑/旧格式转为前端展示格式：tool_name, result, error, summary(s)"""
    if j.get('t') == 'tc':
        return {
            'type': 'tool_call',
            'tool_name': j.get('n', ''),
            'result': j.get('r'),
            'error': j.get('e'),
            'prompt': j.get('q'),
            'summary': j.get('s')
        }
    return {**j, 'summary': j.get('s')}


def _tool_result_to_markdown(tool_name: str, result: Any, error: str, summary: str) -> str:
    """
    将工具执行结果转为 markdown 展示，由后端统一输出，前端直接渲染
    不输出工具名（避免与 AI 前文重复），仅输出结果块，末尾留空行与后续内容分隔
    禁止直接输出 JSON，统一使用人类可读的简要描述
    """
    MAX_LEN = 500

    def _truncate(s: str, n: int = MAX_LEN) -> str:
        if not s or len(s) <= n:
            return s or ''
        return s[:n] + '...'

    def _generic_fallback() -> str:
        """通用兜底：根据结果结构生成可读文本，绝不输出 JSON"""
        if error:
            return str(error)
        if result is None:
            return '执行中...'
        if isinstance(result, str):
            return result
        if isinstance(result, list):
            return f'共 {len(result)} 项'
        if isinstance(result, dict):
            if result.get('error'):
                return str(result['error'])
            items = result.get('data') or result.get('results') or result.get('list') or result.get('items') or []
            if isinstance(items, list):
                total = result.get('total', len(items))
                return f'共 {total} 项'
            if result.get('path'):
                return str(result['path'])
            if result.get('content'):
                return str(result['content'])[:200]
        return '已执行'

    def _looks_like_json(s: str) -> bool:
        if not s or len(s) < 20:
            return False
        t = str(s).strip()
        if not (t.startswith('[') or t.startswith('{')):
            return False
        return ':' in t or '"' in t or "'" in t

    text = summary if (summary and str(summary).strip()) else None
    if text and _looks_like_json(text):
        text = None
    if text is None:
        if isinstance(result, dict) and result.get('skill') and isinstance(result.get('tools'), list):
            tools = result['tools']
            lines = [f"技能「{result.get('skill', '')}」下共有 {len(tools)} 个工具"]
            for t in tools[:10]:
                lines.append(f"- **{t.get('name', '')}**：{t.get('description', '') or ''}")
            if len(tools) > 10:
                lines.append(f"- ... 还有 {len(tools) - 10} 个")
            text = '\n'.join(lines)
        else:
            text = _generic_fallback()

    text = _truncate(str(text))
    block = text.replace(chr(10), chr(10) + '> ')
    return f"> {block}\n\n"


def merge_messages_for_display(messages: List[Dict]) -> List[Dict]:
    """
    将同一轮 AI 回复（文本+工具+文本）合并为单条消息，便于清晰展示。
    后端直接输出 markdown 格式，前端只需渲染 markdown，不依赖前端特殊逻辑。
    """
    result = []
    i = 0
    while i < len(messages):
        msg = messages[i]
        role = msg.get('role', '')
        content = msg.get('content', '')
        if role == 'user':
            result.append(msg)
            i += 1
            continue
        if role != 'assistant':
            result.append(msg)
            i += 1
            continue
        md_parts = []
        start_i = i
        while i < len(messages) and messages[i].get('role') == 'assistant':
            m = messages[i]
            c = m.get('content') or ''
            if _is_tool_call_content(c):
                try:
                    j = json.loads(c)
                    norm = _normalize_tool_call_for_display(j)
                    md = _tool_result_to_markdown(
                        norm.get('tool_name', ''),
                        norm.get('result'),
                        norm.get('error'),
                        norm.get('summary')
                    )
                    md_parts.append(md)
                except Exception:
                    if c.strip():
                        md_parts.append(c)
            else:
                if c.strip():
                    md_parts.append(c)
            i += 1
        if not md_parts:
            continue
        first_msg = messages[start_i]
        extra = {k: v for k, v in first_msg.items() if k not in ('role', 'content')}
        merged_content = '\n\n'.join(md_parts)
        result.append({'role': 'assistant', 'content': merged_content, **extra})
    return result


def _save_message(
    session_id: int,
    model_id: int,
    role: str,
    content: str
) -> ChatMessage:
    """
    保存聊天消息到数据库
    
    Args:
        session_id: 会话 ID
        model_id: 模型 ID
        role: 角色 ('user', 'assistant', 'tool')
        content: 消息内容
        
    Returns:
        保存的消息实例
    """
    message = ChatMessage(
        session_id=session_id,
        model_id=model_id,
        role=role,
        content=content
    )
    db.session.add(message)
    db.session.commit()
    return message


def _save_tool_call_result(
    session_id: int,
    model_id: int,
    tool_name: str,
    arguments: Dict[str, Any],
    result: Any,
    success: bool
) -> None:
    """
    保存工具调用结果到聊天历史（结构化 JSON 格式）
    
    Args:
        session_id: 会话 ID
        model_id: 模型 ID
        tool_name: 工具名称
        arguments: 调用参数
        result: 执行结果
        success: 是否成功
    """
    args = arguments or {}
    content = {'t': 'tc', 'n': tool_name}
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
            content['s'] = _tool_result_to_markdown(tool_name, result, content.get('e'), '').replace('> ', '').replace('\n\n', '').strip() or '已执行'
    else:
        tool_info = get_tool(tool_name)
        if tool_info and callable(tool_info.get('result_to_string')):
            try:
                content['s'] = tool_info['result_to_string'](result, success)
            except Exception as e:
                logger.warning(f"工具 {tool_name} result_to_string 失败: {e}")
        if not content.get('s'):
            content['s'] = _tool_result_to_markdown(tool_name, result, content.get('e'), '').replace('> ', '').replace('\n\n', '').strip() or '已执行'

    _save_message(
        session_id=session_id,
        model_id=model_id,
        role='assistant',
        content=json.dumps(content, ensure_ascii=False)
    )


def _save_tool_call(
    session_id: int,
    model_id: int,
    tool_name: str,
    arguments: Dict[str, Any],
    call_id: str
) -> None:
    """
    保存工具调用记录到聊天历史（等待用户交互的工具）
    
    Args:
        session_id: 会话 ID
        model_id: 模型 ID
        tool_name: 工具名称
        arguments: 调用参数
        call_id: 工具调用 ID
    """
    content = {
        'type': 'tool_call_pending',
        'tool_name': tool_name,
        'arguments': arguments,
        'call_id': call_id,
        'status': 'pending'
    }
    
    _save_message(
        session_id=session_id,
        model_id=model_id,
        role='assistant',
        content=json.dumps(content, ensure_ascii=False)
    )


def chat_simple(
    model_id: int,
    message: str
) -> Dict[str, Any]:
    """
    简单聊天函数（非流式，不带记忆和工具）
    
    Args:
        model_id: 模型 ID
        message: 用户消息内容
        
    Returns:
        包含聊天结果的字典
    """
    try:
        model = AIModel.query.get(model_id)
        if not model:
            return {
                'success': False,
                'error': '模型不存在'
            }
        
        # 构建简单消息列表（含当前时间）
        messages = [
            {
                'role': 'system',
                'content': f"You are a helpful assistant. 当前时间（北京时间）：{_get_current_time_str()}"
            },
            {
                'role': 'user',
                'content': message
            }
        ]
        
        # 调用 AI 模型
        api_base = model.api_base
        headers = {
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {model.api_key}'
        }
        
        payload = {
            'model': model.name,
            'messages': messages,
            'max_tokens': 2048,
            'temperature': 0.7,
            'stream': False
        }
        
        logger.info(f"简单聊天请求 - 模型：{model.name}")
        
        response = post_with_retry(
            f'{api_base}/chat/completions',
            headers=headers,
            json=payload,
            timeout=60
        )
        
        if response.status_code == 200:
            result = response.json()
            ai_response = result['choices'][0]['message']['content']
            
            return {
                'success': True,
                'response': ai_response
            }
        else:
            try:
                error_data = response.json()
                error_msg = error_data.get('error', {}).get('message', '未知错误')
            except Exception:
                error_msg = f'HTTP {response.status_code}'
            
            return {
                'success': False,
                'error': error_msg
            }
            
    except requests.exceptions.Timeout:
        return {
            'success': False,
            'error': '请求超时，请重试'
        }
    except requests.exceptions.RequestException as e:
        return {
            'success': False,
            'error': f'请求失败：{str(e)}'
        }
    except Exception as e:
        logger.error(f"简单聊天发生异常 - 错误：{str(e)}", exc_info=True)
        return {
            'success': False,
            'error': f'处理失败：{str(e)}'
        }


def chat_advanced_with_history(
    model_id: int,
    message: str,
    history: List[Dict[str, str]],
    chat_mode: str = 'chat',
    max_tokens: int = 4096,
    temperature: float = 0.7,
    enable_tools: bool = True,
    enable_memory: bool = True,
    max_history_messages: int = 20,
    max_tool_iterations: int = 10,
    session_id: Optional[int] = None,
    save_model_id: Optional[int] = None,
) -> Dict[str, Any]:
    """
    带外部历史的聊天函数
    用于聊天工具等场景，历史消息由调用方提供
    当 session_id 和 save_model_id 提供时，将工具调用链保存到 ChatMessage（与前端一致）
    
    Args:
        model_id: 模型 ID
        message: 用户消息
        history: 历史消息列表 [{'role': 'user'|'assistant', 'content': '...'}, ...]
        session_id: 可选，提供时保存工具调用到 ChatMessage
        save_model_id: 可选，与 session_id 配合使用
    Returns:
        { success, response, error }
    """
    try:
        model = AIModel.query.get(model_id)
        if not model:
            return {'success': False, 'error': '模型不存在'}
        # 构建系统消息（与 chat_stream_advanced 一致）
        system_messages = []
        if enable_memory:
            soul = _load_soul_memory()
            if soul:
                system_messages.append({'role': 'system', 'content': f"# AI 灵魂记忆\n\n{soul}"})
            rules = _load_rules_memory()
            if rules:
                system_messages.append({'role': 'system', 'content': f"# AI 沟通规则\n\n{rules}"})
            long_term = _load_long_term_memory()
            daily = _load_recent_daily_memories()
            if long_term or daily:
                parts = [f"# 长期记忆\n\n{long_term}"] if long_term else []
                if daily:
                    parts.append(f"# 近期每日记录\n\n{daily}")
                if parts:
                    system_messages.append({'role': 'system', 'content': "\n\n".join(parts)})
        system_messages.append({'role': 'system', 'content': _get_system_context()})
        system_messages.append({'role': 'system', 'content': f"当前时间（北京时间）：{_get_current_time_str()}"})
        if chat_mode == 'task':
            system_messages.append({'role': 'system', 'content': "## 当前模式：任务模式\n\n你正在帮助用户执行具体任务。"})
        else:
            system_messages.append({'role': 'system', 'content': "## 当前模式：聊天模式\n\n你正在与用户进行日常对话。"})
        # 限制历史长度
        history_limited = history[-(max_history_messages * 2):] if history else []
        messages = system_messages + [{'role': m['role'], 'content': m['content']} for m in history_limited] + [{'role': 'user', 'content': message}]
        tools_schema = _build_tools_schema() if enable_tools else []
        api_base = model.api_base
        headers = {'Content-Type': 'application/json', 'Authorization': f'Bearer {model.api_key}'}
        full_response = ""
        iteration = 0
        while iteration < max_tool_iterations:
            iteration += 1
            payload = {
                'model': model.name,
                'messages': messages,
                'max_tokens': max_tokens,
                'temperature': temperature,
                'stream': False,
            }
            if tools_schema:
                payload['tools'] = tools_schema
                payload['tool_choice'] = 'auto'
            resp = post_with_retry(f'{api_base}/chat/completions', headers=headers, json=payload, timeout=120)
            if resp.status_code != 200:
                try:
                    err = resp.json().get('error', {}).get('message', '未知错误')
                except Exception:
                    err = f'HTTP {resp.status_code}'
                return {'success': False, 'error': err}
            result = resp.json()
            choice = result.get('choices', [{}])[0]
            msg = choice.get('message', {})
            content = (msg.get('content') or '').strip()
            tool_calls = msg.get('tool_calls') or []
            if content:
                full_response += content
            if not tool_calls:
                break
            # 保存工具调用前的 AI 文本（若有）
            if session_id and save_model_id and content:
                _save_message(session_id, save_model_id, 'assistant', content)
            # 添加 assistant 消息（含 tool_calls）和 tool 结果
            asst_msg = {'role': 'assistant', 'content': content or None}
            if tool_calls:
                asst_msg['tool_calls'] = tool_calls
            messages.append(asst_msg)
            for tc in tool_calls:
                fn = tc.get('function', {})
                name = fn.get('name', '')
                args_str = fn.get('arguments', '{}')
                try:
                    args = json.loads(args_str) if args_str else {}
                except json.JSONDecodeError:
                    args = {}
                success, tool_result = _execute_tool(name, args)
                if session_id and save_model_id:
                    _save_tool_call_result(
                        session_id, save_model_id, name, args, tool_result, success
                    )
                messages.append({
                    'role': 'tool',
                    'tool_call_id': tc.get('id', ''),
                    'content': json.dumps(tool_result, ensure_ascii=False)
                })
        return {'success': True, 'response': full_response.strip()}
    except Exception as e:
        logger.exception(f"chat_advanced_with_history 异常: {e}")
        return {'success': False, 'error': str(e)}


def chat_advanced(
    model_id: int,
    message: str,
    chat_mode: str = 'chat',
    session_id: Optional[int] = None,
    max_tokens: int = 4096,
    temperature: float = 0.7,
    enable_tools: bool = True,
    enable_memory: bool = True,
    max_history_messages: int = 20
) -> Dict[str, Any]:
    """
    高级聊天函数（非流式，带记忆、工具和上下文）
    
    Args:
        model_id: 模型 ID
        message: 用户消息内容
        chat_mode: 聊天模式 ('chat' - 与人聊天，'task' - 任务模式)
        session_id: 会话 ID（可选，不提供则创建新会话）
        max_tokens: 最大生成 token 数
        temperature: 温度参数
        enable_tools: 是否启用工具调用
        enable_memory: 是否启用灵魂记忆
        max_history_messages: 历史消息数量限制
        
    Returns:
        包含聊天结果的字典
    """
    try:
        # 使用流式高级聊天函数，然后收集所有结果
        full_response = ""
        tool_calls = []
        result_session_id = session_id
        message_id = None
        ai_message_id = None
        
        for chunk in chat_stream_advanced(
            model_id=model_id,
            message=message,
            chat_mode=chat_mode,
            session_id=session_id,
            max_tokens=max_tokens,
            temperature=temperature,
            enable_tools=enable_tools,
            enable_memory=enable_memory,
            max_history_messages=max_history_messages
        ):
            chunk_type = chunk.get('type')
            
            if chunk_type == 'start':
                result_session_id = chunk.get('session_id')
                message_id = chunk.get('message_id')
            elif chunk_type == 'chunk':
                full_response += chunk.get('content', '')
            elif chunk_type == 'tool_call':
                tool_calls.append(chunk)
            elif chunk_type == 'complete':
                ai_message_id = chunk.get('message_id')
            elif chunk_type == 'error':
                return {
                    'success': False,
                    'error': chunk.get('error', '未知错误')
                }
        
        return {
            'success': True,
            'session_id': result_session_id,
            'response': full_response,
            'message_id': message_id,
            'ai_message_id': ai_message_id,
            'tool_calls': tool_calls
        }
        
    except Exception as e:
        logger.error(f"高级聊天发生异常 - 错误：{str(e)}", exc_info=True)
        return {
            'success': False,
            'error': f'处理失败：{str(e)}'
        }


def chat_stream_advanced(
    model_id: int,
    message: str,
    chat_mode: str = 'chat',
    session_id: Optional[int] = None,
    max_tokens: int = 4096,
    temperature: float = 0.7,
    enable_tools: bool = True,
    enable_memory: bool = True,
    max_history_messages: int = 20,
    max_tool_iterations: int = 10
) -> Generator[Dict[str, Any], None, None]:
    """
    高级聊天函数（流式响应版本）
    
    Args:
        model_id: 模型 ID
        message: 用户消息内容
        chat_mode: 聊天模式 ('chat' - 与人聊天，'task' - 任务模式)
        session_id: 会话 ID（可选，不提供则创建新会话）
        max_tokens: 最大生成 token 数
        temperature: 温度参数
        enable_tools: 是否启用工具调用
        enable_memory: 是否启用灵魂记忆
        max_history_messages: 历史消息数量限制
        max_tool_iterations: 最大工具调用迭代次数（防止无限循环）
        
    Yields:
        流式响应数据块：
        - type: 'start' - 响应开始
        - type: 'chunk' - 响应内容块
        - type: 'complete' - 响应完成
        - type: 'tool_call' - 工具调用
        - type: 'tool_result' - 工具执行结果
        - type: 'error' - 错误
    """
    try:
        model = AIModel.query.get(model_id)
        if not model:
            yield {
                'type': 'error',
                'content': None,
                'error': '模型不存在'
            }
            return
        
        # 创建或获取会话
        chat_session: Optional[ChatSession] = None
        if not session_id:
            # 使用用户消息的前 10 个字作为初始标题
            initial_title = message[:10] if message else None
            chat_session = ChatSession(model_id=model_id, title=initial_title)
            db.session.add(chat_session)
            db.session.commit()
            session_id = chat_session.id
            logger.info(f"创建新会话 - 会话 ID：{session_id}, 初始标题：{initial_title}")
        else:
            chat_session = ChatSession.query.get(session_id)
            if not chat_session:
                yield {
                    'type': 'error',
                    'content': None,
                    'session_id': session_id,
                    'error': '会话不存在'
                }
                return
        
        # 保存用户消息
        user_msg = _save_message(
            session_id=session_id,
            model_id=model_id,
            role='user',
            content=message
        )
        logger.info(f"用户消息已保存 - 会话：{session_id}, 消息 ID: {user_msg.id}")
        
        # 构建系统消息
        system_messages = []
        
        # 1. 添加灵魂记忆
        if enable_memory:
            soul_memory = _load_soul_memory()
            if soul_memory:
                system_messages.append({
                    'role': 'system',
                    'content': f"# AI 灵魂记忆\n\n{soul_memory}"
                })
                logger.debug(f"已加载灵魂记忆，长度：{len(soul_memory)}")
        
        # 2. 添加规则记忆
        if enable_memory:
            rules_memory = _load_rules_memory()
            if rules_memory:
                system_messages.append({
                    'role': 'system',
                    'content': f"# AI 沟通规则\n\n{rules_memory}"
                })
                logger.debug(f"已加载规则记忆，长度：{len(rules_memory)}")
        
        # 2.1 添加长期记忆与近期每日记忆（类似 OpenClaw）
        if enable_memory:
            long_term = _load_long_term_memory()
            daily = _load_recent_daily_memories()
            if long_term or daily:
                parts = []
                if long_term:
                    parts.append(f"# 长期记忆\n\n{long_term}")
                if daily:
                    parts.append(f"# 近期每日记录\n\n{daily}")
                if parts:
                    system_messages.append({
                        'role': 'system',
                        'content': "\n\n".join(parts)
                    })
                    logger.debug(f"已加载长期/每日记忆")
        
        # 3. 添加系统上下文
        system_context = _get_system_context()
        system_messages.append({
            'role': 'system',
            'content': system_context
        })
        
        # 3.1 添加当前时间（北京时间），AI 无需额外调用工具
        system_messages.append({
            'role': 'system',
            'content': f"当前时间（北京时间）：{_get_current_time_str()}"
        })
        
        # 4. 根据模式添加特定指令
        if chat_mode == 'task':
            system_messages.append({
                'role': 'system',
                'content': "## 当前模式：任务模式\n\n你正在帮助用户执行具体任务。"
            })
        else:
            system_messages.append({
                'role': 'system',
                'content': "## 当前模式：聊天模式\n\n你正在与用户进行日常对话。"
            })
        
        # 5. 获取历史消息
        history_messages = _get_conversation_history(
            session_id=session_id,
            limit=max_history_messages
        )
        
        # 6. 构建工具 schema
        tools_schema = []
        if enable_tools:
            tools_schema = _build_tools_schema()
            logger.debug(f"已加载 {len(tools_schema)} 个工具")
        
        # 发送开始事件
        yield {
            'type': 'start',
            'session_id': session_id,
            'model': model.name,
            'message_id': user_msg.id
        }
        
        # 主循环：支持多轮工具调用
        current_message = message
        iteration = 0
        final_response_content = ""
        all_tool_calls = []
        executed_tool_results = []
        hit_iteration_limit = False
        
        while iteration < max_tool_iterations:
            iteration += 1
            logger.info(f"开始第 {iteration} 轮对话")
            
            # 第二轮及以后需发送 response:start(is_continuation=True)，否则前端收不到“继续响应”标记导致展示/状态错乱
            if iteration > 1:
                yield {
                    'type': 'start',
                    'session_id': session_id,
                    'model': model.name,
                    'message_id': None,
                    'is_continuation': True
                }
            
            # 构建当前消息列表
            messages = system_messages + history_messages
            
            # 添加工具 schema
            payload = {
                'model': model.name,
                'messages': messages,
                'max_tokens': max_tokens,
                'temperature': temperature,
                'stream': True,
                'stream_options': {'include_usage': True}
            }
            
            if enable_tools and tools_schema:
                payload['tools'] = tools_schema
                payload['tool_choice'] = 'auto'
            
            # 调用 AI 模型（流式）
            api_base = model.api_base
            headers = {
                'Content-Type': 'application/json',
                'Authorization': f'Bearer {model.api_key}'
            }
            
            logger.info(f"AI 请求 - 模型：{model.name}, 会话：{session_id}, 轮次：{iteration}")
            
            response = post_with_retry(
                f'{api_base}/chat/completions',
                headers=headers,
                json=payload,
                timeout=120,
                stream=True
            )
            
            if response.status_code != 200:
                try:
                    error_data = response.json()
                    error_msg = error_data.get('error', {}).get('message', '未知错误')
                except Exception:
                    error_msg = f'HTTP {response.status_code}'
                
                yield {
                    'type': 'error',
                    'content': None,
                    'session_id': session_id,
                    'error': error_msg
                }
                return
            
            # 处理流式响应
            full_response = ""
            tool_calls = []
            chunk_count = 0
            emitted_tool_call_ids = set()  # 已 yield 的 tool_call，避免重复
            
            for line in response.iter_lines():
                if line:
                    line = line.decode('utf-8')
                    
                    if not line.startswith('data: '):
                        continue
                    
                    data_str = line[6:]
                    
                    if data_str.strip() == '[DONE]':
                        break
                    
                    try:
                        chunk = json.loads(data_str)
                        
                        if 'usage' in chunk and chunk['usage']:
                            continue
                        
                        choices = chunk.get('choices', [])
                        if not choices:
                            continue
                        
                        delta = choices[0].get('delta', {})
                        
                        # 检测工具调用 - 流式累积 tool_calls
                        if 'tool_calls' in delta and delta['tool_calls']:
                            for tc in delta['tool_calls']:
                                index = tc.get('index')
                                if index is not None:
                                    if len(tool_calls) <= index:
                                        tool_calls.append({
                                            'id': '',
                                            'type': 'function',
                                            'function': {
                                                'name': '',
                                                'arguments': ''
                                            }
                                        })
                                    
                                    if 'id' in tc and tc['id']:
                                        tool_calls[index]['id'] = tc['id']
                                    if 'type' in tc and tc['type']:
                                        tool_calls[index]['type'] = tc['type']
                                    if 'function' in tc:
                                        if 'name' in tc['function'] and tc['function']['name']:
                                            tool_calls[index]['function']['name'] = tc['function']['name']
                                        if 'arguments' in tc['function'] and tc['function']['arguments']:
                                            tool_calls[index]['function']['arguments'] += tc['function']['arguments']
                                    
                                    # 必须等 arguments 解析成功后再 yield
                                    # （流式响应中 arguments 分多个 chunk 逐步累积，过早发送会得到空/不完整参数）
                                    t = tool_calls[index]
                                    cid = t.get('id', '')
                                    tname = (t.get('function') or {}).get('name', '')
                                    if cid and tname and cid not in emitted_tool_call_ids:
                                        args_str = t.get('function', {}).get('arguments', '') or ''
                                        if args_str:
                                            try:
                                                tool_args = json.loads(args_str)
                                                emitted_tool_call_ids.add(cid)
                                                logger.info(f"流式发送工具调用 - 工具：{tname}, 参数：{tool_args}")
                                                yield {
                                                    'type': 'tool_call',
                                                    'call_id': cid,
                                                    'tool_name': tname,
                                                    'arguments': tool_args,
                                                    'session_id': session_id
                                                }
                                            except json.JSONDecodeError:
                                                pass  # arguments 尚未完整，等待后续 chunk
                        
                        # 累积文本内容
                        content = delta.get('content', '')
                        if content:
                            full_response += content
                            chunk_count += 1
                            yield {
                                'type': 'chunk',
                                'content': content,
                                'session_id': session_id,
                                'chunk_id': chunk_count
                            }
                    
                    except json.JSONDecodeError:
                        continue
                    except Exception as e:
                        logger.warning(f"解析 chunk 失败：{e}")
                        continue
            
            # 如果没有工具调用，结束循环
            if not tool_calls or not enable_tools:
                logger.info(f"没有工具调用，对话结束 - 会话：{session_id}")
                final_response_content = full_response
                break
            
            # 流结束后，补发尚未 emit 的 tool_call（可能因 arguments 在流中未完整而延迟）
            for t in tool_calls:
                cid = t.get('id', '')
                tname = (t.get('function') or {}).get('name', '')
                if cid and tname and cid not in emitted_tool_call_ids:
                    try:
                        args_str = t.get('function', {}).get('arguments', '') or '{}'
                        tool_args = json.loads(args_str) if args_str else {}
                    except json.JSONDecodeError:
                        tool_args = {}
                    emitted_tool_call_ids.add(cid)
                    logger.info(f"流结束后补发工具调用 - 工具：{tname}, 参数：{tool_args}")
                    yield {
                        'type': 'tool_call',
                        'call_id': cid,
                        'tool_name': tname,
                        'arguments': tool_args,
                        'session_id': session_id
                    }
            
            # 有工具调用，处理工具（tool_call 已在流中或上面补发，此处仅执行）
            logger.info(f"检测到 {len(tool_calls)} 个工具调用")
            all_tool_calls.extend(tool_calls)
            
            # 然后执行非交互式工具（按 call_id 去重，避免同一工具被重复执行）
            executed_tool_results = []
            executed_call_ids = set()
            for tool_call in tool_calls:
                call_id = tool_call.get('id', '')
                if call_id in executed_call_ids:
                    logger.warning(f"跳过重复工具调用 - call_id: {call_id}")
                    continue
                executed_call_ids.add(call_id)
                tool_name = tool_call.get('function', {}).get('name', '')
                tool_args_str = tool_call.get('function', {}).get('arguments', '{}')
                try:
                    tool_args = json.loads(tool_args_str) if tool_args_str else {}
                except json.JSONDecodeError:
                    tool_args = {}
                success, tool_result = _execute_tool(tool_name, tool_args)
                
                logger.info(f"工具执行完成 - 工具：{tool_name}, 成功：{success}")
                
                summary = None
                if is_skill_tool(tool_name):
                    try:
                        if success and isinstance(tool_result, dict):
                            if 'tools' in tool_result:
                                summary = f"技能 {tool_result.get('skill', '')} 下共有 {len(tool_result['tools'])} 个工具"
                            else:
                                sub_tool = tool_args.get('tool_name')
                                if sub_tool:
                                    sub_info = get_tool(sub_tool)
                                    if sub_info and callable(sub_info.get('result_to_string')):
                                        summary = sub_info['result_to_string'](tool_result, success)
                                    else:
                                        summary = str(tool_result.get('content', tool_result)) if tool_result else '执行成功'
                                else:
                                    summary = str(tool_result) if tool_result else '执行成功'
                        else:
                            summary = tool_result.get('error', str(tool_result)) if isinstance(tool_result, dict) else str(tool_result)
                    except Exception as e:
                        logger.warning(f"技能工具 {tool_name} result_to_string 失败: {e}")
                else:
                    tool_info = get_tool(tool_name)
                    if tool_info and callable(tool_info.get('result_to_string')):
                        try:
                            summary = tool_info['result_to_string'](tool_result, success)
                        except Exception as e:
                            logger.warning(f"工具 {tool_name} result_to_string 失败: {e}")
                error_str = None if success else (tool_result.get('error') if isinstance(tool_result, dict) else str(tool_result))
                markdown = _tool_result_to_markdown(tool_name, tool_result, error_str, summary)
                
                time.sleep(0.1)  # 100ms 延迟
                
                yield {
                    'type': 'tool_result',
                    'call_id': call_id,
                    'tool_name': tool_name,
                    'result': tool_result,
                    'success': success,
                    'session_id': session_id,
                    'summary': summary,
                    'markdown': markdown
                }
                
                executed_tool_results.append({
                    'call_id': call_id,
                    'tool_name': tool_name,
                    'arguments': tool_args,
                    'result': tool_result,
                    'success': success
                })
            
            # 所有工具执行完成后，如果有工具调用但没有用户交互工具，继续循环
            if executed_tool_results:
                # 工具执行完成，继续下一轮循环
                # full_response 已经包含调用前的内容，会在下一轮继续累积
                pass
            
            # 按正确顺序保存消息到数据库
            if tool_calls:
                # 1. 首先保存调用工具前的 AI 响应（如果有的话）
                # 这样确保"我将为你查询文件列表"这类话语先被保存到数据库
                if full_response:
                    pre_tool_msg = _save_message(
                        session_id=session_id,
                        model_id=model_id,
                        role='assistant',
                        content=full_response
                    )
                    logger.info(f"AI 工具调用前的响应已保存 - 会话：{session_id}, 消息 ID: {pre_tool_msg.id}")
                
                # 2. 保存 AI 的工具调用消息到历史（用于后续 AI 对话，不保存到数据库）
                tool_call_msg = {
                    'role': 'assistant',
                    'content': full_response if full_response else None,
                    'tool_calls': tool_calls
                }
                history_messages.append(tool_call_msg)
                
                # 3. 保存每个工具的结果到历史（用于后续 AI 对话）
                for tool_result_item in executed_tool_results:
                    tool_result_msg = {
                        'role': 'tool',
                        'tool_call_id': tool_result_item['call_id'],
                        'content': json.dumps(tool_result_item['result'], ensure_ascii=False)
                    }
                    history_messages.append(tool_result_msg)
                
                # 4. 最后保存工具调用结果到数据库（在 AI 响应之后）
                for tool_result_item in executed_tool_results:
                    _save_tool_call_result(
                        session_id=session_id,
                        model_id=model_id,
                        tool_name=tool_result_item['tool_name'],
                        arguments=tool_result_item['arguments'],
                        result=tool_result_item['result'],
                        success=tool_result_item['success']
                    )
                    logger.info(f"工具调用结果已保存 - 会话：{session_id}, 工具：{tool_result_item['tool_name']}")
            
            # 更新 full_response 为工具执行后的响应（如果有的话）
            if full_response:
                final_response_content = full_response
            
            # 继续下一轮循环，将工具结果作为上下文
            if iteration >= max_tool_iterations and tool_calls:
                hit_iteration_limit = True
                logger.warning(f"已达最大工具调用轮次 {max_tool_iterations}，对话将结束（未获取 AI 最终总结）")
            
        # 保存最终响应（在多轮循环结束后）
        ai_msg = None
        limit_msg = "\n\n系统：当前工具调用轮数超出" if hit_iteration_limit else ""
        
        # 如果有工具执行，最终响应应该在工具结果之后保存
        if executed_tool_results and final_response_content:
            # 保存工具执行后的 AI 最终响应
            ai_msg = _save_message(
                session_id=session_id,
                model_id=model_id,
                role='assistant',
                content=final_response_content + limit_msg
            )
            logger.info(f"AI 最终响应已保存 - 会话：{session_id}, 消息 ID: {ai_msg.id}")
        elif final_response_content:
            # 没有工具调用，直接保存 AI 响应
            ai_msg = _save_message(
                session_id=session_id,
                model_id=model_id,
                role='assistant',
                content=final_response_content + limit_msg
            )
            logger.info(f"AI 响应已保存 - 会话：{session_id}, 消息 ID: {ai_msg.id}")
        elif executed_tool_results:
            # 如果只有工具调用没有最终响应，也记录一条消息说明工具已执行
            tool_summary = f"已执行工具：{', '.join([t['tool_name'] for t in executed_tool_results])}"
            ai_msg = _save_message(
                session_id=session_id,
                model_id=model_id,
                role='assistant',
                content=tool_summary + limit_msg
            )
            logger.info(f"工具执行摘要已保存 - 会话：{session_id}, 消息 ID: {ai_msg.id}")
        
        # 更新会话时间
        if chat_session:
            from utils.datetime_utils import now_beijing
            chat_session.updated_at = now_beijing()
            # 如果还没有标题，使用用户消息前 10 字
            if not chat_session.title and message:
                chat_session.title = message[:10]
            db.session.commit()
            # 消息数达到 5 条以上时，由 AI 生成标题（不保存到消息表）
            _maybe_update_session_title(session_id, model_id)
        
        # 发送完整响应事件
        yield {
            'type': 'complete',
            'content': (final_response_content or '') + limit_msg,
            'session_id': session_id,
            'message_id': ai_msg.id if ai_msg else None,
            'chunk_count': chunk_count
        }
            
    except requests.exceptions.Timeout:
        yield {
            'type': 'error',
            'content': None,
            'session_id': session_id,
            'error': '请求超时，请重试'
        }
    except requests.exceptions.RequestException as e:
        yield {
            'type': 'error',
            'content': None,
            'session_id': session_id,
            'error': f'请求失败：{str(e)}'
        }
    except Exception as e:
        logger.error(f"流式聊天发生异常 - 错误：{str(e)}", exc_info=True)
        yield {
            'type': 'error',
            'content': None,
            'session_id': session_id,
            'error': f'处理失败：{str(e)}'
        }