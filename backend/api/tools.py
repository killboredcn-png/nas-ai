"""
工具 API 模块
提供工具执行和管理接口
"""
from flask import Blueprint, request, jsonify
from app.models.tool import Tool
from app.tools import get_tool
from utils.decorators import login_required
from utils.logger import logger

tools_bp = Blueprint('tools', __name__)


@tools_bp.route('/tools', methods=['GET'])
@login_required
def list_tools():
    """获取所有可用工具列表"""
    try:
        tools = Tool.query.all()
        return jsonify({
            'tools': [tool.to_dict() for tool in tools]
        }), 200
    except Exception as e:
        logger.error(f"获取工具列表失败：{e}")
        return jsonify({'error': f'获取失败：{str(e)}'}), 500


@tools_bp.route('/tools/execute', methods=['POST'])
@login_required
def execute_tool():
    """执行工具"""
    data = request.get_json()

    if not data:
        return jsonify({'error': '请求数据不能为空'}), 400

    tool_name = data.get('tool_name')
    params = data.get('params', {})

    if not tool_name:
        return jsonify({'error': '工具名称不能为空'}), 400

    try:
        tool = get_tool(tool_name)
        if not tool:
            return jsonify({'error': f'工具不存在：{tool_name}'}), 404

        logger.info(f"执行工具：{tool_name}, 参数：{params}")
        result = tool.execute(**params)
        logger.info(f"工具 {tool_name} 执行完成")

        return jsonify({
            'tool_name': tool_name,
            'result': result
        }), 200
    except Exception as e:
        logger.error(f"执行工具失败：{e}")
        return jsonify({'error': f'执行失败：{str(e)}'}), 500
