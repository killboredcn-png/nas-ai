"""
AI 模型管理 API 模块
处理模型的增删改查和测试
"""
from typing import Any, Dict, Tuple
from datetime import datetime, timezone
from flask import Blueprint, request, jsonify

from app.models.ai_model import AIModel
from app.models.chat_message import ChatMessage
from app.models.base import db
from utils.decorators import login_required
from utils.logger import logger
from utils.errors import NotFoundError, ValidationError

import requests

models_bp = Blueprint('models', __name__)


def _validate_model_data(data: Dict[str, Any], required: bool = False) -> Tuple[str, str, str]:
    """验证模型数据"""
    name = data.get('name', '').strip() if data.get('name') else ''
    provider = data.get('provider', '').strip() if data.get('provider') else ''
    api_key = data.get('api_key', '').strip() if data.get('api_key') else ''
    
    if required and not all([name, provider, api_key]):
        raise ValidationError('模型名称、提供商和 API 密钥不能为空')
    
    return name, provider, api_key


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
def get_model(model_id: int):
    """获取单个模型详情"""
    model = AIModel.query.get(model_id)
    if not model:
        raise NotFoundError('模型不存在')
    return jsonify({'model': model.to_dict()}), 200


@models_bp.route('/models', methods=['POST'])
@login_required
def create_model():
    """创建新模型"""
    data = request.get_json()
    
    if not data:
        raise ValidationError('请求数据不能为空')
    
    name, provider, api_key = _validate_model_data(data, required=True)
    api_base = data.get('api_base', '').strip() if data.get('api_base') else None
    is_active = data.get('is_active', False)
    
    # 如果设置为激活，先取消其他模型的激活状态
    if is_active:
        AIModel.query.update({'is_active': False})
    
    model = AIModel(
        name=name,
        provider=provider,
        api_key=api_key,
        api_base=api_base,
        is_active=is_active
    )
    
    db.session.add(model)
    db.session.commit()
    
    return jsonify({'model': model.to_dict(), 'message': '模型添加成功'}), 201


@models_bp.route('/models/<int:model_id>', methods=['PUT'])
@login_required
def update_model(model_id: int):
    """更新模型"""
    model = AIModel.query.get(model_id)
    if not model:
        raise NotFoundError('模型不存在')
    
    data = request.get_json()
    if not data:
        raise ValidationError('请求数据不能为空')
    
    # 更新字段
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
            AIModel.query.filter(AIModel.id != model_id).update({'is_active': False})
        model.is_active = data['is_active']
    
    model.updated_at = datetime.now(timezone.utc)
    db.session.commit()
    
    return jsonify({'model': model.to_dict(), 'message': '模型更新成功'}), 200


@models_bp.route('/models/<int:model_id>', methods=['DELETE'])
@login_required
def delete_model(model_id: int):
    """删除模型"""
    model = AIModel.query.get(model_id)
    if not model:
        raise NotFoundError('模型不存在')
    
    # 删除关联的聊天消息（cascade 会自动处理）
    db.session.delete(model)
    db.session.commit()
    
    return jsonify({'message': '模型删除成功'}), 200


@models_bp.route('/models/<int:model_id>/activate', methods=['POST'])
@login_required
def activate_model(model_id: int):
    """激活模型"""
    model = AIModel.query.get(model_id)
    if not model:
        raise NotFoundError('模型不存在')
    
    # 取消所有模型的激活状态
    AIModel.query.update({'is_active': False})
    
    # 激活指定模型
    model.is_active = True
    model.updated_at = datetime.now(timezone.utc)
    db.session.commit()
    
    return jsonify({'model': model.to_dict(), 'message': '模型已激活'}), 200


@models_bp.route('/models/<int:model_id>/switch', methods=['POST'])
@login_required
def switch_model(model_id: int):
    """切换模型（激活该模型并返回其聊天历史）"""
    model = AIModel.query.get(model_id)
    if not model:
        raise NotFoundError('模型不存在')
    
    # 取消所有模型的激活状态
    AIModel.query.update({'is_active': False})
    
    # 激活指定模型
    model.is_active = True
    model.updated_at = datetime.now(timezone.utc)
    db.session.commit()
    
    # 获取该模型的聊天历史
    messages = ChatMessage.query.filter_by(model_id=model_id).order_by(
        ChatMessage.created_at.asc()
    ).all()
    
    msg_list = [msg.to_dict() for msg in messages]
    from services.chat_service import merge_messages_for_display
    merged = merge_messages_for_display(msg_list)
    return jsonify({
        'model': model.to_dict(),
        'messages': merged,
        'message': '模型已切换'
    }), 200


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
def test_model(model_id: int):
    """测试模型连接"""
    model = AIModel.query.get(model_id)
    if not model:
        raise NotFoundError('模型不存在')
    
    api_base = model.api_base or 'https://api.openai.com/v1'
    headers = {
        'Content-Type': 'application/json',
        'Authorization': f'Bearer {model.api_key}'
    }
    
    test_data = {
        'model': model.name,
        'messages': [{'role': 'user', 'content': 'Hi'}],
        'max_tokens': 5
    }
    
    try:
        logger.info(f"AI 模型测试 - 模型：{model.name}, URL: {api_base}/chat/completions")
        
        response = requests.post(
            f'{api_base}/chat/completions',
            headers=headers,
            json=test_data,
            timeout=10
        )
        
        if response.status_code == 200:
            logger.info(f"AI 模型测试成功 - 模型：{model.name}")
            return jsonify({'success': True, 'message': '模型连接测试成功'}), 200
        else:
            error_msg = response.json().get('error', {}).get('message', '未知错误')
            logger.error(f"AI 模型测试失败 - 模型：{model.name}, 状态码：{response.status_code}, 错误：{error_msg}")
            return jsonify({'success': False, 'message': f'测试失败：{error_msg}'}), 400
            
    except requests.exceptions.Timeout:
        logger.error(f"AI 模型测试超时 - 模型：{model.name}")
        return jsonify({'success': False, 'message': '请求超时，请检查网络或 API 地址'}), 408
    except requests.exceptions.RequestException as e:
        logger.error(f"AI 模型测试失败 - 模型：{model.name}, 错误：{str(e)}")
        return jsonify({'success': False, 'message': f'请求失败：{str(e)}'}), 500
