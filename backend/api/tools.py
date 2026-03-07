"""
工具管理 API 模块
处理工具的查询和管理
"""
from flask import Blueprint, jsonify

from app.models.tool import Tool
from utils.decorators import login_required


tools_bp = Blueprint('tools', __name__)


@tools_bp.route('/tools', methods=['GET'])
@login_required
def get_tools():
    """
    获取所有工具列表
    """
    tools = Tool.query.order_by(Tool.name.asc()).all()
    tools_data = [tool.to_dict() for tool in tools]
    
    return jsonify({
        'success': True,
        'data': tools_data
    }), 200
