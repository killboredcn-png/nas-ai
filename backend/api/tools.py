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
    """
    skills = Skill.query.filter_by(is_active=True).order_by(Skill.sort_order, Skill.id).all()
    skills_data = [s.to_dict() for s in skills]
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
        skill.config = data['config']
    if 'name' in data:
        skill.name = data['name']
    if 'description' in data:
        skill.description = data['description']
    if 'is_active' in data:
        skill.is_active = data['is_active']

    try:
        from app.models.base import db
        db.session.commit()
        return jsonify({'success': True, 'data': skill.to_dict()}), 200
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
