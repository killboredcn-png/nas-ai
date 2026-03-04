"""
知识库 API 模块
处理知识库的增删改查
"""
from flask import Blueprint, request, jsonify

from app.models.knowledge_base import KnowledgeBase
from app.models.base import db
from app.managers.tool_manager import KnowledgeManager
from utils.decorators import login_required
from utils.logger import logger
from utils.errors import NotFoundError

knowledge_bp = Blueprint('knowledge', __name__)


@knowledge_bp.route('/knowledge', methods=['GET'])
@login_required
def get_knowledge_list():
    """获取所有知识库列表"""
    category = request.args.get('category')
    
    if category:
        knowledge_list = KnowledgeBase.query.filter_by(
            category=category,
            is_active=True
        ).order_by(KnowledgeBase.created_at.desc()).all()
    else:
        knowledge_list = KnowledgeBase.query.order_by(
            KnowledgeBase.created_at.desc()
        ).all()
    
    return jsonify({
        'knowledge': [kb.to_dict() for kb in knowledge_list]
    }), 200


@knowledge_bp.route('/knowledge/<int:knowledge_id>', methods=['GET'])
@login_required
def get_knowledge(knowledge_id: int):
    """获取单条知识"""
    knowledge = KnowledgeBase.query.get(knowledge_id)
    if not knowledge:
        return jsonify({'error': '知识不存在'}), 404
    
    return jsonify({
        'knowledge': knowledge.to_dict()
    }), 200


@knowledge_bp.route('/knowledge/search', methods=['GET'])
@login_required
def search_knowledge():
    """搜索知识库"""
    query = request.args.get('q', '')
    limit = request.args.get('limit', 5, type=int)
    category = request.args.get('category')
    
    if not query:
        return jsonify({'error': '搜索关键词不能为空'}), 400
    
    results = KnowledgeManager.search_knowledge(query, limit=limit, category=category)
    
    return jsonify({
        'results': results,
        'count': len(results)
    }), 200


@knowledge_bp.route('/knowledge', methods=['POST'])
@login_required
def create_knowledge():
    """创建新知识"""
    data = request.get_json()
    
    if not data:
        return jsonify({'error': '请求数据不能为空'}), 400
    
    title = data.get('title')
    content = data.get('content')
    category = data.get('category')
    tags = data.get('tags', [])
    extra_data = data.get('extra_data', {})
    
    if not title or not content:
        return jsonify({'error': '标题和内容不能为空'}), 400
    
    knowledge = KnowledgeBase(
        title=title,
        content=content,
        category=category,
        tags=tags,
        extra_data=extra_data
    )
    
    db.session.add(knowledge)
    db.session.commit()
    
    # 添加到向量数据库
    KnowledgeManager.update_knowledge_in_vector_db(knowledge)
    
    logger.info(f"创建知识：{title}")
    
    return jsonify({
        'knowledge': knowledge.to_dict()
    }), 201


@knowledge_bp.route('/knowledge/<int:knowledge_id>', methods=['PUT'])
@login_required
def update_knowledge(knowledge_id: int):
    """更新知识"""
    knowledge = KnowledgeBase.query.get(knowledge_id)
    if not knowledge:
        return jsonify({'error': '知识不存在'}), 404
    
    data = request.get_json()
    if not data:
        return jsonify({'error': '请求数据不能为空'}), 400
    
    # 更新字段
    if 'title' in data:
        knowledge.title = data['title']
    if 'content' in data:
        knowledge.content = data['content']
    if 'category' in data:
        knowledge.category = data['category']
    if 'tags' in data:
        knowledge.tags = data['tags']
    if 'extra_data' in data:
        knowledge.extra_data = data['extra_data']
    if 'is_active' in data:
        knowledge.is_active = data['is_active']
    
    db.session.commit()
    
    # 更新向量数据库
    KnowledgeManager.update_knowledge_in_vector_db(knowledge)
    
    logger.info(f"更新知识：{knowledge.title}")
    
    return jsonify({
        'knowledge': knowledge.to_dict()
    }), 200


@knowledge_bp.route('/knowledge/<int:knowledge_id>', methods=['DELETE'])
@login_required
def delete_knowledge(knowledge_id: int):
    """删除知识"""
    knowledge = KnowledgeBase.query.get(knowledge_id)
    if not knowledge:
        return jsonify({'error': '知识不存在'}), 404
    
    # 从向量数据库移除
    KnowledgeManager.update_knowledge_in_vector_db(knowledge)
    
    db.session.delete(knowledge)
    db.session.commit()
    
    logger.info(f"删除知识：{knowledge.title}")
    
    return jsonify({'message': '知识已删除'}), 200


@knowledge_bp.route('/knowledge/<int:knowledge_id>/toggle', methods=['POST'])
@login_required
def toggle_knowledge(knowledge_id: int):
    """启用/禁用知识"""
    knowledge = KnowledgeBase.query.get(knowledge_id)
    if not knowledge:
        return jsonify({'error': '知识不存在'}), 404
    
    knowledge.is_active = not knowledge.is_active
    db.session.commit()
    
    # 更新向量数据库
    KnowledgeManager.update_knowledge_in_vector_db(knowledge)
    
    status = '启用' if knowledge.is_active else '禁用'
    logger.info(f"知识{knowledge.title}已{status}")
    
    return jsonify({
        'message': f'知识已{status}',
        'knowledge': knowledge.to_dict()
    }), 200


@knowledge_bp.route('/knowledge/sync', methods=['POST'])
@login_required
def sync_knowledge():
    """同步所有知识到向量数据库"""
    try:
        count = KnowledgeManager.sync_knowledge_to_vector_db()
        return jsonify({
            'message': f'同步了 {count} 条知识到向量数据库'
        }), 200
    except Exception as e:
        logger.error(f"同步知识失败：{e}")
        return jsonify({'error': f'同步失败：{str(e)}'}), 500
