"""
知识库 API 模块
管理 AI 身份配置 (soul.md)、规则 (rules.md)、记忆 (MEMORY.md) 和系统上下文
"""
import os
import re
from flask import Blueprint, request, jsonify
from app.models.base import db
from app.models.system_context import SystemContext
from utils.decorators import login_required
from utils.logger import logger

knowledge_bp = Blueprint('knowledge', __name__)

# workspace 位于项目根目录下（AI 可读写，不提交 git）
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
WORKSPACE_DIR = os.path.join(PROJECT_ROOT, 'workspace')

# 允许通过 API 访问的 workspace 文件（防止路径遍历）
ALLOWED_WORKSPACE_FILES = {'soul.md', 'rules.md', 'MEMORY.md'}
ALLOWED_MEMORY_PATTERN = re.compile(r'^memory/\d{4}-\d{2}-\d{2}\.md$')


def _is_path_allowed(path: str) -> bool:
    """检查路径是否在允许列表中"""
    path = path.strip()
    if path in ALLOWED_WORKSPACE_FILES:
        return True
    if ALLOWED_MEMORY_PATTERN.match(path):
        return True
    return False


def _read_workspace_file(path: str) -> str:
    """
    安全读取 workspace 文件内容
    文件不存在或为空时返回空字符串，不抛错
    """
    if not _is_path_allowed(path):
        return None
    full_path = os.path.join(WORKSPACE_DIR, path)
    try:
        if not os.path.exists(full_path) or not os.path.isfile(full_path):
            return ''
        with open(full_path, 'r', encoding='utf-8') as f:
            content = f.read()
        return content if content is not None else ''
    except Exception as e:
        logger.warning(f"读取 workspace 文件 {path} 失败：{e}")
        return ''


def _write_workspace_file(path: str, content: str) -> bool:
    """安全写入 workspace 文件"""
    if not _is_path_allowed(path):
        return False
    full_path = os.path.join(WORKSPACE_DIR, path)
    try:
        content = content if content is not None else ''
        dir_path = os.path.dirname(full_path)
        if dir_path:
            os.makedirs(dir_path, exist_ok=True)
        with open(full_path, 'w', encoding='utf-8') as f:
            f.write(content)
        return True
    except Exception as e:
        logger.error(f"写入 workspace 文件 {path} 失败：{e}")
        return False


@knowledge_bp.route('/knowledge/workspace_files', methods=['GET'])
@login_required
def list_workspace_files():
    """列出 workspace 中的记忆文件"""
    try:
        os.makedirs(WORKSPACE_DIR, exist_ok=True)
        memory_dir = os.path.join(WORKSPACE_DIR, 'memory')
        files = []
        for name in ['soul.md', 'rules.md', 'MEMORY.md']:
            path = os.path.join(WORKSPACE_DIR, name)
            files.append({
                'path': name,
                'name': name.replace('.md', ''),
                'exists': os.path.isfile(path)
            })
        if os.path.isdir(memory_dir):
            for f in sorted(os.listdir(memory_dir), reverse=True):
                if f.endswith('.md') and re.match(r'\d{4}-\d{2}-\d{2}\.md', f):
                    files.append({
                        'path': f'memory/{f}',
                        'name': f.replace('.md', ''),
                        'exists': True
                    })
        return jsonify({'files': files}), 200
    except Exception as e:
        logger.error(f"列出 workspace 文件失败：{e}")
        return jsonify({'error': f'列出失败：{str(e)}'}), 500


@knowledge_bp.route('/knowledge/workspace_file', methods=['GET'])
@login_required
def get_workspace_file():
    """获取 workspace 文件内容，path 参数：soul.md、rules.md、MEMORY.md 或 memory/YYYY-MM-DD.md"""
    path = request.args.get('path', '').strip()
    if not path or not _is_path_allowed(path):
        return jsonify({'error': '无效的文件路径'}), 400
    content = _read_workspace_file(path)
    if content is None:
        return jsonify({'error': '无权访问该文件'}), 403
    return jsonify({'content': content, 'path': path}), 200


@knowledge_bp.route('/knowledge/workspace_file', methods=['PUT'])
@login_required
def update_workspace_file():
    """更新 workspace 文件内容"""
    data = request.get_json()
    if not data:
        return jsonify({'error': '请求数据不能为空'}), 400
    path = (data.get('path') or '').strip()
    content = data.get('content')
    if not path or not _is_path_allowed(path):
        return jsonify({'error': '无效的文件路径'}), 400
    if not _write_workspace_file(path, content):
        return jsonify({'error': '写入失败'}), 500
    logger.info(f"workspace 文件已更新：{path}")
    return jsonify({'message': '已保存', 'path': path}), 200


# 兼容旧接口：soul 作为 workspace 文件的快捷方式
@knowledge_bp.route('/knowledge/soul', methods=['GET'])
@login_required
def get_soul():
    """获取 AI 身份配置 (soul.md)"""
    content = _read_workspace_file('soul.md')
    if content is None:
        return jsonify({'error': '无权访问'}), 403
    return jsonify({'content': content or '', 'file': 'soul.md'}), 200


@knowledge_bp.route('/knowledge/soul', methods=['PUT'])
@login_required
def update_soul():
    """更新 AI 身份配置 (soul.md)"""
    data = request.get_json()
    if not data or 'content' not in data:
        return jsonify({'error': '缺少 content 参数'}), 400
    if not _write_workspace_file('soul.md', data.get('content', '')):
        return jsonify({'error': '写入失败'}), 500
    logger.info("soul.md 已更新")
    return jsonify({'message': 'AI 身份配置已更新'}), 200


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
