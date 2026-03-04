"""
聊天 API 模块
处理聊天会话和消息
"""
from typing import Any, Dict, Optional, List
from datetime import datetime, timezone
from flask import Blueprint, request, jsonify

from app.models.ai_model import AIModel, ChatMessage, ChatSession
from app.models.base import db
from utils.decorators import login_required
from utils.logger import logger
from app.managers.tool_manager import ToolManager, KnowledgeManager

import requests

chat_bp = Blueprint('chat', __name__)


def _build_tool_descriptions(frequent_tools: List, infrequent_tools: List[Dict]) -> str:
    """
    构建工具描述文本用于 AI 上下文
    
    Args:
        frequent_tools: 常用工具列表
        infrequent_tools: 不常用工具列表
        
    Returns:
        工具描述文本
    """
    tool_desc = []
    
    # 常用工具
    for tool in frequent_tools:
        desc = f"- {tool.name}: {tool.description or '无描述'}"
        tool_desc.append(desc)
    
    # 不常用工具（从向量数据库检索）
    for tool in infrequent_tools:
        desc = f"- {tool.get('name', 'unknown')}: {tool.get('description', '无描述')}"
        tool_desc.append(desc)
    
    return "\n".join(tool_desc) if tool_desc else "无可用工具"


def _build_knowledge_context(knowledge_list: List[Dict]) -> str:
    """
    构建知识上下文文本
    
    Args:
        knowledge_list: 知识列表
        
    Returns:
        知识上下文文本
    """
    if not knowledge_list:
        return "无相关知识"
    
    knowledge_text = []
    for knowledge in knowledge_list:
        text = f"## {knowledge.get('title', '无标题')}\n{knowledge.get('content', '无内容')}"
        knowledge_text.append(text)
    
    return "\n\n".join(knowledge_text)


def _get_relevant_context(user_message: str) -> tuple:
    """
    获取相关的工具和知识
    
    Args:
        user_message: 用户消息
        
    Returns:
        (tool_context, knowledge_context, used_tools, used_knowledge)
    """
    # 获取常用工具和相关的不常用工具
    frequent_tools, infrequent_tools = ToolManager.get_all_tools_for_context(
        query=user_message,
        limit=5
    )
    
    # 获取相关知识
    relevant_knowledge = KnowledgeManager.get_relevant_knowledge(
        query=user_message,
        limit=3
    )
    
    # 构建工具上下文
    tool_context = _build_tool_descriptions(frequent_tools, infrequent_tools)
    
    # 构建知识上下文
    knowledge_context = _build_knowledge_context(relevant_knowledge)
    
    # 记录使用的工具和知识
    used_tools = [
        {'name': tool.name, 'is_frequent': True} 
        for tool in frequent_tools
    ] + [
        {'name': tool.get('name', 'unknown'), 'is_frequent': False, 'source': 'vector_db'} 
        for tool in infrequent_tools
    ]
    
    used_knowledge = [
        {'title': k.get('title', 'unknown'), 'category': k.get('category', '')} 
        for k in relevant_knowledge
    ]
    
    return tool_context, knowledge_context, used_tools, used_knowledge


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
            'message_count': len(s.messages)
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
    """发送消息并与 AI 模型对话"""
    data = request.get_json()

    if not data:
        return jsonify({'error': '请求数据不能为空'}), 400

    session_id: Optional[int] = data.get('session_id')
    user_message = data.get('message', '').strip()

    model = AIModel.query.get(model_id)
    if not model:
        return jsonify({'error': '模型不存在'}), 404

    if not user_message:
        return jsonify({'error': '消息内容不能为空'}), 400

    # 创建或获取会话
    if not session_id:
        chat_session = ChatSession(model_id=model_id)
        db.session.add(chat_session)
        db.session.commit()
        session_id = chat_session.id
        logger.info(f"创建新会话：{session_id}")
        _summarize_session_title(model, chat_session, user_message)
    else:
        chat_session = ChatSession.query.get(session_id)
        if not chat_session or chat_session.model_id != model_id:
            return jsonify({'error': '会话不存在或不属于该模型'}), 404

        if not chat_session.title:
            _summarize_session_title(model, chat_session, user_message)

    # 保存用户消息
    user_msg = ChatMessage(
        session_id=session_id,
        model_id=model_id,
        role='user',
        content=user_message
    )
    db.session.add(user_msg)
    db.session.commit()

    # 获取相关的工具和知识
    tool_context, knowledge_context, used_tools, used_knowledge = _get_relevant_context(user_message)

    # 获取聊天历史（最近 20 条）
    recent_messages = ChatMessage.query.filter_by(
        session_id=session_id
    ).order_by(ChatMessage.created_at.desc()).limit(20).all()
    recent_messages.reverse()

    messages = [{'role': msg.role, 'content': msg.content} for msg in recent_messages]

    # 构建系统消息，包含工具和知识上下文
    system_content = f"""You are a helpful AI assistant.

## Available Tools:
{tool_context}

## Relevant Knowledge:
{knowledge_context}

Use the tools and knowledge above to help answer the user's questions.
"""

    # 在消息列表开头插入系统消息
    messages.insert(0, {'role': 'system', 'content': system_content})

    # 调用 AI 模型 API
    api_base = model.api_base or 'https://api.openai.com/v1'
    headers = {
        'Content-Type': 'application/json',
        'Authorization': f'Bearer {model.api_key}'
    }

    payload = {
        'model': model.name,
        'messages': messages,
        'max_tokens': 2048
    }

    try:
        # 记录 AI 请求，包含使用的工具和知识
        logger.info(f"AI 请求 - 模型：{model.name}, 会话：{session_id}")
        logger.info(f"使用的工具：{[t['name'] for t in used_tools]}")
        logger.info(f"使用的知识：{[k['title'] for k in used_knowledge]}")

        response = requests.post(
            f'{api_base}/chat/completions',
            headers=headers,
            json=payload,
            timeout=60
        )

        if response.status_code == 200:
            result = response.json()
            assistant_message = result['choices'][0]['message']['content']

            # 保存 AI 回复
            ai_msg = ChatMessage(
                session_id=session_id,
                model_id=model_id,
                role='assistant',
                content=assistant_message
            )
            db.session.add(ai_msg)

            # 更新会话
            chat_session.updated_at = datetime.now(timezone.utc)
            if not chat_session.title:
                chat_session.title = user_message[:50]

            db.session.commit()

            return jsonify({
                'session_id': session_id,
                'user_message': user_message,
                'ai_response': assistant_message,
                'used_tools': used_tools,
                'used_knowledge': used_knowledge
            }), 200
        else:
            error_msg = response.json().get('error', {}).get('message', '未知错误')
            logger.error(f"AI 响应失败 - 会话：{session_id}, 错误：{error_msg}")
            return jsonify({'error': f'AI 响应失败：{error_msg}'}), 500
            
    except requests.exceptions.Timeout:
        logger.error(f"AI 请求超时 - 会话：{session_id}")
        return jsonify({'error': '请求超时，请重试'}), 408
    except requests.exceptions.RequestException as e:
        logger.error(f"AI 请求失败 - 会话：{session_id}, 错误：{str(e)}")
        return jsonify({'error': f'请求失败：{str(e)}'}), 500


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
