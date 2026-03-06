"""
认证 API 模块
处理用户登录、登出和身份验证
"""
from flask import Blueprint, request, jsonify, session

from app.models.user import User
from app.models.base import db
from config import Config
from utils.decorators import login_required
from utils.logger import info

auth_bp = Blueprint('auth', __name__, url_prefix='/api/auth')


@auth_bp.route('/login', methods=['POST'])
def login():
    """
    用户登录
    
    Request Body:
        username (str): 用户名
        password (str): 密码
    
    Returns:
        登录成功返回用户信息，失败返回错误
    """
    data = request.get_json()
    
    if not data:
        return jsonify({'error': '请求数据不能为空'}), 400
    
    username = data.get('username', '').strip()
    password = data.get('password', '')
    
    if not username or not password:
        return jsonify({'error': '用户名和密码不能为空'}), 400
    
    user = User.query.filter_by(username=username).first()
    
    if user and user.check_password(password):
        session['user_id'] = user.id
        session['username'] = user.username
        info(f"用户 {username} 登录成功")
        return jsonify({
            'message': '登录成功',
            'user': {
                'id': user.id,
                'username': user.username,
                'avatar_url': user.avatar_url,
                'is_admin': user.is_admin
            }
        }), 200
    
    info(f"用户 {username} 登录失败")
    return jsonify({'error': '用户名或密码错误'}), 401


@auth_bp.route('/logout', methods=['POST'])
@login_required
def logout():
    """
    用户登出
    
    Returns:
        登出成功消息
    """
    username = session.get('username')
    session.clear()
    info(f"用户 {username} 登出")
    return jsonify({'message': '登出成功'}), 200


@auth_bp.route('/check', methods=['GET', 'OPTIONS'])
def check_auth():
    """
    检查登录状态
    
    Returns:
        返回当前用户认证状态
    """
    if request.method == 'OPTIONS':
        # 处理 OPTIONS 预检请求，返回正确的 CORS 头
        return {}, 200
    
    if 'user_id' in session:
        user = User.query.get(session['user_id'])
        if user:
            return jsonify({
                'authenticated': True,
                'user': {
                    'id': user.id,
                    'username': user.username,
                    'avatar_url': user.avatar_url,
                    'is_admin': user.is_admin
                }
            }), 200
    
    return jsonify({'authenticated': False}), 401
