"""
WebSocket 聊天模块
处理实时聊天通信
"""
from typing import Any, Dict, List, Optional
from flask import session, request
from flask_socketio import SocketIO, emit
from app.models.ai_model import AIModel, ChatSession, ChatMessage
from app.models.base import db
from app.tools import get_all_tools, get_tool
from utils.logger import logger
from config import Config
from services.chat_service import chat_stream_advanced, _load_soul_memory, _get_system_context, _get_conversation_history, _save_message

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

            # 发送确认
            emit('message:saved', {
                'role': 'user',
                'content': message,
                'session_id': session_id
            })

            logger.info(f"WebSocket 流式聊天请求 - 模型：{model.name}, 会话：{session_id}, 模式：{chat_mode}")

            # 使用流式聊天服务（后端自动执行工具）
            for event in chat_stream_advanced(
                model_id=model_id,
                message=message,
                chat_mode=chat_mode,
                session_id=session_id,
                enable_tools=True,
                enable_memory=True,
                wait_for_tool_result=False  # 后端自动执行工具，不等待前端
            ):
                event_type = event.get('type')
                
                if event_type == 'start':
                    # 发送用户消息保存确认
                    emit('message:saved', {
                        'role': 'user',
                        'content': message,
                        'session_id': session_id,
                        'message_id': event.get('message_id')
                    })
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
                
                elif event_type == 'tool_call':
                    # AI 开始调用工具，通知前端显示"正在调用"状态
                    logger.info(f"发送 tool:call 事件给前端 - 工具：{event.get('tool_name')}, call_id: {event.get('call_id')}")
                    emit('tool:call', {
                        'call_id': event.get('call_id'),
                        'tool_name': event.get('tool_name'),
                        'arguments': event.get('arguments'),
                        'session_id': session_id
                    })
                
                elif event_type == 'tool_result':
                    # 后端执行工具的结果，发送给前端显示
                    logger.info(f"发送 tool:executed 事件给前端 - 工具：{event.get('tool_name')}, 成功：{event.get('success')}")
                    emit('tool:executed', {
                        'call_id': event.get('call_id'),
                        'tool_name': event.get('tool_name'),
                        'result': event.get('result'),
                        'success': event.get('success'),
                        'session_id': session_id
                    })
                
                elif event_type == 'complete':
                    elapsed_time = time.time() - ACTIVE_CONNECTIONS[sid]['last_active']
                    emit('response:complete', {
                        'session_id': session_id,
                        'content': event.get('content'),
                        'message_id': event.get('message_id'),
                        'chunk_count': event.get('chunk_count'),
                        'elapsed_time': elapsed_time
                    })
                
                elif event_type == 'error':
                    emit('error', {
                        'message': event.get('error'),
                        'session_id': session_id
                    })

        except Exception as e:
            logger.error(f"处理消息时出错 - 会话：{session_id}, 错误：{str(e)}", exc_info=True)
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
