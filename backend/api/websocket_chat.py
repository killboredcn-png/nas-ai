"""
WebSocket 聊天模块
处理实时聊天通信
"""
from typing import Any, Dict, List, Optional
from flask import session, request
from flask_socketio import SocketIO, emit
from app.models.ai_model import AIModel, ChatMessage, ChatSession
from app.models.base import db
from app.tools import get_all_tools, get_tool
from utils.logger import logger
from config import Config
from services.chat_service import chat_stream_advanced, _load_soul_memory, _get_system_context, _get_conversation_history

import requests
import time
import json
import threading
from datetime import datetime, timezone

# 连接超时设置（秒）
CONNECTION_TIMEOUT = 300  # 5 分钟无活动自动断开
ACTIVE_CONNECTIONS: Dict[str, Dict[str, Any]] = {}  # 存储活跃连接


def init_socketio(app) -> SocketIO:
    """
    初始化 SocketIO
    
    Args:
        app: Flask 应用实例
    
    Returns:
        SocketIO 实例
    """
    socketio = SocketIO(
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

    @socketio.on('connect')
    def handle_connect() -> bool:
        """处理客户端连接"""
        user_id = session.get('user_id') if session else None
        
        ACTIVE_CONNECTIONS[request.sid] = {
            'user_id': user_id,
            'last_active': time.time(),
            'session_id': None
        }
        
        logger.info(f"客户端连接 - SID: {request.sid}, 用户 ID: {user_id}")
        emit('connected', {'sid': request.sid, 'message': '连接成功'})
        return True

    @socketio.on('disconnect')
    def handle_disconnect():
        """处理客户端断开"""
        if request.sid in ACTIVE_CONNECTIONS:
            user_id = ACTIVE_CONNECTIONS[request.sid]['user_id']
            del ACTIVE_CONNECTIONS[request.sid]
            logger.info(f"客户端断开 - SID: {request.sid}, 用户：{user_id}")

    @socketio.on('chat:message')
    def handle_chat_message(data: Dict[str, Any]):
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
            # 创建或获取会话
            if not session_id:
                chat_session = ChatSession(model_id=model_id)
                db.session.add(chat_session)
                db.session.commit()
                session_id = chat_session.id
                logger.info(f"创建新会话：{session_id}")
            else:
                chat_session = ChatSession.query.get(session_id)
                if not chat_session:
                    emit('error', {'message': '会话不存在'})
                    return

            ACTIVE_CONNECTIONS[sid]['session_id'] = session_id

            # 保存用户消息
            user_msg = ChatMessage(
                session_id=session_id,
                model_id=model_id,
                role='user',
                content=message
            )
            db.session.add(user_msg)
            db.session.commit()
            temp_user_msg_id = user_msg.id

            logger.info(f"用户消息已保存 - 会话：{session_id}, 消息 ID: {temp_user_msg_id}")

            # 发送确认
            emit('message:saved', {
                'role': 'user',
                'content': message,
                'session_id': session_id,
                'message_id': temp_user_msg_id
            })

            logger.info(f"WebSocket 流式聊天请求 - 模型：{model.name}, 会话：{session_id}, 模式：{chat_mode}")

            # 用于存储工具调用信息，以便在收到结果后继续对话
            pending_tool_calls = {}
            original_messages = []
            ai_tool_calls = []

            # 使用流式聊天服务（启用等待工具结果模式）
            for event in chat_stream_advanced(
                model_id=model_id,
                message=message,
                chat_mode=chat_mode,
                session_id=session_id,
                enable_tools=True,
                enable_memory=True,
                wait_for_tool_result=True  # 启用等待前端返回工具结果
            ):
                event_type = event.get('type')
                
                if event_type == 'start':
                    emit('response:start', {
                        'session_id': session_id,
                        'model': event.get('model')
                    })
                
                elif event_type == 'chunk':
                    emit('response:chunk', {
                        'content': event.get('content'),
                        'session_id': session_id,
                        'chunk_id': event.get('chunk_id')
                    })
                
                elif event_type == 'tool_result_needed':
                    # AI 需要调用工具，等待前端执行
                    tool_calls = event.get('tool_calls', [])
                    message_id = event.get('message_id')
                    
                    # 保存工具调用信息
                    for tool_call in tool_calls:
                        call_id = tool_call.get('call_id')
                        pending_tool_calls[call_id] = {
                            'tool_name': tool_call.get('tool_name'),
                            'arguments': tool_call.get('arguments'),
                            'message_id': message_id
                        }
                        ai_tool_calls.append({
                            'id': call_id,
                            'function': {
                                'name': tool_call.get('tool_name'),
                                'arguments': json.dumps(tool_call.get('arguments', {}))
                            }
                        })
                    
                    # 保存原始消息用于后续对话
                    original_messages = event.get('original_messages', [])
                    
                    # 发送工具调用事件给前端
                    logger.info(f"AI 请求调用工具 - 会话：{session_id}, 工具数量：{len(tool_calls)}")
                    for tool_call in tool_calls:
                        emit('tool:call', {
                            'call_id': tool_call.get('call_id'),
                            'tool_name': tool_call.get('tool_name'),
                            'arguments': tool_call.get('arguments'),
                            'session_id': session_id
                        })
                    
                    # 注意：这里生成器已返回，等待前端通过 tool:result 返回结果
                
                elif event_type == 'complete':
                    elapsed_time = time.time() - ACTIVE_CONNECTIONS[sid]['last_active']
                    emit('response:complete', {
                        'session_id': session_id,
                        'content': event.get('content'),
                        'message_id': event.get('message_id'),
                        'chunk_count': event.get('chunk_count'),
                        'elapsed_time': elapsed_time
                    })
                
                elif event_type == 'tool_result':
                    # 后端自动执行工具的结果（兼容模式）
                    emit('tool:executed', {
                        'call_id': event.get('call_id'),
                        'tool_name': event.get('tool_name'),
                        'result': event.get('result'),
                        'success': event.get('success'),
                        'session_id': session_id
                    })
                
                elif event_type == 'error':
                    emit('error', {
                        'message': event.get('error'),
                        'session_id': session_id
                    })

            # 存储上下文信息用于后续工具结果处理
            if pending_tool_calls:
                ACTIVE_CONNECTIONS[sid]['pending_tool_calls'] = pending_tool_calls
                ACTIVE_CONNECTIONS[sid]['ai_tool_calls'] = ai_tool_calls
                ACTIVE_CONNECTIONS[sid]['chat_context'] = {
                    'model_id': model_id,
                    'session_id': session_id
                }

        except Exception as e:
            logger.error(f"处理消息时出错 - 会话：{session_id}, 错误：{str(e)}", exc_info=True)
            emit('error', {'message': f'处理失败：{str(e)}', 'session_id': session_id})

    @socketio.on('tool:result')
    def handle_tool_result(data: Dict[str, Any]):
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
        session_id = data.get('session_id')

        logger.info(f"收到工具执行结果 - 工具：{tool_name}, 会话：{session_id}, 调用 ID: {call_id}, 成功：{success}")

        try:
            # 获取存储的上下文信息
            pending_tool_calls = ACTIVE_CONNECTIONS[sid].get('pending_tool_calls', {})
            ai_tool_calls = ACTIVE_CONNECTIONS[sid].get('ai_tool_calls', [])
            chat_context = ACTIVE_CONNECTIONS[sid].get('chat_context', {})

            if not chat_context:
                logger.warning(f"未找到聊天上下文 - SID: {sid}")
                emit('error', {'message': '未找到聊天上下文', 'session_id': session_id})
                return

            model_id = chat_context.get('model_id')
            session_id = chat_context.get('session_id')

            # 发送工具执行结果通知给前端
            emit('tool:executed', {
                'call_id': call_id,
                'tool_name': tool_name,
                'result': result,
                'success': success,
                'session_id': session_id
            })

            # 从待处理列表中移除已完成的工具调用
            if call_id in pending_tool_calls:
                del pending_tool_calls[call_id]
                ACTIVE_CONNECTIONS[sid]['pending_tool_calls'] = pending_tool_calls

            # 如果所有工具调用都已完成，继续与 AI 对话
            if not pending_tool_calls:
                logger.info(f"所有工具调用完成，继续 AI 对话 - 会话：{session_id}")

                # 获取历史消息
                history_messages = _get_conversation_history(
                    session_id=session_id,
                    limit=20
                )

                # 构建消息列表（包含工具调用和结果）
                messages = []
                
                # 添加系统消息
                soul_memory = _load_soul_memory()
                if soul_memory:
                    messages.append({
                        'role': 'system',
                        'content': f"# AI 灵魂记忆\n\n{soul_memory}"
                    })
                
                messages.append({
                    'role': 'system',
                    'content': _get_system_context()
                })
                
                messages.extend(history_messages)

                # 添加工具调用消息
                if ai_tool_calls:
                    tool_call_msg = {
                        'role': 'assistant',
                        'content': None,
                        'tool_calls': ai_tool_calls
                    }
                    messages.append(tool_call_msg)

                # 添加工具结果消息
                tool_result_msg = {
                    'role': 'tool',
                    'tool_call_id': call_id,
                    'content': json.dumps(result, ensure_ascii=False) if not isinstance(result, str) else result
                }
                messages.append(tool_result_msg)

                # 调用 AI 模型处理工具结果
                model = AIModel.query.get(model_id)
                if not model:
                    emit('error', {'message': '模型不存在', 'session_id': session_id})
                    return

                api_base = model.api_base or 'https://api.openai.com/v1'
                headers = {
                    'Content-Type': 'application/json',
                    'Authorization': f'Bearer {model.api_key}'
                }

                payload = {
                    'model': model.name,
                    'messages': messages,
                    'max_tokens': 4096,
                    'temperature': 0.7,
                    'stream': True,
                    'stream_options': {'include_usage': True}
                }

                logger.info(f"发送工具结果给 AI - 会话：{session_id}")

                # 发送流式请求
                response = requests.post(
                    f'{api_base}/chat/completions',
                    headers=headers,
                    json=payload,
                    timeout=120,
                    stream=True
                )

                if response.status_code == 200:
                    full_response = ""
                    chunk_count = 0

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
                                content = delta.get('content', '')

                                if content:
                                    full_response += content
                                    chunk_count += 1

                                    emit('response:chunk', {
                                        'content': content,
                                        'session_id': session_id,
                                        'chunk_id': chunk_count
                                    })

                            except json.JSONDecodeError:
                                continue
                            except Exception:
                                continue

                    # 保存 AI 响应
                    if full_response:
                        ai_msg = ChatMessage(
                            session_id=session_id,
                            model_id=model_id,
                            role='assistant',
                            content=full_response
                        )
                        db.session.add(ai_msg)

                        if chat_session:
                            chat_session.updated_at = datetime.now(timezone.utc)
                            db.session.commit()

                        logger.info(f"AI 响应已保存 - 会话：{session_id}, 消息 ID: {ai_msg.id}")

                        emit('response:complete', {
                            'session_id': session_id,
                            'content': full_response,
                            'message_id': ai_msg.id,
                            'chunk_count': chunk_count
                        })

                        # 清理上下文
                        if 'pending_tool_calls' in ACTIVE_CONNECTIONS[sid]:
                            del ACTIVE_CONNECTIONS[sid]['pending_tool_calls']
                        if 'ai_tool_calls' in ACTIVE_CONNECTIONS[sid]:
                            del ACTIVE_CONNECTIONS[sid]['ai_tool_calls']
                        if 'chat_context' in ACTIVE_CONNECTIONS[sid]:
                            del ACTIVE_CONNECTIONS[sid]['chat_context']

                else:
                    try:
                        error_data = response.json()
                        error_msg = error_data.get('error', {}).get('message', '未知错误')
                    except Exception:
                        error_msg = f'HTTP {response.status_code}'

                    logger.error(f"AI 处理工具结果失败 - 会话：{session_id}, 错误：{error_msg}")
                    emit('error', {'message': f'AI 处理失败：{error_msg}', 'session_id': session_id})

        except Exception as e:
            logger.error(f"处理工具结果时出错 - 会话：{session_id}, 错误：{str(e)}", exc_info=True)
            emit('error', {'message': f'处理失败：{str(e)}', 'session_id': session_id})

    @socketio.on('ping')
    def handle_ping():
        """处理心跳"""
        sid = request.sid
        if sid in ACTIVE_CONNECTIONS:
            ACTIVE_CONNECTIONS[sid]['last_active'] = time.time()
            emit('pong', {'timestamp': time.time(), 'sid': sid})

    # 启动连接清理任务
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
                    socketio.disconnect(sid)
                except Exception:
                    pass
                if sid in ACTIVE_CONNECTIONS:
                    del ACTIVE_CONNECTIONS[sid]
            
            time.sleep(60)
    
    cleanup_thread = threading.Thread(target=cleanup_inactive_connections, daemon=True)
    cleanup_thread.start()

    return socketio
