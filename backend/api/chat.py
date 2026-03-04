from flask import Blueprint, request, jsonify, session
from app.models.ai_model import AIModel, ChatMessage
from app.models.base import db
import requests

chat_bp = Blueprint('chat', __name__)


def login_required(f):
    """登录验证装饰器"""
    from functools import wraps
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'error': '请先登录'}), 401
        return f(*args, **kwargs)
    return decorated_function


@chat_bp.route('/chat/<int:model_id>', methods=['GET'])
@login_required
def get_chat_history(model_id):
    """获取指定模型的聊天历史"""
    messages = ChatMessage.query.filter_by(model_id=model_id).order_by(ChatMessage.created_at.asc()).all()
    return jsonify({
        'messages': [msg.to_dict() for msg in messages]
    }), 200


@chat_bp.route('/chat/<int:model_id>', methods=['POST'])
@login_required
def send_message(model_id):
    """发送消息并与 AI 模型对话"""
    model = AIModel.query.get(model_id)
    if not model:
        return jsonify({'error': '模型不存在'}), 404
    
    data = request.get_json()
    user_message = data.get('message', '').strip()
    
    if not user_message:
        return jsonify({'error': '消息内容不能为空'}), 400
    
    # 保存用户消息
    user_msg = ChatMessage(
        model_id=model_id,
        role='user',
        content=user_message
    )
    db.session.add(user_msg)
    db.session.commit()
    
    # 获取聊天历史（最近 20 条）
    recent_messages = ChatMessage.query.filter_by(model_id=model_id).order_by(ChatMessage.created_at.desc()).limit(20).all()
    recent_messages.reverse()
    
    messages = [{'role': msg.role, 'content': msg.content} for msg in recent_messages]
    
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
                model_id=model_id,
                role='assistant',
                content=assistant_message
            )
            db.session.add(ai_msg)
            db.session.commit()
            
            return jsonify({
                'user_message': user_message,
                'ai_response': assistant_message
            }), 200
        else:
            error_msg = response.json().get('error', {}).get('message', '未知错误')
            return jsonify({'error': f'AI 响应失败：{error_msg}'}), 500
            
    except requests.exceptions.Timeout:
        return jsonify({'error': '请求超时，请重试'}), 408
    except requests.exceptions.RequestException as e:
        return jsonify({'error': f'请求失败：{str(e)}'}), 500


@chat_bp.route('/chat/<int:model_id>/clear', methods=['POST'])
@login_required
def clear_chat_history(model_id):
    """清空指定模型的聊天历史"""
    ChatMessage.query.filter_by(model_id=model_id).delete()
    db.session.commit()
    return jsonify({'message': '聊天历史已清空'}), 200


@chat_bp.route('/chat/<int:model_id>/<int:message_id>', methods=['DELETE'])
@login_required
def delete_message(model_id, message_id):
    """删除单条消息"""
    message = ChatMessage.query.filter_by(id=message_id, model_id=model_id).first()
    if not message:
        return jsonify({'error': '消息不存在'}), 404
    
    db.session.delete(message)
    db.session.commit()
    return jsonify({'message': '消息已删除'}), 200
