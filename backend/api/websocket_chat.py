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
        """处理聊天消息（流式响应）"""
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
            
            # 获取聊天历史（最近 20 条）
            recent_messages = ChatMessage.query.filter_by(
                session_id=session_id
            ).order_by(ChatMessage.created_at.desc()).limit(20).all()
            recent_messages.reverse()
            
            messages = [{'role': msg.role, 'content': msg.content} for msg in recent_messages]
            
            # 调用 AI 模型 API（流式）
            api_base = model.api_base or 'https://api.openai.com/v1'
            headers = {
                'Content-Type': 'application/json',
                'Authorization': f'Bearer {model.api_key}'
            }
            
            payload = {
                'model': model.name,
                'messages': messages,
                'max_tokens': 4096,
                'stream': True,
                'stream_options': {'include_usage': True}
            }
            
            logger.info(f"AI 流式请求 - 模型：{model.name}, 会话：{session_id}")
            
            # 发送流式请求
            full_response = ""
            tool_calls = []
            chunk_count = 0
            first_chunk_time: Optional[float] = None
            
            response = requests.post(
                f'{api_base}/chat/completions',
                headers=headers,
                json=payload,
                timeout=120,
                stream=True
            )
            
            if response.status_code == 200:
                emit('response:start', {
                    'session_id': session_id,
                    'model': model.name
                })
                
                # 处理流式响应
                for line in response.iter_lines():
                    if line:
                        line = line.decode('utf-8')
                        
                        if not line.startswith('data: '):
                            continue
                        
                        data_str = line[6:]
                        
                        if data_str.strip() == '[DONE]':
                            logger.info(f"流式响应完成 - 会话：{session_id}, 总块数：{chunk_count}")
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
                                tool_calls.extend(delta['tool_calls'])
                            
                            content = delta.get('content', '')
                            if content:
                                if first_chunk_time is None:
                                    first_chunk_time = time.time()
                                    latency = first_chunk_time - ACTIVE_CONNECTIONS[sid]['last_active']
                                    logger.info(f"收到第一个响应块 - 会话：{session_id}, 延迟：{latency:.2f}s")
                                
                                full_response += content
                                chunk_count += 1
                                
                                emit('response:chunk', {
                                    'content': content,
                                    'session_id': session_id,
                                    'chunk_id': chunk_count
                                })
                        
                        except json.JSONDecodeError as e:
                            logger.warning(f"JSON 解析失败 - 会话：{session_id}, 错误：{e}")
                            continue
                        except Exception as e:
                            logger.error(f"处理响应块失败 - 会话：{session_id}, 错误：{e}")
                            continue
                
                # 保存完整响应
                if full_response:
                    ai_msg = ChatMessage(
                        session_id=session_id,
                        model_id=model_id,
                        role='assistant',
                        content=full_response
                    )
                    db.session.add(ai_msg)
                    
                    chat_session.updated_at = datetime.now(timezone.utc)
                    if not chat_session.title:
                        chat_session.title = message[:50]
                    
                    db.session.commit()
                    
                    elapsed_time = time.time() - first_chunk_time if first_chunk_time else 0
                    logger.info(
                        f"AI 响应完成 - 会话：{session_id}, "
                        f"消息 ID: {ai_msg.id}, "
                        f"长度：{len(full_response)}, "
                        f"块数：{chunk_count}, "
                        f"耗时：{elapsed_time:.2f}s"
                    )
                    
                    emit('response:complete', {
                        'session_id': session_id,
                        'content': full_response,
                        'message_id': ai_msg.id,
                        'chunk_count': chunk_count,
                        'elapsed_time': elapsed_time
                    })
                    
                    if tool_calls:
                        handle_tool_calls(socketio, tool_calls, model, session_id, sid)
                else:
                    logger.warning(f"AI 响应为空 - 会话：{session_id}")
                    emit('error', {'message': 'AI 返回空响应', 'session_id': session_id})
            
            else:
                try:
                    error_data = response.json()
                    error_msg = error_data.get('error', {}).get('message', '未知错误')
                except Exception:
                    error_msg = f'HTTP {response.status_code}'
                
                logger.error(f"AI 响应失败 - 会话：{session_id}, 错误：{error_msg}")
                emit('error', {'message': f'AI 响应失败：{error_msg}', 'session_id': session_id})
        
        except requests.exceptions.Timeout:
            logger.error(f"AI 请求超时 - 会话：{session_id}")
            emit('error', {'message': '请求超时，请重试', 'session_id': session_id})
        except requests.exceptions.RequestException as e:
            logger.error(f"AI 请求失败 - 会话：{session_id}, 错误：{str(e)}")
            emit('error', {'message': f'请求失败：{str(e)}', 'session_id': session_id})
        except Exception as e:
            logger.error(f"处理消息时出错 - 会话：{session_id}, 错误：{str(e)}", exc_info=True)
            emit('error', {'message': f'处理失败：{str(e)}', 'session_id': session_id})

    @socketio.on('tool:result')
    def handle_tool_result(data: Dict[str, Any]):
        """处理工具执行结果"""
        sid = request.sid
        if sid not in ACTIVE_CONNECTIONS:
            emit('error', {'message': '连接已过期'})
            return
        
        ACTIVE_CONNECTIONS[sid]['last_active'] = time.time()
        
        tool_name = data.get('tool_name')
        result = data.get('result')
        call_id = data.get('call_id')
        session_id = data.get('session_id')
        
        logger.info(f"工具执行结果 - 工具：{tool_name}, 会话：{session_id}")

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


def handle_tool_calls(
    socketio: SocketIO,
    tool_calls: List[Dict[str, Any]],
    model: AIModel,
    session_id: int,
    sid: str
):
    """
    处理 AI 工具调用
    
    Args:
        socketio: SocketIO 实例
        tool_calls: 工具调用列表
        model: AI 模型实例
        session_id: 会话 ID
        sid: 连接 SID
    """
    for tool_call in tool_calls:
        tool_name = tool_call.get('function', {}).get('name', 'unknown')
        tool_args = tool_call.get('function', {}).get('arguments', '{}')
        call_id = tool_call.get('id', 'unknown')
        
        logger.info(f"AI 请求调用工具 - 会话：{session_id}, 工具：{tool_name}")
        
        try:
            socketio.emit('tool:call', {
                'call_id': call_id,
                'tool_name': tool_name,
                'arguments': tool_args if isinstance(tool_args, dict) else (
                    json.loads(tool_args) if tool_args else {}
                ),
                'session_id': session_id
            })
        except Exception as e:
            logger.error(f"发送工具调用事件失败 - 会话：{session_id}, 错误：{e}")
