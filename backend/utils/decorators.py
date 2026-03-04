"""
统一装饰器模块
提供登录验证等通用装饰器
"""
from functools import wraps
from flask import session, jsonify


def login_required(f):
    """
    登录验证装饰器
    
    Usage:
        @app.route('/protected')
        @login_required
        def protected_route():
            return 'Only accessible for logged in users'
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'error': '请先登录'}), 401
        return f(*args, **kwargs)
    return decorated_function
