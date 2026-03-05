"""
知识库 API 模块
管理 AI 身份配置 (soul.md) 和系统上下文
"""
import os
from flask import Blueprint, request, jsonify
from app.models.base import db
from app.models.system_context import SystemContext
from utils.decorators import login_required
from utils.logger import logger

knowledge_bp = Blueprint('knowledge', __name__)

# AI 记忆文件目录
AI_MEMORIES_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'ai_memories')
SOUL_FILE = os.path.join(AI_MEMORIES_DIR, 'soul.md')


@knowledge_bp.route('/knowledge/soul', methods=['GET'])
@login_required
def get_soul():
    """获取 AI 身份配置 (soul.md)"""
    try:
        if not os.path.exists(SOUL_FILE):
            return jsonify({'error': 'soul.md 文件不存在'}), 404

        with open(SOUL_FILE, 'r', encoding='utf-8') as f:
            content = f.read()

        return jsonify({
            'content': content,
            'file': 'soul.md'
        }), 200
    except Exception as e:
        logger.error(f"读取 soul.md 失败：{e}")
        return jsonify({'error': f'读取失败：{str(e)}'}), 500


@knowledge_bp.route('/knowledge/soul', methods=['PUT'])
@login_required
def update_soul():
    """更新 AI 身份配置 (soul.md)"""
    data = request.get_json()

    if not data or 'content' not in data:
        return jsonify({'error': '缺少 content 参数'}), 400

    try:
        # 确保目录存在
        os.makedirs(AI_MEMORIES_DIR, exist_ok=True)

        with open(SOUL_FILE, 'w', encoding='utf-8') as f:
            f.write(data['content'])

        logger.info("soul.md 已更新")
        return jsonify({'message': 'AI 身份配置已更新'}), 200
    except Exception as e:
        logger.error(f"写入 soul.md 失败：{e}")
        return jsonify({'error': f'写入失败：{str(e)}'}), 500


@knowledge_bp.route('/knowledge/contexts', methods=['GET'])
@login_required
def get_contexts():
    """获取系统上下文列表"""
    try:
        contexts = SystemContext.query.order_by(SystemContext.name).all()

        return jsonify({
            'contexts': [ctx.to_dict() for ctx in contexts]
        }), 200
    except Exception as e:
        logger.error(f"获取系统上下文失败：{e}")
        return jsonify({'error': f'获取失败：{str(e)}'}), 500


@knowledge_bp.route('/knowledge/contexts', methods=['POST'])
@login_required
def create_context():
    """创建系统上下文"""
    data = request.get_json()

    if not data:
        return jsonify({'error': '请求数据不能为空'}), 400

    name = data.get('name', '').strip()
    value = data.get('value', '')

    if not name:
        return jsonify({'error': '配置名称不能为空'}), 400

    try:
        # 检查是否已存在
        existing = SystemContext.query.filter_by(name=name).first()
        if existing:
            return jsonify({'error': '配置名称已存在'}), 400

        context = SystemContext(name=name, value=value)
        db.session.add(context)
        db.session.commit()

        logger.info(f"创建系统上下文：{name}")
        return jsonify({'context': context.to_dict()}), 201
    except Exception as e:
        db.session.rollback()
        logger.error(f"创建系统上下文失败：{e}")
        return jsonify({'error': f'创建失败：{str(e)}'}), 500


@knowledge_bp.route('/knowledge/contexts/<int:id>', methods=['GET'])
@login_required
def get_context(id: int):
    """获取单个系统上下文"""
    try:
        context = SystemContext.query.get(id)
        if not context:
            return jsonify({'error': '配置不存在'}), 404

        return jsonify({'context': context.to_dict()}), 200
    except Exception as e:
        logger.error(f"获取系统上下文失败：{e}")
        return jsonify({'error': f'获取失败：{str(e)}'}), 500


@knowledge_bp.route('/knowledge/contexts/<int:id>', methods=['PUT'])
@login_required
def update_context(id: int):
    """更新系统上下文"""
    data = request.get_json()

    if not data:
        return jsonify({'error': '请求数据不能为空'}), 400

    try:
        context = SystemContext.query.get(id)
        if not context:
            return jsonify({'error': '配置不存在'}), 404

        # 可以更新 name 和 value
        if 'name' in data:
            # 检查新名称是否与其他配置重复
            existing = SystemContext.query.filter_by(name=data['name']).first()
            if existing and existing.id != id:
                return jsonify({'error': '配置名称已存在'}), 400
            context.name = data['name']
        if 'value' in data:
            context.value = data['value']

        db.session.commit()
        logger.info(f"更新系统上下文：{context.name}")
        return jsonify({'context': context.to_dict()}), 200
    except Exception as e:
        db.session.rollback()
        logger.error(f"更新系统上下文失败：{e}")
        return jsonify({'error': f'更新失败：{str(e)}'}), 500


@knowledge_bp.route('/knowledge/contexts/<int:id>', methods=['DELETE'])
@login_required
def delete_context(id: int):
    """删除系统上下文"""
    try:
        context = SystemContext.query.get(id)
        if not context:
            return jsonify({'error': '配置不存在'}), 404

        name = context.name
        db.session.delete(context)
        db.session.commit()

        logger.info(f"删除系统上下文：{name}")
        return jsonify({'message': '配置已删除'}), 200
    except Exception as e:
        db.session.rollback()
        logger.error(f"删除系统上下文失败：{e}")
        return jsonify({'error': f'删除失败：{str(e)}'}), 500


@knowledge_bp.route('/knowledge/contexts/<int:id>/toggle', methods=['POST'])
@login_required
def toggle_context(id: int):
    """切换系统上下文启用状态"""
    try:
        context = SystemContext.query.get(id)
        if not context:
            return jsonify({'error': '配置不存在'}), 404

        context.is_active = not context.is_active
        db.session.commit()

        status = '启用' if context.is_active else '禁用'
        logger.info(f"{status}系统上下文：{context.name}")
        return jsonify({'context': context.to_dict()}), 200
    except Exception as e:
        db.session.rollback()
        logger.error(f"切换系统上下文状态失败：{e}")
        return jsonify({'error': f'操作失败：{str(e)}'}), 500


@knowledge_bp.route('/knowledge/init', methods=['POST'])
@login_required
def init_knowledge():
    """初始化知识库数据"""
    try:
        SystemContext.init_default_contexts()
        logger.info("知识库初始化完成")
        return jsonify({'message': '知识库初始化完成'}), 200
    except Exception as e:
        db.session.rollback()
        logger.error(f"初始化知识库失败：{e}")
        return jsonify({'error': f'初始化失败：{str(e)}'}), 500
