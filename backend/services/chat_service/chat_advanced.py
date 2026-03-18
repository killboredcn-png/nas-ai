"""高级聊天（非流式/带历史，有记忆和工具）"""
import json
from typing import Any, Dict, List, Optional

from config import Config
from utils.logger import logger
from utils.http_client import post_with_retry

from .context import build_system_messages
from .tools import build_tools_schema, execute_tool
from .messages import save_message, save_tool_call_result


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
    max_tool_iterations: Optional[int] = None,
    session_id: Optional[int] = None,
    save_model_id: Optional[int] = None,
) -> Dict[str, Any]:
    """带外部历史的聊天函数"""
    if max_tool_iterations is None:
        max_tool_iterations = getattr(Config, 'MAX_TOOL_ITERATIONS', 10)
    try:
        from app.models.ai_model import AIModel
        model = AIModel.query.get(model_id)
        if not model:
            return {'success': False, 'error': '模型不存在'}

        system_messages = build_system_messages(
            message=message,
            chat_mode=chat_mode,
            enable_memory=enable_memory,
        )

        history_limited = history[-(max_history_messages * 2):] if history else []
        messages = system_messages + [{'role': m['role'], 'content': m['content']} for m in history_limited] + [{'role': 'user', 'content': message}]
        tools_schema = build_tools_schema() if enable_tools else []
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
            if session_id and save_model_id and content:
                save_message(session_id, save_model_id, 'assistant', content)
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
                success, tool_result = execute_tool(name, args)
                if session_id and save_model_id:
                    save_tool_call_result(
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
    """高级聊天函数（非流式，通过流式收集结果）"""
    from .chat_stream import chat_stream_advanced

    try:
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
                return {'success': False, 'error': chunk.get('error', '未知错误')}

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
        return {'success': False, 'error': f'处理失败：{str(e)}'}
