"""
技能与工具管理 API 模块
"""
from flask import Blueprint, jsonify, request

from app.models.skill import Skill
from app.models.tool import Tool
from utils.decorators import login_required


tools_bp = Blueprint('tools', __name__)


@tools_bp.route('/skills', methods=['GET'])
@login_required
def get_skills():
    """
    获取所有技能列表（含下属工具、配置 schema 和当前配置）
    管理页面需要看到全部技能（含停用），用于启用/停用开关
    """
    skills = Skill.query.order_by(Skill.sort_order, Skill.id).all()
    skills_data = [s.to_dict(all_tools=True) for s in skills]
    return jsonify({
        'success': True,
        'data': skills_data
    }), 200


@tools_bp.route('/skills/<int:skill_id>', methods=['PUT'])
@login_required
def update_skill(skill_id):
    """
    更新技能（含 config 配置）
    """
    skill = Skill.query.get(skill_id)
    if not skill:
        return jsonify({'success': False, 'error': '技能不存在'}), 404

    data = request.get_json() or {}
    if 'config' in data:
        new_config = dict(data['config'] or {})
        current = dict(skill.config or {})
        # 证书技能：若传入值为脱敏占位（含 ***），则不覆盖，保留库中原文；移除已废弃的群晖配置
        if skill.slug == 'certificate':
            for key in list(new_config.keys()):
                if key.startswith('synology_'):
                    new_config.pop(key, None)
            for key in Skill.SENSITIVE_CONFIG_KEYS:
                if key in new_config:
                    val = new_config[key]
                    if isinstance(val, str) and '***' in val:
                        new_config[key] = current.get(key)  # 保留原值，若无则置空
        # Postgres 技能：database_url 若为脱敏占位（含 ****），则不覆盖，保留库中原文
        elif skill.slug == 'postgres' and 'database_url' in new_config:
            val = new_config.get('database_url')
            if isinstance(val, str) and '****' in val:
                new_config['database_url'] = current.get('database_url')
        skill.config = new_config
    if 'name' in data:
        skill.name = data['name']
    if 'description' in data:
        skill.description = data['description']
    if 'is_active' in data:
        # 若技能有必填参数但未配置，不允许启用
        if data['is_active'] and not skill.is_configured:
            return jsonify({
                'success': False,
                'error': '需要配置参数才能启用该技能，请先完成技能参数配置'
            }), 400
        skill.is_active = data['is_active']

    try:
        from app.models.base import db
        db.session.commit()
        return jsonify({'success': True, 'data': skill.to_dict(all_tools=True)}), 200
    except Exception as e:
        from app.models.base import db
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500


@tools_bp.route('/tools', methods=['GET'])
@login_required
def get_tools():
    """
    获取所有工具列表（兼容旧接口）
    """
    tools = Tool.query.order_by(Tool.name.asc()).all()
    tools_data = [tool.to_dict() for tool in tools]
    return jsonify({
        'success': True,
        'data': tools_data
    }), 200


@tools_bp.route('/tools/<int:tool_id>', methods=['PUT'])
@login_required
def update_tool(tool_id):
    """
    更新工具（含 is_active 启用开关）
    """
    tool = Tool.query.get(tool_id)
    if not tool:
        return jsonify({'success': False, 'error': '工具不存在'}), 404

    data = request.get_json() or {}
    if 'is_active' in data:
        tool.is_active = data['is_active']

    try:
        from app.models.base import db
        db.session.commit()
        return jsonify({'success': True, 'data': tool.to_dict()}), 200
    except Exception as e:
        from app.models.base import db
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
