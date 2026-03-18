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

import requests

chat_bp = Blueprint('chat', __name__)



DEFAULT_SESSIONS_LIMIT = 20
MAX_SESSIONS_LIMIT = 100


@chat_bp.route('/chat/sessions', methods=['GET'])
@login_required
def get_chat_sessions():
    """获取会话列表（分页，统一会话：前端、聊天工具、计划任务）"""
    limit = request.args.get('limit', DEFAULT_SESSIONS_LIMIT, type=int)
    offset = request.args.get('offset', 0, type=int)
    limit = min(max(1, limit), MAX_SESSIONS_LIMIT)
    offset = max(0, offset)

    total = ChatSession.query.count()
    sessions = ChatSession.query.order_by(
        ChatSession.updated_at.desc()
    ).offset(offset).limit(limit).all()

    return jsonify({
        'sessions': [s.to_dict() for s in sessions],
        'total': total,
        'has_more': offset + len(sessions) < total,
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
    from services.chat_service import merge_messages_for_display
    merged = merge_messages_for_display(msg_list)
    return jsonify({
        'session': chat_session.to_dict(),
        'messages': merged
    }), 200


@chat_bp.route('/chat/session', methods=['POST'])
@login_required
def create_session():
    """创建新的聊天会话（使用当前激活的模型）"""
    data = request.get_json()
    
    if not data:
        return jsonify({'error': '请求数据不能为空'}), 400
    
    title = data.get('title', '')
    
    # 从数据库查询当前激活的模型，不使用前端传入的 model_id
    active_model = AIModel.query.filter_by(is_active=True).first()
    if not active_model:
        return jsonify({'error': '请先激活一个 AI 模型'}), 400
    
    chat_session = ChatSession(model_id=active_model.id, title=title if title else None)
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
    from services.chat_service import merge_messages_for_display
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
    """清空所有历史会话（含关联消息）"""
    try:
        # 先删除关联消息，避免外键约束；再删除会话
        ChatMessage.query.filter(ChatMessage.session_id.isnot(None)).delete(synchronize_session=False)
        ChatSession.query.delete(synchronize_session=False)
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
