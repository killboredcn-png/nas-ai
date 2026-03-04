"""
工具 API 模块
处理 AI 工具的查询和执行
"""
from flask import Blueprint, request, jsonify

from app.tools.base import AITool, ToolRegistry, init_tools
from app.models.base import db
from utils.decorators import login_required
from utils.logger import logger
from utils.errors import NotFoundError
from app.managers.tool_manager import ToolManager

tools_bp = Blueprint('tools', __name__)


@tools_bp.route('/tools', methods=['GET'])
@login_required
def get_tools():
    """获取所有可用的 AI 工具列表"""
    tools = AITool.query.order_by(AITool.created_at.desc()).all()
    return jsonify({
        'tools': [tool.to_dict() for tool in tools]
    }), 200


@tools_bp.route('/tools/available', methods=['GET'])
@login_required
def get_available_tools():
    """获取当前已注册且可用的工具"""
    tools = ToolRegistry.list_tools()
    return jsonify({
        'tools': tools
    }), 200


@tools_bp.route('/tools/execute', methods=['POST'])
@login_required
def execute_tool():
    """执行 AI 工具"""
    data = request.get_json()
    
    if not data:
        return jsonify({'error': '请求数据不能为空'}), 400
    
    tool_name = data.get('tool_name')
    params = data.get('params', {})
    
    if not tool_name:
        return jsonify({'error': '工具名称不能为空'}), 400
    
    try:
        # 检查工具是否在数据库中启用
        tool_record = AITool.query.filter_by(name=tool_name, is_active=True).first()
        if not tool_record:
            raise NotFoundError(f'工具不存在或未启用：{tool_name}')
        
        # 执行工具
        result = ToolRegistry.execute(tool_name, **params)
        
        return jsonify({
            'success': True,
            'tool_name': tool_name,
            'result': result
        }), 200
    
    except NotFoundError as e:
        logger.warning(f"工具未找到：{tool_name}")
        return jsonify({'error': str(e)}), 404
    except TypeError as e:
        logger.error(f"工具参数错误：{tool_name}, 错误：{str(e)}")
        return jsonify({'error': f'参数错误：{str(e)}'}), 400
    except Exception as e:
        logger.error(f"工具执行失败：{tool_name}, 错误：{str(e)}")
        return jsonify({'error': f'执行失败：{str(e)}'}), 500


@tools_bp.route('/tools/init', methods=['POST'])
@login_required
def initialize_tools():
    """初始化工具到数据库"""
    try:
        init_tools()
        return jsonify({'message': '工具初始化成功'}), 200
    except Exception as e:
        logger.error(f"工具初始化失败：{str(e)}")
        return jsonify({'error': f'初始化失败：{str(e)}'}), 500


@tools_bp.route('/tools/<int:tool_id>/toggle', methods=['POST'])
@login_required
def toggle_tool(tool_id: int):
    """启用/禁用工具"""
    tool = AITool.query.get(tool_id)
    if not tool:
        raise NotFoundError('工具不存在')

    tool.is_active = not tool.is_active
    db.session.commit()
    
    # 更新向量数据库
    ToolManager.update_tool_in_vector_db(tool)

    status = '启用' if tool.is_active else '禁用'
    logger.info(f"工具{tool.name}已{status}")

    return jsonify({
        'message': f'工具已{status}',
        'tool': tool.to_dict()
    }), 200


@tools_bp.route('/tools/<int:tool_id>/frequent', methods=['POST'])
@login_required
def set_tool_frequent(tool_id: int):
    """设置工具为常用/不常用"""
    tool = AITool.query.get(tool_id)
    if not tool:
        raise NotFoundError('工具不存在')
    
    data = request.get_json()
    if not data:
        return jsonify({'error': '请求数据不能为空'}), 400
    
    is_frequent = data.get('is_frequent', False)
    tool.is_frequent = is_frequent
    db.session.commit()
    
    # 更新向量数据库（常用工具从向量库移除，不常用工具添加到向量库）
    ToolManager.update_tool_in_vector_db(tool)
    
    status = '常用' if tool.is_frequent else '不常用'
    logger.info(f"工具{tool.name}已设置为{status}")
    
    return jsonify({
        'message': f'工具已设置为{status}',
        'tool': tool.to_dict()
    }), 200


@tools_bp.route('/tools/sync', methods=['POST'])
@login_required
def sync_tools():
    """同步所有不常用工具到向量数据库"""
    try:
        count = ToolManager.sync_tools_to_vector_db()
        return jsonify({
            'message': f'同步了 {count} 个工具到向量数据库'
        }), 200
    except Exception as e:
        logger.error(f"同步工具失败：{e}")
        return jsonify({'error': f'同步失败：{str(e)}'}), 500
