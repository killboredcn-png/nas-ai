"""流式高级聊天"""
import json
import time
from typing import Any, Callable, Dict, Generator, List, Optional

import requests

from config import Config
from utils.logger import logger
from utils.http_client import post_with_retry

from .memory import load_soul_memory, load_rules_memory, load_memories_for_chat
from .context import get_current_time_str, get_system_context
from .tools import build_tools_schema, execute_tool, tool_result_to_markdown, truncate_error_for_ai
from .messages import (
    get_conversation_history,
    save_message,
    save_tool_call_result,
    maybe_update_session_title,
)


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
    max_tool_iterations: Optional[int] = None,
    get_abort_flag: Optional[Callable[[], bool]] = None
) -> Generator[Dict[str, Any], None, None]:
    """高级聊天函数（流式响应版本）"""
    if max_tool_iterations is None:
        max_tool_iterations = getattr(Config, 'MAX_TOOL_ITERATIONS', 10)
    try:
        from app.models.ai_model import AIModel
        from app.models.chat_session import ChatSession
        from app.models.chat_message import ChatMessage
        from app.models.base import db
        from app.tools import get_tool
        from app.tools.skill_executor import is_skill_tool

        model = AIModel.query.get(model_id)
        if not model:
            yield {'type': 'error', 'content': None, 'error': '模型不存在'}
            return

        chat_session: Optional[ChatSession] = None
        if not session_id:
            initial_title = message[:10] if message else None
            chat_session = ChatSession(model_id=model_id, title=initial_title)
            db.session.add(chat_session)
            db.session.commit()
            session_id = chat_session.id
            logger.info(f"创建新会话 - 会话 ID：{session_id}, 初始标题：{initial_title}")
        else:
            chat_session = ChatSession.query.get(session_id)
            if not chat_session:
                yield {'type': 'error', 'content': None, 'session_id': session_id, 'error': '会话不存在'}
                return

        user_msg = save_message(session_id=session_id, model_id=model_id, role='user', content=message)
        logger.info(f"用户消息已保存 - 会话：{session_id}, 消息 ID: {user_msg.id}")

        system_messages = []
        if enable_memory:
            soul_memory = load_soul_memory()
            if soul_memory:
                system_messages.append({'role': 'system', 'content': f"# AI 灵魂记忆\n\n{soul_memory}"})
                logger.debug(f"已加载灵魂记忆，长度：{len(soul_memory)}")
        if enable_memory:
            rules_memory = load_rules_memory()
            if rules_memory:
                system_messages.append({'role': 'system', 'content': f"# AI 沟通规则\n\n{rules_memory}"})
                logger.debug(f"已加载规则记忆，长度：{len(rules_memory)}")
        if enable_memory:
            short_term, long_term = load_memories_for_chat(message)
            if short_term or long_term:
                parts = []
                if short_term:
                    parts.append(f"# 短期记忆（近期每日记录）\n\n{short_term}")
                if long_term:
                    parts.append(f"# 长期记忆\n\n{long_term}")
                if parts:
                    system_messages.append({'role': 'system', 'content': "\n\n".join(parts)})
                    logger.debug("已加载短期/长期记忆")

        system_messages.append({'role': 'system', 'content': get_system_context()})
        system_messages.append({'role': 'system', 'content': f"【当前时间】{get_current_time_str()} 北京时间。当用户询问时间时，必须直接使用此时间回答，切勿使用训练数据或其他推测。"})
        if chat_mode == 'task':
            system_messages.append({'role': 'system', 'content': "## 当前模式：任务模式\n\n你正在帮助用户执行具体任务。"})
        else:
            system_messages.append({'role': 'system', 'content': "## 当前模式：聊天模式\n\n你正在与用户进行日常对话。"})

        history_messages = get_conversation_history(session_id=session_id, limit=max_history_messages)
        tools_schema = build_tools_schema() if enable_tools else []
        if enable_tools:
            logger.debug(f"已加载 {len(tools_schema)} 个工具")

        yield {'type': 'start', 'session_id': session_id, 'model': model.name, 'message_id': user_msg.id}

        iteration = 0
        final_response_content = ""
        executed_tool_results: List[Dict] = []
        hit_iteration_limit = False
        chunk_count = 0

        while iteration < max_tool_iterations:
            if get_abort_flag and get_abort_flag():
                logger.info(f"用户中止生成 - 会话：{session_id}")
                yield {
                    'type': 'complete',
                    'content': final_response_content,
                    'session_id': session_id,
                    'message_id': None,
                    'chunk_count': chunk_count,
                    'aborted': True
                }
                return
            iteration += 1
            logger.info(f"开始第 {iteration} 轮对话")

            if iteration > 1:
                yield {'type': 'start', 'session_id': session_id, 'model': model.name, 'message_id': None, 'is_continuation': True}

            messages = system_messages + history_messages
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

            api_base = model.api_base
            headers = {'Content-Type': 'application/json', 'Authorization': f'Bearer {model.api_key}'}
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
                yield {'type': 'error', 'content': None, 'session_id': session_id, 'error': error_msg}
                return

            full_response = ""
            tool_calls = []
            chunk_count = 0
            emitted_tool_call_ids = set()

            for line in response.iter_lines():
                if get_abort_flag and get_abort_flag():
                    logger.info(f"用户中止生成 - 会话：{session_id}")
                    yield {
                        'type': 'complete',
                        'content': full_response,
                        'session_id': session_id,
                        'message_id': None,
                        'chunk_count': chunk_count,
                        'aborted': True
                    }
                    return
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

                        if 'tool_calls' in delta and delta['tool_calls']:
                            for tc in delta['tool_calls']:
                                index = tc.get('index')
                                if index is not None:
                                    if len(tool_calls) <= index:
                                        tool_calls.append({
                                            'id': '', 'type': 'function',
                                            'function': {'name': '', 'arguments': ''}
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
                                                pass

                        content = delta.get('content', '')
                        if content:
                            full_response += content
                            chunk_count += 1
                            yield {'type': 'chunk', 'content': content, 'session_id': session_id, 'chunk_id': chunk_count}
                    except json.JSONDecodeError:
                        continue
                    except Exception as e:
                        logger.warning(f"解析 chunk 失败：{e}")
                        continue

            if not tool_calls or not enable_tools:
                logger.info(f"没有工具调用，对话结束 - 会话：{session_id}")
                final_response_content = full_response
                break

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
                    yield {'type': 'tool_call', 'call_id': cid, 'tool_name': tname, 'arguments': tool_args, 'session_id': session_id}

            logger.info(f"检测到 {len(tool_calls)} 个工具调用")
            executed_tool_results = []
            executed_call_ids = set()

            for tool_call in tool_calls:
                if get_abort_flag and get_abort_flag():
                    logger.info(f"用户中止生成（工具执行中）- 会话：{session_id}")
                    yield {
                        'type': 'complete',
                        'content': full_response,
                        'session_id': session_id,
                        'message_id': None,
                        'chunk_count': chunk_count,
                        'aborted': True
                    }
                    return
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
                success, tool_result = execute_tool(tool_name, tool_args)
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
                markdown = tool_result_to_markdown(tool_name, tool_result, error_str, summary)

                time.sleep(0.1)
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

            if tool_calls:
                if full_response:
                    pre_tool_msg = save_message(session_id, model_id, 'assistant', full_response)
                    logger.info(f"AI 工具调用前的响应已保存 - 会话：{session_id}, 消息 ID: {pre_tool_msg.id}")
                tool_call_msg = {'role': 'assistant', 'content': full_response if full_response else None, 'tool_calls': tool_calls}
                history_messages.append(tool_call_msg)
                for tool_result_item in executed_tool_results:
                    result_for_ai = truncate_error_for_ai(
                        tool_result_item['result'],
                        tool_result_item['tool_name'],
                        tool_result_item.get('arguments'),
                        max_lines=10
                    )
                    tool_result_msg = {
                        'role': 'tool',
                        'tool_call_id': tool_result_item['call_id'],
                        'content': json.dumps(result_for_ai, ensure_ascii=False)
                    }
                    history_messages.append(tool_result_msg)
                for tool_result_item in executed_tool_results:
                    save_tool_call_result(
                        session_id=session_id,
                        model_id=model_id,
                        tool_name=tool_result_item['tool_name'],
                        arguments=tool_result_item['arguments'],
                        result=tool_result_item['result'],
                        success=tool_result_item['success']
                    )
                    logger.info(f"工具调用结果已保存 - 会话：{session_id}, 工具：{tool_result_item['tool_name']}")

            if full_response:
                final_response_content = full_response

            if iteration >= max_tool_iterations and tool_calls:
                hit_iteration_limit = True
                logger.warning(f"已达最大工具调用轮次 {max_tool_iterations}，对话将结束（未获取 AI 最终总结）")

        ai_msg = None
        limit_msg = "\n\n系统：当前工具调用轮数超出" if hit_iteration_limit else ""

        if executed_tool_results and final_response_content:
            ai_msg = save_message(
                session_id=session_id,
                model_id=model_id,
                role='assistant',
                content=final_response_content + limit_msg
            )
            logger.info(f"AI 最终响应已保存 - 会话：{session_id}, 消息 ID: {ai_msg.id}")
        elif final_response_content:
            ai_msg = save_message(
                session_id=session_id,
                model_id=model_id,
                role='assistant',
                content=final_response_content + limit_msg
            )
            logger.info(f"AI 响应已保存 - 会话：{session_id}, 消息 ID: {ai_msg.id}")
        elif executed_tool_results:
            tool_summary = f"已执行工具：{', '.join([t['tool_name'] for t in executed_tool_results])}"
            ai_msg = save_message(
                session_id=session_id,
                model_id=model_id,
                role='assistant',
                content=tool_summary + limit_msg
            )
            logger.info(f"工具执行摘要已保存 - 会话：{session_id}, 消息 ID: {ai_msg.id}")

        if chat_session:
            from utils.datetime_utils import now_beijing
            chat_session.updated_at = now_beijing()
            if not chat_session.title and message:
                chat_session.title = message[:10]
            db.session.commit()
            maybe_update_session_title(session_id, model_id)

        yield {
            'type': 'complete',
            'content': (final_response_content or '') + limit_msg,
            'session_id': session_id,
            'message_id': ai_msg.id if ai_msg else None,
            'chunk_count': chunk_count
        }

    except requests.exceptions.Timeout:
        yield {'type': 'error', 'content': None, 'session_id': session_id, 'error': '请求超时，请重试'}
    except requests.exceptions.RequestException as e:
        yield {'type': 'error', 'content': None, 'session_id': session_id, 'error': f'请求失败：{str(e)}'}
    except Exception as e:
        logger.error(f"流式聊天发生异常 - 错误：{str(e)}", exc_info=True)
        yield {'type': 'error', 'content': None, 'session_id': session_id, 'error': f'处理失败：{str(e)}'}
