"""
测试 API 模块
用于健康检查和 API 测试
"""
from flask import Blueprint, jsonify

test_bp = Blueprint('test', __name__)


@test_bp.route('/test', methods=['GET'])
def test():
    """健康检查接口"""
    return jsonify({'message': '测试成功'}), 200


@test_bp.route('/health', methods=['GET'])
def health():
    """健康状态检查"""
    return jsonify({
        'status': 'healthy',
        'service': 'nas-ai-backend'
    }), 200
