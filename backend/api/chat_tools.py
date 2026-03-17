"""
聊天工具配置 API 模块
"""
from flask import Blueprint, jsonify, request

from datetime import datetime
from app.models.chat_tool import ChatTool
from app.models.chat_tool_user import ChatToolUser
from app.models.base import db
from utils.decorators import login_required
from services.feishu_adapter import test_receive as feishu_test_receive, test_send as feishu_test_send
from services.feishu_receiver import (
    start_test as feishu_start_test,
    get_test_status as feishu_get_status,
    stop_test as feishu_stop_test,
    sync_production_receivers,
    get_feishu_connection_status,
)


chat_tools_bp = Blueprint('chat_tools', __name__)


def _is_config_value_meaningful(v) -> bool:
    """判断配置值是否有意义（非空、非占位符），用于编辑时保留原密文"""
    if v is None:
        return False
    if not isinstance(v, str):
        return True
    s = v.strip()
    if not s:
        return False
    if s == '****':
        return False
    if set(s) <= {'*'}:  # 纯星号占位
        return False
    return True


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


@chat_tools_bp.route('/chat-tools/feishu-connection-status', methods=['GET'])
@login_required
def get_feishu_connection_status_api():
    """
    获取飞书工具连接就绪状态，供前端区分「启用中」/「已启用」
    返回 { tool_id: ready }，ready=True 表示 WebSocket 已连接可接收消息
    """
    status = get_feishu_connection_status()
    return jsonify({'success': True, 'data': status}), 200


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
        sync_production_receivers()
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
        # 合并：仅更新有值的字段，空/占位符不覆盖（保留原密钥）
        for k, v in new_config.items():
            if _is_config_value_meaningful(v):
                current[k] = v
        tool.config = current
    if 'is_active' in data:
        tool.is_active = bool(data['is_active'])

    try:
        db.session.commit()
        sync_production_receivers()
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
        sync_production_receivers()
        return jsonify({'success': True}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500


def _get_config_from_request() -> tuple:
    """从请求中获取 platform 和 config，支持 tool_id 或 直接传 config；编辑时可合并表单 config 覆盖"""
    data = request.get_json() or {}
    tool_id = data.get('tool_id')
    platform = data.get('platform')
    req_config = data.get('config') or {}

    if tool_id:
        tool = ChatTool.query.get(tool_id)
        if not tool:
            return None, None, '聊天工具不存在'
        config = dict(tool.config or {})
        for k, v in req_config.items():
            if _is_config_value_meaningful(v):
                config[k] = v
        return tool.platform, config, None

    if not platform:
        return None, None, '请提供 platform 或 tool_id'
    return platform, req_config, None


@chat_tools_bp.route('/chat-tools/test-receive', methods=['POST'])
@login_required
def test_chat_tool_receive():
    """
    测试聊天工具接收能力（当前仅支持飞书）
    Body: { tool_id?: number, platform?: string, config?: {...} }
    """
    platform, config, err = _get_config_from_request()
    if err:
        return jsonify({'success': False, 'error': err}), 400

    if platform == 'feishu':
        app_id = config.get('app_id') or ''
        app_secret = config.get('app_secret') or ''
        result = feishu_test_receive(app_id, app_secret)
        if result['success']:
            return jsonify({'success': True, 'message': result['message']}), 200
        return jsonify({'success': False, 'error': result['message']}), 200

    return jsonify({'success': False, 'error': f'平台 {platform} 暂不支持接收测试'}), 400


@chat_tools_bp.route('/chat-tools/test-send', methods=['POST'])
@login_required
def test_chat_tool_send():
    """
    测试聊天工具发送能力（当前仅支持飞书）
    Body: { tool_id?: number, platform?: string, config?: {...}, receive_id: string, receive_id_type?: string }
    """
    platform, config, err = _get_config_from_request()
    if err:
        return jsonify({'success': False, 'error': err}), 400

    data = request.get_json() or {}
    receive_id = data.get('receive_id') or ''
    receive_id_type = data.get('receive_id_type') or 'open_id'

    if platform == 'feishu':
        app_id = config.get('app_id') or ''
        app_secret = config.get('app_secret') or ''
        result = feishu_test_send(
            app_id=app_id,
            app_secret=app_secret,
            receive_id=receive_id,
            receive_id_type=receive_id_type,
        )
        if result['success']:
            return jsonify({'success': True, 'message': result['message']}), 200
        return jsonify({'success': False, 'error': result['message']}), 200

    return jsonify({'success': False, 'error': f'平台 {platform} 暂不支持发送测试'}), 400


@chat_tools_bp.route('/chat-tools/test-feishu-start', methods=['POST'])
@login_required
def test_feishu_start():
    """
    开始飞书测试：建立长连接，等待用户向应用发送消息，收到后自动回复「测试成功」并保存用户
    Body: { tool_id?: number, platform?: string, config?: {...} }
    """
    platform, config, err = _get_config_from_request()
    if err:
        return jsonify({'success': False, 'error': err}), 400
    if platform != 'feishu':
        return jsonify({'success': False, 'error': '仅支持飞书平台'}), 400

    data = request.get_json() or {}
    tool_id = data.get('tool_id')
    if not tool_id:
        tool = ChatTool.query.filter_by(platform='feishu').first()
        tool_id = tool.id if tool else None
    if not tool_id:
        return jsonify({'success': False, 'error': '请提供 tool_id 或先创建飞书聊天工具'}), 400

    app_id = config.get('app_id') or ''
    app_secret = config.get('app_secret') or ''
    result = feishu_start_test(tool_id, app_id, app_secret)
    if result.get('success'):
        return jsonify({'success': True, 'session_id': result['session_id']}), 200
    return jsonify({'success': False, 'error': result.get('error', '启动失败')}), 200


@chat_tools_bp.route('/chat-tools/test-feishu-status/<session_id>', methods=['GET'])
@login_required
def test_feishu_status(session_id):
    """获取飞书测试会话状态"""
    status = feishu_get_status(session_id)
    if status is None:
        return jsonify({'success': False, 'error': '会话不存在或已过期'}), 404
    return jsonify({'success': True, 'data': status}), 200


@chat_tools_bp.route('/chat-tools/test-feishu-stop', methods=['POST'])
@login_required
def test_feishu_stop():
    """停止飞书测试：终止 WebSocket 子进程"""
    data = request.get_json() or {}
    session_id = data.get('session_id')
    if not session_id:
        return jsonify({'success': False, 'error': '缺少 session_id'}), 400
    feishu_stop_test(session_id)
    return jsonify({'success': True}), 200


@chat_tools_bp.route('/chat-tools/sessions', methods=['GET'])
@login_required
def get_chat_tool_sessions():
    """获取所有会话列表（统一会话）"""
    from app.models.chat_session import ChatSession
    sessions = ChatSession.query.order_by(ChatSession.updated_at.desc()).all()
    return jsonify({
        'success': True,
        'sessions': [s.to_dict() for s in sessions]
    }), 200


@chat_tools_bp.route('/chat-tools/session/<int:session_id>', methods=['GET'])
@login_required
def get_chat_tool_session_messages(session_id):
    """获取会话的消息列表（使用统一 ChatMessage）"""
    from app.models.chat_session import ChatSession
    from services.chat_tool_service import get_session_messages
    session = ChatSession.query.get(session_id)
    if not session:
        return jsonify({'success': False, 'error': '会话不存在'}), 404
    messages = get_session_messages(session_id)
    return jsonify({
        'success': True,
        'session': session.to_dict(),
        'messages': messages
    }), 200


@chat_tools_bp.route('/chat-tools/session/<int:session_id>', methods=['DELETE'])
@login_required
def delete_chat_tool_session(session_id):
    """删除会话"""
    from app.models.chat_session import ChatSession
    session = ChatSession.query.get(session_id)
    if not session:
        return jsonify({'success': False, 'error': '会话不存在'}), 404
    try:
        db.session.delete(session)
        db.session.commit()
        return jsonify({'success': True}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500


@chat_tools_bp.route('/chat-tools/sessions', methods=['DELETE'])
@login_required
def clear_all_chat_tool_sessions():
    """清空所有会话（含关联消息）"""
    from app.models.chat_session import ChatSession
    from app.models.chat_message import ChatMessage
    try:
        # 先删除关联消息，避免外键约束；再删除会话
        ChatMessage.query.filter(ChatMessage.session_id.isnot(None)).delete(synchronize_session=False)
        ChatSession.query.delete(synchronize_session=False)
        db.session.commit()
        return jsonify({'success': True}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500


@chat_tools_bp.route('/chat-tools/<int:tool_id>/users', methods=['GET'])
@login_required
def get_chat_tool_users(tool_id):
    """获取聊天工具的用户列表（向机器人发过消息的用户）"""
    tool = ChatTool.query.get(tool_id)
    if not tool:
        return jsonify({'success': False, 'error': '聊天工具不存在'}), 404
    users = ChatToolUser.query.filter_by(chat_tool_id=tool_id).order_by(
        ChatToolUser.last_message_at.desc(),
        ChatToolUser.created_at.desc()
    ).all()
    return jsonify({'success': True, 'data': [u.to_dict() for u in users]}), 200


@chat_tools_bp.route('/chat-tools/<int:tool_id>/users', methods=['POST'])
@login_required
def add_chat_tool_user(tool_id):
    """
    添加/更新聊天工具用户（收到消息时记录）
    Body: { platform_user_id, platform_user_name?, platform? }
    """
    tool = ChatTool.query.get(tool_id)
    if not tool:
        return jsonify({'success': False, 'error': '聊天工具不存在'}), 404

    data = request.get_json() or {}
    platform_user_id = (data.get('platform_user_id') or '').strip()
    if not platform_user_id:
        return jsonify({'success': False, 'error': '缺少 platform_user_id'}), 400

    platform = data.get('platform') or tool.platform or 'feishu'
    platform_user_name = (data.get('platform_user_name') or '').strip() or None

    user = ChatToolUser.query.filter_by(
        chat_tool_id=tool_id,
        platform_user_id=platform_user_id
    ).first()

    from utils.datetime_utils import now_beijing
    now = now_beijing()
    if user:
        if 'platform_user_name' in data:
            user.platform_user_name = platform_user_name or None
        user.last_message_at = now
    else:
        user = ChatToolUser(
            chat_tool_id=tool_id,
            platform_user_id=platform_user_id,
            platform_user_name=platform_user_name,
            platform=platform,
            can_notify=False,
            last_message_at=now,
        )
        db.session.add(user)

    try:
        db.session.commit()
        return jsonify({'success': True, 'data': user.to_dict()}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500


@chat_tools_bp.route('/chat-tools/<int:tool_id>/users/<int:user_id>', methods=['PUT'])
@login_required
def update_chat_tool_user(tool_id, user_id):
    """更新聊天工具用户（如 can_notify）"""
    user = ChatToolUser.query.filter_by(id=user_id, chat_tool_id=tool_id).first()
    if not user:
        return jsonify({'success': False, 'error': '用户不存在'}), 404

    data = request.get_json() or {}
    if 'can_notify' in data:
        user.can_notify = bool(data['can_notify'])
    if 'platform_user_name' in data:
        user.platform_user_name = (data['platform_user_name'] or '').strip() or None

    try:
        db.session.commit()
        return jsonify({'success': True, 'data': user.to_dict()}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500


@chat_tools_bp.route('/chat-tools/<int:tool_id>/users/<int:user_id>', methods=['DELETE'])
@login_required
def delete_chat_tool_user(tool_id, user_id):
    """删除聊天工具用户"""
    user = ChatToolUser.query.filter_by(id=user_id, chat_tool_id=tool_id).first()
    if not user:
        return jsonify({'success': False, 'error': '用户不存在'}), 404

    try:
        db.session.delete(user)
        db.session.commit()
        return jsonify({'success': True}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
