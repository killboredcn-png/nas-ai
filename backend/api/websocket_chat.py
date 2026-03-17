"""
WebSocket 聊天模块
处理实时聊天通信
"""
from typing import Any, Dict, List, Optional
from flask import session, request
from flask_socketio import SocketIO, emit
from app.models.ai_model import AIModel
from app.models.chat_session import ChatSession
from app.models.chat_message import ChatMessage
from app.models.base import db
from app.tools import get_all_tools, get_tool
from app.tools.skill_executor import build_skills_tools_schema
from services.chat_service.tools import truncate_error_for_ai
from utils.logger import logger
from utils.http_client import post_with_retry
from config import Config

import os
import requests
import time
import json
import threading
from datetime import datetime

# 连接超时设置（秒）
CONNECTION_TIMEOUT = 300  # 5 分钟无活动自动断开
ACTIVE_CONNECTIONS: Dict[str, Dict[str, Any]] = {}  # 存储活跃连接


# 全局变量，存储 SocketIO 实例
_socketio = None


def _emit_with_sequence(event_name: str, data: Dict[str, Any], sequence_counter: List[int]):
    """发送带 sequence 编号的事件，确保顺序"""
    sequence_counter[0] += 1
    data['sequence'] = sequence_counter[0]
    # response:chunk 过于频繁，不记录 debug 日志以降低噪音
    if event_name != 'response:chunk':
        logger.debug(f"发送事件 #{sequence_counter[0]}: {event_name}")
    emit(event_name, data)


def _handle_connect() -> bool:
    """处理客户端连接"""
    sid = request.sid
    user_id = session.get('user_id') if session else None
    
    ACTIVE_CONNECTIONS[sid] = {
        'user_id': user_id,
        'last_active': time.time(),
        'session_id': None,
        'abort_requested': False
    }
    
    logger.info(f"客户端连接 - SID: {sid}, 用户 ID: {user_id}")
    emit('connected', {'sid': sid, 'message': '连接成功'})
    return True



def _handle_disconnect():
    """处理客户端断开"""
    sid = request.sid
    if sid in ACTIVE_CONNECTIONS:
        user_id = ACTIVE_CONNECTIONS[sid]['user_id']
        del ACTIVE_CONNECTIONS[sid]
        logger.info(f"客户端断开 - SID: {sid}, 用户：{user_id}")



def _handle_chat_message(data: Dict[str, Any]):
    """处理聊天消息（流式响应，支持前端工具调用）"""
    sid = request.sid

    if sid not in ACTIVE_CONNECTIONS:
        emit('error', {'message': '连接已过期，请重新连接'})
        return

    # 检查登录状态
    user_id = ACTIVE_CONNECTIONS[sid].get('user_id')
    if not user_id:
        emit('error', {'message': '请先登录'})
        return

    # 更新最后活动时间
    ACTIVE_CONNECTIONS[sid]['last_active'] = time.time()

    model_id = data.get('model_id')
    message = data.get('message', '').strip()
    session_id: Optional[int] = data.get('session_id')
    force_new_session: bool = data.get('force_new_session', False)
    chat_mode = data.get('chat_mode', 'chat')  # 'chat' or 'task'

    if not message:
        emit('error', {'message': '消息不能为空'})
        return

    model = AIModel.query.get(model_id)
    if not model:
        emit('error', {'message': '模型不存在'})
        return

    chat_session: Optional[ChatSession] = None

    try:
        # 创建或获取会话：无 session_id 时由后端创建；force_new_session 表示用户点击新对话后发送，必须新建
        if not session_id:
            from services.unified_session_service import get_or_create_unified_session, NEW_SESSION_KEYWORD
            chat_session, err = get_or_create_unified_session(
                model_id=model_id,
                user_message=message,
                trigger_new_session=force_new_session or (message or '').strip() == NEW_SESSION_KEYWORD,
                initial_title=(message[:10] if message else None) or '会话',
            )
            if err or not chat_session:
                emit('error', {'message': err or '无法获取会话'})
                return
            session_id = chat_session.id
            logger.info(f"获取/创建统一会话：{session_id}")
        else:
            chat_session = ChatSession.query.get(session_id)
            if not chat_session:
                emit('error', {'message': '会话不存在'})
                return

        # 更新连接状态中的 session_id，确保切换会话后能正确保存消息
        ACTIVE_CONNECTIONS[sid]['session_id'] = session_id
        ACTIVE_CONNECTIONS[sid]['abort_requested'] = False
        logger.info(f"更新连接会话状态 - SID: {sid}, 会话 ID: {session_id}")

        # 发送确认
        emit('message:saved', {
            'role': 'user',
            'content': message,
            'session_id': session_id
        })

        logger.info(f"WebSocket 流式聊天请求 - 模型：{model.name}, 会话：{session_id}, 模式：{chat_mode}")

        # 用于存储工具调用信息，以便在收到结果后继续对话
        pending_tool_calls = {}
        ai_tool_calls = []
        tool_results_from_backend = {}  # 后端已执行工具的结果，与前端稍后提交的合并后供 _handle_tool_result 用
        
        # Sequence 计数器，用于保证消息顺序
        sequence_counter = [0]  # 使用列表以便在嵌套函数中修改
        
        # 使用流式聊天服务（延迟导入避免循环依赖）
        from services.chat_service import chat_stream_advanced

        def get_abort_flag():
            return ACTIVE_CONNECTIONS.get(sid, {}).get('abort_requested', False)

        for event in chat_stream_advanced(
            model_id=model_id,
            message=message,
            chat_mode=chat_mode,
            session_id=session_id,
            enable_tools=True,
            enable_memory=True,
            get_abort_flag=get_abort_flag
        ):
            event_type = event.get('type')
            
            if event_type == 'start':
                # 发送用户消息保存确认
                _emit_with_sequence('message:saved', {
                    'role': 'user',
                    'content': message,
                    'session_id': session_id,
                    'message_id': event.get('message_id')
                }, sequence_counter)
                _emit_with_sequence('response:start', {
                    'session_id': session_id,
                    'model': event.get('model'),
                    'is_continuation': event.get('is_continuation', False)
                }, sequence_counter)
            
            elif event_type == 'chunk':
                _emit_with_sequence('response:chunk', {
                    'content': event.get('content'),
                    'session_id': session_id,
                    'chunk_id': event.get('chunk_id')
                }, sequence_counter)
            
            elif event_type == 'tool_call':
                # AI 需要调用工具，等待前端执行
                call_id = event.get('call_id')
                tool_name = event.get('tool_name')
                arguments = event.get('arguments')
                
                # 过滤掉无效的工具调用
                if not call_id or not tool_name:
                    logger.warning(f"过滤掉无效的工具调用 - call_id: {call_id}, tool_name: {tool_name}")
                    continue
                
                # 保存工具调用信息
                pending_tool_calls[call_id] = {
                    'call_id': call_id,
                    'tool_name': tool_name,
                    'arguments': arguments
                }
                ai_tool_calls.append({
                    'id': call_id,
                    'function': {
                        'name': tool_name,
                        'arguments': json.dumps(arguments, ensure_ascii=False)
                    }
                })
                
                # 发送工具调用事件给前端（前端会显示 Loading）
                logger.info(f"AI 请求调用工具 - 会话：{session_id}, 工具：{tool_name}")
                _emit_with_sequence('tool:call', {
                    'call_id': call_id,
                    'tool_name': tool_name,
                    'arguments': arguments,
                    'session_id': session_id
                }, sequence_counter)
                
                # 注意：这里生成器已返回，等待前端通过 tool:result 返回结果
            
            elif event_type == 'complete':
                # 连接可能在流式响应期间已断开（客户端关闭、超时清理等），需安全访问
                elapsed_time = 0.0
                if sid in ACTIVE_CONNECTIONS:
                    elapsed_time = time.time() - ACTIVE_CONNECTIONS[sid]['last_active']
                    ACTIVE_CONNECTIONS[sid]['abort_requested'] = False
                _emit_with_sequence('response:complete', {
                    'session_id': session_id,
                    'content': event.get('content'),
                    'message_id': event.get('message_id'),
                    'chunk_count': event.get('chunk_count'),
                    'elapsed_time': elapsed_time,
                    'aborted': event.get('aborted', False)
                }, sequence_counter)
            
            elif event_type == 'tool_result':
                # 后端自动执行工具的结果：发给前端并计入本地 tool_results，从 pending 中移除，以便仅剩需前端交互的
                call_id = event.get('call_id')
                logger.info(f"收到 tool_result 事件 - 会话：{session_id}, 工具：{event.get('tool_name')}, 成功：{event.get('success')}")
                tool_results_from_backend[call_id] = {
                    'tool_name': event.get('tool_name'),
                    'result': event.get('result'),
                    'success': event.get('success')
                }
                if call_id in pending_tool_calls:
                    del pending_tool_calls[call_id]
                _emit_with_sequence('tool:executed', {
                    'call_id': call_id,
                    'tool_name': event.get('tool_name'),
                    'result': event.get('result'),
                    'success': event.get('success'),
                    'session_id': session_id,
                    'summary': event.get('summary'),
                    'markdown': event.get('markdown')
                }, sequence_counter)
                logger.info(f"已发送 tool:executed 事件 - 会话：{session_id}")
            
            elif event_type == 'error':
                _emit_with_sequence('error', {
                    'message': event.get('error'),
                    'session_id': session_id
                }, sequence_counter)

        # 存储上下文信息用于后续工具结果处理（pending 仅含需前端交互的；后端已执行的写入 tool_results）
        # 连接可能在流式响应期间已断开，需检查后再写入
        if (pending_tool_calls or tool_results_from_backend) and sid in ACTIVE_CONNECTIONS:
            ACTIVE_CONNECTIONS[sid]['pending_tool_calls'] = pending_tool_calls
            ACTIVE_CONNECTIONS[sid]['ai_tool_calls'] = ai_tool_calls
            ACTIVE_CONNECTIONS[sid]['chat_context'] = {
                'model_id': model_id,
                'session_id': session_id,
                'chat_mode': chat_mode
            }
            ACTIVE_CONNECTIONS[sid]['tool_results'] = tool_results_from_backend

    except Exception as e:
        logger.error(f"处理消息时出错 - 会话：{session_id}, 错误：{str(e)}", exc_info=True)
        emit('error', {'message': f'处理失败：{str(e)}', 'session_id': session_id})



def _handle_chat_abort(data: Dict[str, Any]):
    """处理用户中止 AI 生成"""
    sid = request.sid
    if sid not in ACTIVE_CONNECTIONS:
        return
    ACTIVE_CONNECTIONS[sid]['abort_requested'] = True
    logger.info(f"收到中止请求 - SID: {sid}")


def _handle_tool_result(data: Dict[str, Any]):
    """处理前端返回的工具执行结果，并继续与 AI 对话"""
    sid = request.sid
    if sid not in ACTIVE_CONNECTIONS:
        emit('error', {'message': '连接已过期'})
        return

    ACTIVE_CONNECTIONS[sid]['last_active'] = time.time()

    call_id = data.get('call_id')
    tool_name = data.get('tool_name')
    result = data.get('result')
    success = data.get('success', True)
    # 优先使用前端传递的 session_id，而不是存储的上下文
    frontend_session_id = data.get('session_id')

    logger.info(f"收到工具执行结果 - 工具：{tool_name}, 前端传递会话：{frontend_session_id}, 调用 ID: {call_id}, 成功：{success}")

    try:
        # 获取存储的上下文信息
        pending_tool_calls = ACTIVE_CONNECTIONS[sid].get('pending_tool_calls', {})
        ai_tool_calls = ACTIVE_CONNECTIONS[sid].get('ai_tool_calls', [])
        chat_context = ACTIVE_CONNECTIONS[sid].get('chat_context', {})

        if not chat_context:
            logger.warning(f"未找到聊天上下文 - SID: {sid}")
            emit('error', {'message': '未找到聊天上下文', 'session_id': frontend_session_id})
            return

        # 使用前端传递的 session_id（如果有的话），否则使用存储的上下文
        # 这样可以确保前端切换会话后，工具结果发送到正确的会话
        session_id = frontend_session_id if frontend_session_id else chat_context.get('session_id')
        model_id = chat_context.get('model_id')
        
        # 验证 session_id 是否存在
        if not session_id:
            logger.error(f"无法确定会话 ID - SID: {sid}, 前端传递：{frontend_session_id}, 上下文：{chat_context.get('session_id')}")
            emit('error', {'message': '无法确定会话 ID', 'session_id': frontend_session_id})
            return

        # 防止同一工具结果被重复处理（避免重复执行、对话错乱）
        if 'tool_results' not in ACTIVE_CONNECTIONS[sid]:
            ACTIVE_CONNECTIONS[sid]['tool_results'] = {}
        if call_id in ACTIVE_CONNECTIONS[sid]['tool_results']:
            logger.warning(f"工具结果已处理过，跳过重复 - 调用 ID: {call_id}, 会话：{session_id}")
            return

        # 从 pending 中取出工具调用参数，用于落库与回显
        tool_arguments = {}
        if call_id in pending_tool_calls and isinstance(pending_tool_calls[call_id], dict):
            tool_arguments = pending_tool_calls[call_id].get('arguments') or {}

        # 从待处理列表中移除已完成的工具调用
        if call_id in pending_tool_calls:
            del pending_tool_calls[call_id]
            ACTIVE_CONNECTIONS[sid]['pending_tool_calls'] = pending_tool_calls
            logger.info(f"工具调用已完成 - 调用 ID: {call_id}, 剩余待处理：{len(pending_tool_calls)}, 使用会话 ID: {session_id}")
        else:
            logger.warning(f"未找到待处理的工具调用 - 调用 ID: {call_id}, 前端传递会话：{frontend_session_id}, 当前使用会话：{session_id}")

        # 保存工具结果到临时存储（用于构建消息）
        ACTIVE_CONNECTIONS[sid]['tool_results'][call_id] = {
            'tool_name': tool_name,
            'arguments': tool_arguments,
            'result': result,
            'success': success
        }
        logger.info(f"工具结果已保存 - 调用 ID: {call_id}, 已收集结果数：{len(ACTIVE_CONNECTIONS[sid]['tool_results'])}")

        # 如果所有工具调用都已完成，继续与 AI 对话
        if not pending_tool_calls:
            logger.info(f"所有工具调用完成，继续 AI 对话 - 会话：{session_id}, 工具结果数：{len(ACTIVE_CONNECTIONS[sid].get('tool_results', {}))}")

            # 只把「当前请求」对应的工具结果写入 DB，避免与 chat_service 已保存的重复，造成刷新后同一条工具多次渲染
            model = AIModel.query.get(model_id)
            if not model:
                emit('error', {'message': '模型不存在', 'session_id': session_id})
                return
            from services.chat_service import save_tool_call_result
            if call_id in ACTIVE_CONNECTIONS[sid].get('tool_results', {}):
                tool_result_data = ACTIVE_CONNECTIONS[sid]['tool_results'][call_id]
                save_tool_call_result(
                    session_id=session_id,
                    model_id=model_id,
                    tool_name=tool_result_data['tool_name'],
                    arguments=tool_result_data.get('arguments') or {},
                    result=tool_result_data['result'],
                    success=tool_result_data['success']
                )

            # 使用 chat_stream_advanced 继续对话，它会自动处理多轮工具调用
            # 获取历史消息，chat_stream_advanced 会自动构建上下文
            logger.info(f"使用 chat_stream_advanced 继续对话 - 会话：{session_id}")
            
            # 注意：这里不再手动构建消息和调用 AI，而是让 chat_stream_advanced 处理
            # 但是我们需要发送一个虚拟消息来触发对话继续
            # 实际上，我们应该修改 chat_stream_advanced 支持从历史消息继续
            
            # 简化方案：直接复用 chat_stream_advanced，但传入一个特殊标记
            # 这里我们手动构建一次 AI 调用，使用与 chat_stream_advanced 相同的逻辑
            
            from services.chat_service import (
                get_conversation_history,
                load_soul_memory,
                load_rules_memory,
                load_memories_for_chat,
                get_system_context,
                build_tools_schema
            )
            from services.chat_service.context import get_current_time_str
            
            history_messages = get_conversation_history(
                session_id=session_id,
                limit=20
            )

            def _is_tool_result_assistant(msg):
                try:
                    c = msg.get('content') or ''
                    if msg.get('role') != 'assistant' or not isinstance(c, str) or not c.strip().startswith('{'):
                        return False
                    j = json.loads(c)
                    return j.get('type') == 'tool_call' or j.get('t') == 'tc'
                except Exception:
                    return False
            # 去掉所有「工具结果」assistant，避免把 JSON 当正文发给 API；再取最后一条真实 assistant 作为 pre_tool 内容
            history_messages = [m for m in history_messages if not _is_tool_result_assistant(m)]
            last_content = ''
            if history_messages and history_messages[-1].get('role') == 'assistant':
                last_content = history_messages[-1].get('content') or ''
                history_messages = history_messages[:-1]

            # 构建消息列表：系统消息 + 历史（不含最后一条 assistant）+ 带 tool_calls 的 assistant + tool 结果
            messages = []
            soul_memory = load_soul_memory()
            if soul_memory:
                messages.append({
                    'role': 'system',
                    'content': f"# AI 灵魂记忆\n\n{soul_memory}"
                })
            rules_memory = load_rules_memory()
            if rules_memory:
                messages.append({
                    'role': 'system',
                    'content': f"# AI 沟通规则\n\n{rules_memory}"
                })
            # 使用最后一条用户消息加载记忆
            last_user_msg = ''
            for m in reversed(history_messages):
                if m.get('role') == 'user':
                    last_user_msg = m.get('content') or ''
                    break
            short_term, long_term = load_memories_for_chat(last_user_msg)
            if short_term or long_term:
                parts = []
                if short_term:
                    parts.append(f"# 短期记忆（近期每日记录）\n\n{short_term}")
                if long_term:
                    parts.append(f"# 长期记忆\n\n{long_term}")
                if parts:
                    messages.append({
                        'role': 'system',
                        'content': "\n\n".join(parts)
                    })
            messages.append({
                'role': 'system',
                'content': get_system_context()
            })
            messages.append({
                'role': 'system',
                'content': f"【当前时间】{get_current_time_str()} 北京时间。当用户询问时间时，必须直接使用此时间回答，切勿使用训练数据或其他推测。"
            })
            chat_mode = chat_context.get('chat_mode', 'chat')
            if chat_mode == 'task':
                messages.append({
                    'role': 'system',
                    'content': "## 当前模式：任务模式\n\n你正在帮助用户执行具体任务。"
                })
            else:
                messages.append({
                    'role': 'system',
                    'content': "## 当前模式：聊天模式\n\n你正在与用户进行日常对话。"
                })

            messages.extend(history_messages)

            # 按 OpenAI 格式：assistant 消息带 tool_calls，随后每条 tool 结果对应一个 role=tool
            tool_results = ACTIVE_CONNECTIONS[sid].get('tool_results', {})
            assistant_with_tools = {
                'role': 'assistant',
                'content': last_content or None,
                'tool_calls': [
                    {'id': tc['id'], 'type': 'function', 'function': tc['function']}
                    for tc in ai_tool_calls
                ]
            }
            tool_messages = []
            for tc in ai_tool_calls:
                cid = tc.get('id')
                if cid and cid in tool_results:
                    tr = tool_results[cid]
                    result_for_ai = truncate_error_for_ai(
                        tr['result'], tr.get('tool_name', ''), tr.get('arguments'), max_lines=10
                    )
                    tool_messages.append({
                        'role': 'tool',
                        'tool_call_id': cid,
                        'content': json.dumps(result_for_ai, ensure_ascii=False)
                    })
            messages.append(assistant_with_tools)
            messages.extend(tool_messages)

            # 调用 AI 模型处理工具结果
            api_base = model.api_base or 'https://api.openai.com/v1'
            headers = {
                'Content-Type': 'application/json',
                'Authorization': f'Bearer {model.api_key}'
            }

            # 构建技能工具 schema
            tools_schema = build_skills_tools_schema()

            payload = {
                'model': model.name,
                'messages': messages,
                'max_tokens': 4096,
                'temperature': 0.7,
                'stream': True,
                'stream_options': {'include_usage': True}
            }
            
            if tools_schema:
                payload['tools'] = tools_schema
                payload['tool_choice'] = 'auto'

            logger.info(f"发送工具结果给 AI - 会话：{session_id}, tool_calls 数：{len(ai_tool_calls)}, tool_results 数：{len(ACTIVE_CONNECTIONS[sid].get('tool_results', {}))}")

            # 发送流式请求（带重试，应对 DNS 等瞬时错误）
            response = post_with_retry(
                f'{api_base}/chat/completions',
                headers=headers,
                json=payload,
                timeout=120,
                stream=True
            )

            if response.status_code == 200:
                # Sequence 计数器，用于保证消息顺序
                sequence_counter = [0]
                
                # 发送响应开始事件（工具结果后的继续响应，前端据此不新建消息）
                _emit_with_sequence('response:start', {
                    'session_id': session_id,
                    'model': model_id,
                    'is_continuation': True
                }, sequence_counter)
                
                full_response = ""
                chunk_count = 0
                has_more_tool_calls = False
                stream_new_tool_calls = []
                emitted_stream_call_ids = set()
                stream_aborted = False
                logger.info(f"开始处理 AI 流式响应 - 会话：{session_id}")

                for line in response.iter_lines():
                    if ACTIVE_CONNECTIONS.get(sid, {}).get('abort_requested'):
                        logger.info(f"用户中止生成（工具结果流）- 会话：{session_id}")
                        stream_aborted = True
                        if sid in ACTIVE_CONNECTIONS:
                            ACTIVE_CONNECTIONS[sid]['abort_requested'] = False
                        _emit_with_sequence('response:complete', {
                            'session_id': session_id,
                            'content': full_response,
                            'message_id': None,
                            'chunk_count': chunk_count,
                            'aborted': True
                        }, sequence_counter)
                        break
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
                            content = delta.get('content', '')
                            
                            logger.debug(f"AI 响应 chunk - 会话：{session_id}, content: {content[:50] if content else 'None'}, tool_calls: {delta.get('tool_calls')}")
                            
                            if 'tool_calls' in delta and delta['tool_calls']:
                                has_more_tool_calls = True
                                logger.debug(f"AI 二次工具调用 chunk - 会话：{session_id}, 工具数：{len(delta['tool_calls'])}")
                                for tc in delta['tool_calls']:
                                    index = tc.get('index')
                                    if index is not None:
                                        if len(stream_new_tool_calls) <= index:
                                            stream_new_tool_calls.append({
                                                'id': '',
                                                'type': 'function',
                                                'function': {'name': '', 'arguments': ''}
                                            })
                                        if tc.get('id'):
                                            stream_new_tool_calls[index]['id'] = tc['id']
                                        if tc.get('function', {}).get('name'):
                                            stream_new_tool_calls[index]['function']['name'] = tc['function']['name']
                                        if tc.get('function', {}).get('arguments'):
                                            stream_new_tool_calls[index]['function']['arguments'] += tc['function']['arguments']
                                
                                for tool_call in stream_new_tool_calls:
                                    call_id = tool_call.get('id')
                                    tool_name = tool_call.get('function', {}).get('name', '')
                                    if not call_id or not tool_name or call_id in emitted_stream_call_ids:
                                        continue
                                    tool_args_str = tool_call.get('function', {}).get('arguments', '') or ''
                                    if not tool_args_str:
                                        continue  # arguments 为空时不能 emit，否则前端收不到 question/options
                                    try:
                                        tool_args = json.loads(tool_args_str)
                                        emitted_stream_call_ids.add(call_id)
                                        pending_tool_calls[call_id] = {
                                            'call_id': call_id,
                                            'tool_name': tool_name,
                                            'arguments': tool_args
                                        }
                                        _emit_with_sequence('tool:call', {
                                            'call_id': call_id,
                                            'tool_name': tool_name,
                                            'arguments': tool_args,
                                            'session_id': session_id
                                        }, sequence_counter)
                                    except json.JSONDecodeError:
                                        pass  # arguments 尚未完整，等待后续 chunk
                                continue

                            if content:
                                full_response += content
                                chunk_count += 1

                                _emit_with_sequence('response:chunk', {
                                    'content': content,
                                    'session_id': session_id,
                                    'chunk_id': chunk_count
                                }, sequence_counter)

                        except json.JSONDecodeError:
                            continue
                        except Exception:
                            continue

                if stream_aborted:
                    if 'pending_tool_calls' in ACTIVE_CONNECTIONS.get(sid, {}):
                        del ACTIVE_CONNECTIONS[sid]['pending_tool_calls']
                    if 'ai_tool_calls' in ACTIVE_CONNECTIONS.get(sid, {}):
                        del ACTIVE_CONNECTIONS[sid]['ai_tool_calls']
                    if 'chat_context' in ACTIVE_CONNECTIONS.get(sid, {}):
                        del ACTIVE_CONNECTIONS[sid]['chat_context']
                    if 'tool_results' in ACTIVE_CONNECTIONS.get(sid, {}):
                        del ACTIVE_CONNECTIONS[sid]['tool_results']
                else:
                    # 流结束后，补发尚未 emit 的 tool_call（可能因 arguments 在流中未完整而延迟）
                    for tc in stream_new_tool_calls:
                        call_id = tc.get('id')
                        tool_name = tc.get('function', {}).get('name', '')
                        if not call_id or not tool_name or call_id in emitted_stream_call_ids:
                            continue
                        try:
                            args_str = tc.get('function', {}).get('arguments', '') or '{}'
                            tool_args = json.loads(args_str) if args_str else {}
                        except json.JSONDecodeError:
                            tool_args = {}
                        emitted_stream_call_ids.add(call_id)
                        pending_tool_calls[call_id] = {
                            'call_id': call_id,
                            'tool_name': tool_name,
                            'arguments': tool_args
                        }
                        _emit_with_sequence('tool:call', {
                            'call_id': call_id,
                            'tool_name': tool_name,
                            'arguments': tool_args,
                            'session_id': session_id
                        }, sequence_counter)

                    # 保存 AI 响应
                    logger.info(f"AI 流式响应处理完成 - 会话：{session_id}, full_response 长度：{len(full_response)}, has_more_tool_calls: {has_more_tool_calls}, pending_tool_calls: {len(pending_tool_calls)}")
                    
                    if full_response:
                        ai_msg = ChatMessage(
                            session_id=session_id,
                            model_id=model_id,
                            role='assistant',
                            content=full_response
                        )
                        db.session.add(ai_msg)

                        # 更新会话时间
                        chat_session = ChatSession.query.get(session_id)
                        if chat_session:
                            from utils.datetime_utils import now_beijing
                            chat_session.updated_at = now_beijing()
                            # 如果还没有标题，使用用户消息前 10 字
                            if not chat_session.title and message:
                                chat_session.title = message[:10]
                        db.session.commit()
                        # 消息数达到 5 条以上时，由 AI 生成标题（不保存到消息表）
                        from services.chat_service import maybe_update_session_title
                        maybe_update_session_title(session_id, model_id)

                        logger.info(f"AI 响应已保存 - 会话：{session_id}, 消息 ID: {ai_msg.id}")

                        _emit_with_sequence('response:complete', {
                            'session_id': session_id,
                            'content': full_response,
                            'message_id': ai_msg.id,
                            'chunk_count': chunk_count
                        }, sequence_counter)
                    else:
                        # 没有文本响应，可能还有工具调用或其他情况
                        _emit_with_sequence('response:complete', {
                            'session_id': session_id,
                            'content': '',
                            'message_id': None,
                            'chunk_count': chunk_count
                        }, sequence_counter)

                    # 清理上下文
                    if 'pending_tool_calls' in ACTIVE_CONNECTIONS[sid]:
                        del ACTIVE_CONNECTIONS[sid]['pending_tool_calls']
                    if 'ai_tool_calls' in ACTIVE_CONNECTIONS[sid]:
                        del ACTIVE_CONNECTIONS[sid]['ai_tool_calls']
                    if 'chat_context' in ACTIVE_CONNECTIONS[sid]:
                        del ACTIVE_CONNECTIONS[sid]['chat_context']
                    if 'tool_results' in ACTIVE_CONNECTIONS[sid]:
                        del ACTIVE_CONNECTIONS[sid]['tool_results']

            else:
                try:
                    error_data = response.json()
                    error_msg = error_data.get('error', {}).get('message', '未知错误')
                except Exception:
                    error_msg = f'HTTP {response.status_code}'
                logger.error(
                    f"AI 处理工具结果失败 - 会话：{session_id}, HTTP：{response.status_code}, 错误：{error_msg}, "
                    f"tool_calls：{len(ai_tool_calls)}, tool_results：{len(ACTIVE_CONNECTIONS[sid].get('tool_results', {}))}"
                )
                emit('error', {'message': f'AI 处理失败：{error_msg}', 'session_id': session_id})

    except Exception as e:
        logger.error(f"处理工具结果时出错 - 会话：{session_id}, 错误：{str(e)}", exc_info=True)
        emit('error', {'message': f'处理失败：{str(e)}', 'session_id': session_id})



def _handle_ping():
    """处理心跳"""
    sid = request.sid
    if sid in ACTIVE_CONNECTIONS:
        ACTIVE_CONNECTIONS[sid]['last_active'] = time.time()
        emit('pong', {'timestamp': time.time(), 'sid': sid})



def cleanup_inactive_connections():
    """清理长时间不活跃的连接"""
    while True:
        current_time = time.time()
        expired_sids = [
            sid for sid, info in ACTIVE_CONNECTIONS.items()
            if current_time - info['last_active'] > CONNECTION_TIMEOUT
        ]
        
        for sid in expired_sids:
            logger.info(f"清理超时连接 - SID: {sid}")
            try:
                if _socketio:
                    _socketio.disconnect(sid)
            except Exception:
                pass
            if sid in ACTIVE_CONNECTIONS:
                del ACTIVE_CONNECTIONS[sid]
        
        time.sleep(60)



def send_socket_event(sid: str, event: str, data: Dict[str, Any]):
    """
    发送 SocketIO 事件，用于工具调用前端
    
    Args:
        sid: 客户端 SID
        event: 事件名称
        data: 事件数据
    """
    if _socketio and sid in ACTIVE_CONNECTIONS:
        _socketio.emit(event, data, room=sid)


def init_socketio(app) -> SocketIO:
    """
    初始化 SocketIO
    
    Args:
        app: Flask 应用实例
    
    Returns:
        SocketIO 实例
    """
    global _socketio
    _socketio = SocketIO(
        app,
        cors_allowed_origins=Config.SOCKETIO_CORS_ORIGINS,
        async_mode="threading",
        ping_timeout=30,
        ping_interval=25,
        connect_timeout=10,
        max_http_buffer_size=1e8,
        allow_upgrades=True,
        http_compression=True
    )

    # 注册事件处理函数
    _socketio.on('connect')(_handle_connect)
    _socketio.on('disconnect')(_handle_disconnect)
    _socketio.on('chat:message')(_handle_chat_message)
    _socketio.on('chat:abort')(_handle_chat_abort)
    _socketio.on('tool:result')(_handle_tool_result)
    _socketio.on('ping')(_handle_ping)

    # 启动连接清理任务
    cleanup_thread = threading.Thread(target=cleanup_inactive_connections, daemon=True)
    cleanup_thread.start()

    return _socketio
