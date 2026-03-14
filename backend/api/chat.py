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
from services.chat_service import chat_simple, chat_advanced, merge_messages_for_display

import requests

chat_bp = Blueprint('chat', __name__)



@chat_bp.route('/chat/sessions', methods=['GET'])
@login_required
def get_chat_sessions():
    """获取前端聊天会话列表（排除聊天工具会话）"""
    sessions = ChatSession.query.filter(
        db.or_(ChatSession.source == 'chat', ChatSession.source.is_(None))
    ).order_by(ChatSession.updated_at.desc()).all()
    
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
    
    msg_list = [msg.to_dict() for msg in messages]
    merged = merge_messages_for_display(msg_list)
    return jsonify({
        'session': chat_session.to_dict(),
        'messages': merged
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
    
    msg_list = [msg.to_dict() for msg in messages]
    merged = merge_messages_for_display(msg_list)
    return jsonify({
        'session': chat_session.to_dict(),
        'messages': merged
    }), 200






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
    """清空前端聊天历史会话（不含聊天工具会话）"""
    try:
        ChatSession.query.filter(
            db.or_(ChatSession.source == 'chat', ChatSession.source.is_(None))
        ).delete(synchronize_session=False)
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
