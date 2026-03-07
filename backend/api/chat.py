"""
聊天 API 模块
处理聊天会话和消息
"""
from typing import Any, Dict, Optional, List
from datetime import datetime, timezone
from flask import Blueprint, request, jsonify

from app.models.ai_model import AIModel
from app.models.chat_message import ChatMessage
from app.models.chat_session import ChatSession
from app.models.base import db
from utils.decorators import login_required
from utils.logger import logger
from services.chat_service import chat_simple, chat_advanced

import requests

chat_bp = Blueprint('chat', __name__)


def _summarize_session_title(model: AIModel, chat_session: ChatSession, user_message: str) -> None:
    """
    使用 AI 自动总结会话标题
    
    Args:
        model: AI 模型实例
        chat_session: 聊天会话实例
        user_message: 用户消息
    """
    try:
        api_base = model.api_base or 'https://api.openai.com/v1'
        headers = {
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {model.api_key}'
        }
        
        payload = {
            'model': model.name,
            'messages': [
                {
                    'role': 'system', 
                    'content': 'You are a title summarizer. Summarize the user\'s message into a short title (max 20 characters). Respond with ONLY the title, no quotes or explanations.'
                },
                {
                    'role': 'user', 
                    'content': f'Please summarize this message into a short title: {user_message}'
                }
            ],
            'max_tokens': 30,
            'temperature': 0.3
        }
        
        logger.debug(f"AI 会话标题总结请求 - 会话：{chat_session.id}")
        
        response = requests.post(
            f'{api_base}/chat/completions',
            headers=headers,
            json=payload,
            timeout=10
        )
        
        if response.ok:
            result = response.json()
            title = result['choices'][0]['message']['content'].strip().strip('"\'')
            # 限制标题长度
            chat_session.title = title[:50] if len(title) > 50 else title
            db.session.commit()
            logger.info(f"会话 {chat_session.id} 标题已更新：{chat_session.title}")
            return
    
    except Exception as e:
        logger.warning(f"总结会话标题失败：{e}")
    
    # 失败时使用用户消息的前 20 个字作为标题
    chat_session.title = user_message[:20]
    db.session.commit()


@chat_bp.route('/chat/sessions', methods=['GET'])
@login_required
def get_chat_sessions():
    """获取所有聊天会话列表"""
    sessions = ChatSession.query.order_by(ChatSession.updated_at.desc()).all()
    
    return jsonify({
        'sessions': [{
            'id': s.id,
            'model_id': s.model_id,
            'model_name': s.model.name if s.model else None,
            'title': s.title or f'会话 {s.id}',
            'created_at': s.created_at.isoformat() if s.created_at else None,
            'updated_at': s.updated_at.isoformat() if s.updated_at else None,
            'message_count': s.messages.count()
        } for s in sessions]
    }), 200


@chat_bp.route('/chat/session/<int:session_id>', methods=['GET'])
@login_required
def get_session_messages(session_id: int):
    """获取指定会话的聊天历史"""
    chat_session = ChatSession.query.get(session_id)
    if not chat_session:
        return jsonify({'error': '会话不存在'}), 404
    
    messages = ChatMessage.query.filter_by(
        session_id=session_id
    ).order_by(ChatMessage.created_at.asc()).all()
    
    return jsonify({
        'session': chat_session.to_dict(),
        'messages': [msg.to_dict() for msg in messages]
    }), 200


@chat_bp.route('/chat/session', methods=['POST'])
@login_required
def create_session():
    """创建新的聊天会话"""
    data = request.get_json()
    
    if not data:
        return jsonify({'error': '请求数据不能为空'}), 400
    
    model_id = data.get('model_id')
    title = data.get('title', '')
    
    if not model_id:
        return jsonify({'error': '模型 ID 不能为空'}), 400
    
    model = AIModel.query.get(model_id)
    if not model:
        return jsonify({'error': '模型不存在'}), 404
    
    chat_session = ChatSession(model_id=model_id, title=title if title else None)
    db.session.add(chat_session)
    db.session.commit()
    
    return jsonify({
        'session': chat_session.to_dict(),
        'messages': []
    }), 201


@chat_bp.route('/chat/<int:model_id>', methods=['GET'])
@login_required
def get_model_chat_history(model_id: int):
    """获取指定模型的最新聊天历史（兼容旧接口）"""
    chat_session = ChatSession.query.filter_by(
        model_id=model_id
    ).order_by(ChatSession.updated_at.desc()).first()
    
    if not chat_session:
        return jsonify({'messages': []}), 200
    
    messages = ChatMessage.query.filter_by(
        session_id=chat_session.id
    ).order_by(ChatMessage.created_at.asc()).all()
    
    return jsonify({
        'session': chat_session.to_dict(),
        'messages': [msg.to_dict() for msg in messages]
    }), 200


@chat_bp.route('/chat/<int:model_id>', methods=['POST'])
@login_required
def send_message(model_id: int):
    """发送消息并与 AI 模型对话（使用高级聊天模式）"""
    data = request.get_json()

    if not data:
        return jsonify({'error': '请求数据不能为空'}), 400

    session_id: Optional[int] = data.get('session_id')
    user_message = data.get('message', '').strip()
    chat_mode = data.get('chat_mode', 'chat')  # 'chat' or 'task'

    model = AIModel.query.get(model_id)
    if not model:
        return jsonify({'error': '模型不存在'}), 404

    if not user_message:
        return jsonify({'error': '消息内容不能为空'}), 400

    # 使用高级聊天服务
    result = chat_advanced(
        model_id=model_id,
        message=user_message,
        chat_mode=chat_mode,
        session_id=session_id,
        enable_tools=True,
        enable_memory=True
    )

    if result['success']:
        return jsonify({
            'session_id': result['session_id'],
            'user_message': user_message,
            'ai_response': result['response'],
            'message_id': result.get('message_id'),
            'ai_message_id': result.get('ai_message_id'),
            'tool_calls': result.get('tool_calls')
        }), 200
    else:
        logger.error(f"聊天失败：{result.get('error')}")
        return jsonify({'error': result.get('error', '未知错误')}), 500


@chat_bp.route('/chat/simple/<int:model_id>', methods=['POST'])
@login_required
def send_simple_message(model_id: int):
    """发送简单消息（不带记忆和工具）"""
    data = request.get_json()

    if not data:
        return jsonify({'error': '请求数据不能为空'}), 400

    user_message = data.get('message', '').strip()

    model = AIModel.query.get(model_id)
    if not model:
        return jsonify({'error': '模型不存在'}), 404

    if not user_message:
        return jsonify({'error': '消息内容不能为空'}), 400

    # 使用简单聊天服务
    result = chat_simple(
        model_id=model_id,
        message=user_message
    )

    if result['success']:
        return jsonify({
            'response': result['response']
        }), 200
    else:
        logger.error(f"简单聊天失败：{result.get('error')}")
        return jsonify({'error': result.get('error', '未知错误')}), 500


@chat_bp.route('/chat/session/<int:session_id>', methods=['DELETE'])
@login_required
def delete_session(session_id: int):
    """删除指定会话"""
    chat_session = ChatSession.query.get(session_id)
    if not chat_session:
        return jsonify({'error': '会话不存在'}), 404
    
    db.session.delete(chat_session)
    db.session.commit()
    
    return jsonify({'message': '会话已删除'}), 200


@chat_bp.route('/chat/sessions', methods=['DELETE'])
@login_required
def delete_all_sessions():
    """清空所有历史会话"""
    try:
        # 删除所有会话（cascade 会自动删除关联的消息）
        ChatSession.query.delete()
        db.session.commit()
        
        return jsonify({'message': '已清空所有历史会话'}), 200
    except Exception as e:
        logger.error(f'清空历史会话失败：{e}')
        db.session.rollback()
        return jsonify({'error': '清空失败，请重试'}), 500


@chat_bp.route('/chat/<int:model_id>/<int:message_id>', methods=['DELETE'])
@login_required
def delete_message(model_id: int, message_id: int):
    """删除单条消息"""
    message = ChatMessage.query.filter_by(id=message_id, model_id=model_id).first()
    if not message:
        return jsonify({'error': '消息不存在'}), 404
    
    db.session.delete(message)
    db.session.commit()
    
    return jsonify({'message': '消息已删除'}), 200
