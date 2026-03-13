"""
聊天工具配置 API 模块
"""
from flask import Blueprint, jsonify, request

from app.models.chat_tool import ChatTool
from app.models.base import db
from utils.decorators import login_required


chat_tools_bp = Blueprint('chat_tools', __name__)


@chat_tools_bp.route('/chat-tools', methods=['GET'])
@login_required
def get_chat_tools():
    """
    获取所有聊天工具列表
    """
    tools = ChatTool.query.order_by(ChatTool.created_at.desc()).all()
    return jsonify({
        'success': True,
        'data': [t.to_dict() for t in tools]
    }), 200


@chat_tools_bp.route('/chat-tools', methods=['POST'])
@login_required
def create_chat_tool():
    """
    添加聊天工具
    """
    data = request.get_json() or {}
    platform = data.get('platform')
    name = data.get('name')
    config = data.get('config') or {}
    is_active = data.get('is_active', True)

    ALLOWED_PLATFORMS = ('wecom', 'feishu', 'dingtalk')
    if not platform or platform not in ALLOWED_PLATFORMS:
        return jsonify({'success': False, 'error': '请选择有效的平台类型'}), 400
    if not name or not name.strip():
        return jsonify({'success': False, 'error': '请输入显示名称'}), 400

    tool = ChatTool(
        platform=platform,
        name=name.strip(),
        config=config,
        is_active=bool(is_active)
    )
    try:
        db.session.add(tool)
        db.session.commit()
        return jsonify({'success': True, 'data': tool.to_dict()}), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500


@chat_tools_bp.route('/chat-tools/<int:tool_id>', methods=['PUT'])
@login_required
def update_chat_tool(tool_id):
    """
    更新聊天工具
    """
    tool = ChatTool.query.get(tool_id)
    if not tool:
        return jsonify({'success': False, 'error': '聊天工具不存在'}), 404

    data = request.get_json() or {}
    if 'name' in data:
        tool.name = (data['name'] or '').strip() or tool.name
    if 'config' in data:
        new_config = data['config'] or {}
        current = dict(tool.config or {})
        # 合并：仅更新有值的字段，空字符串不覆盖（保留原密钥）
        for k, v in new_config.items():
            if v is not None and v != '' and v != '****':
                current[k] = v
        tool.config = current
    if 'is_active' in data:
        tool.is_active = bool(data['is_active'])

    try:
        db.session.commit()
        return jsonify({'success': True, 'data': tool.to_dict()}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500


@chat_tools_bp.route('/chat-tools/<int:tool_id>', methods=['DELETE'])
@login_required
def delete_chat_tool(tool_id):
    """
    删除聊天工具
    """
    tool = ChatTool.query.get(tool_id)
    if not tool:
        return jsonify({'success': False, 'error': '聊天工具不存在'}), 404

    try:
        db.session.delete(tool)
        db.session.commit()
        return jsonify({'success': True}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
