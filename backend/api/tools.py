"""
技能与工具管理 API 模块
"""
from flask import Blueprint, jsonify

from app.models.skill import Skill
from app.models.tool import Tool
from utils.decorators import login_required


tools_bp = Blueprint('tools', __name__)


@tools_bp.route('/skills', methods=['GET'])
@login_required
def get_skills():
    """
    获取所有技能列表（含下属工具）
    """
    skills = Skill.query.filter_by(is_active=True).order_by(Skill.sort_order, Skill.id).all()
    skills_data = [s.to_dict() for s in skills]
    return jsonify({
        'success': True,
        'data': skills_data
    }), 200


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
