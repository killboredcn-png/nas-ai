from flask import Blueprint, request, jsonify, session
from app.models.ai_model import AIModel, ChatMessage
from app.models.base import db
from datetime import datetime
import requests

models_bp = Blueprint('models', __name__)


def login_required(f):
    """登录验证装饰器"""
    from functools import wraps
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'error': '请先登录'}), 401
        return f(*args, **kwargs)
    return decorated_function


@models_bp.route('/models', methods=['GET'])
@login_required
def get_models():
    """获取所有模型列表"""
    models = AIModel.query.order_by(AIModel.created_at.desc()).all()
    return jsonify({
        'models': [model.to_dict() for model in models]
    }), 200


@models_bp.route('/models/<int:model_id>', methods=['GET'])
@login_required
def get_model(model_id):
    """获取单个模型详情"""
    model = AIModel.query.get(model_id)
    if not model:
        return jsonify({'error': '模型不存在'}), 404
    return jsonify({'model': model.to_dict()}), 200


@models_bp.route('/models', methods=['POST'])
@login_required
def create_model():
    """创建新模型"""
    data = request.get_json()
    
    name = data.get('name', '').strip()
    provider = data.get('provider', '').strip()
    api_key = data.get('api_key', '').strip()
    api_base = data.get('api_base', '').strip()
    is_active = data.get('is_active', False)
    
    if not name or not provider or not api_key:
        return jsonify({'error': '模型名称、提供商和 API 密钥不能为空'}), 400
    
    # 如果设置为激活，先取消其他模型的激活状态
    if is_active:
        AIModel.query.update({'is_active': False})
    
    model = AIModel(
        name=name,
        provider=provider,
        api_key=api_key,
        api_base=api_base if api_base else None,
        is_active=is_active
    )
    
    db.session.add(model)
    db.session.commit()
    
    return jsonify({'model': model.to_dict(), 'message': '模型添加成功'}), 201


@models_bp.route('/models/<int:model_id>', methods=['PUT'])
@login_required
def update_model(model_id):
    """更新模型"""
    model = AIModel.query.get(model_id)
    if not model:
        return jsonify({'error': '模型不存在'}), 404
    
    data = request.get_json()
    
    if 'name' in data:
        model.name = data['name'].strip()
    if 'provider' in data:
        model.provider = data['provider'].strip()
    if 'api_key' in data:
        model.api_key = data['api_key'].strip()
    if 'api_base' in data:
        model.api_base = data['api_base'].strip() if data['api_base'] else None
    if 'is_active' in data:
        if data['is_active']:
            # 取消其他模型的激活状态
            AIModel.query.filter(AIModel.id != model_id).update({'is_active': False})
        model.is_active = data['is_active']
    
    model.updated_at = datetime.utcnow()
    db.session.commit()
    
    return jsonify({'model': model.to_dict(), 'message': '模型更新成功'}), 200


@models_bp.route('/models/<int:model_id>', methods=['DELETE'])
@login_required
def delete_model(model_id):
    """删除模型"""
    model = AIModel.query.get(model_id)
    if not model:
        return jsonify({'error': '模型不存在'}), 404
    
    # 删除关联的聊天消息
    ChatMessage.query.filter_by(model_id=model_id).delete()
    
    db.session.delete(model)
    db.session.commit()
    
    return jsonify({'message': '模型删除成功'}), 200


@models_bp.route('/models/<int:model_id>/activate', methods=['POST'])
@login_required
def activate_model(model_id):
    """激活模型"""
    model = AIModel.query.get(model_id)
    if not model:
        return jsonify({'error': '模型不存在'}), 404
    
    # 取消所有模型的激活状态
    AIModel.query.update({'is_active': False})
    
    # 激活指定模型
    model.is_active = True
    model.updated_at = datetime.utcnow()
    db.session.commit()
    
    return jsonify({'model': model.to_dict(), 'message': '模型已激活'}), 200


@models_bp.route('/models/active', methods=['GET'])
@login_required
def get_active_model():
    """获取当前激活的模型"""
    model = AIModel.query.filter_by(is_active=True).first()
    if not model:
        return jsonify({'model': None}), 200
    return jsonify({'model': model.to_dict()}), 200


@models_bp.route('/models/<int:model_id>/test', methods=['POST'])
@login_required
def test_model(model_id):
    """测试模型连接"""
    model = AIModel.query.get(model_id)
    if not model:
        return jsonify({'error': '模型不存在'}), 404
    
    # 根据提供商构建请求
    api_base = model.api_base or 'https://api.openai.com/v1'
    headers = {
        'Content-Type': 'application/json',
        'Authorization': f'Bearer {model.api_key}'
    }
    
    # 简单的测试请求
    test_data = {
        'model': model.name,
        'messages': [{'role': 'user', 'content': 'Hi'}],
        'max_tokens': 5
    }
    
    try:
        response = requests.post(
            f'{api_base}/chat/completions',
            headers=headers,
            json=test_data,
            timeout=10
        )
        
        if response.status_code == 200:
            return jsonify({'success': True, 'message': '模型连接测试成功'}), 200
        else:
            error_msg = response.json().get('error', {}).get('message', '未知错误')
            return jsonify({'success': False, 'message': f'测试失败：{error_msg}'}), 400
    except requests.exceptions.Timeout:
        return jsonify({'success': False, 'message': '请求超时，请检查网络或 API 地址'}), 408
    except requests.exceptions.RequestException as e:
        return jsonify({'success': False, 'message': f'请求失败：{str(e)}'}), 500
