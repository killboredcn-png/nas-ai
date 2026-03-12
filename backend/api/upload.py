"""
头像上传 API 模块
处理用户和模型头像上传，存储至项目目录 uploads/avatars/
"""
import os
import uuid
from flask import Blueprint, request, jsonify, current_app

from app.models.user import User
from app.models.ai_model import AIModel
from app.models.base import db
from utils.decorators import login_required
from utils.logger import info

upload_bp = Blueprint('upload', __name__)

# 允许的头像格式
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
MAX_AVATAR_SIZE = 2 * 1024 * 1024  # 2MB


def _allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def _get_uploads_dir():
    """获取项目目录下的 uploads/avatars 路径"""
    # 项目根目录 = backend/api 的上级的上级
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    uploads_dir = os.path.join(project_root, 'uploads', 'avatars')
    os.makedirs(uploads_dir, exist_ok=True)
    return uploads_dir


@upload_bp.route('/auth/avatar', methods=['POST'])
@login_required
def upload_user_avatar():
    """
    上传用户头像
    multipart/form-data, 字段名: avatar
    """
    if 'avatar' not in request.files and 'file' not in request.files:
        return jsonify({'error': '请选择要上传的头像文件'}), 400

    file = request.files.get('avatar') or request.files.get('file')
    if not file or file.filename == '':
        return jsonify({'error': '请选择要上传的头像文件'}), 400

    if not _allowed_file(file.filename):
        return jsonify({'error': '仅支持 png、jpg、jpeg、gif、webp 格式'}), 400

    file.seek(0, 2)
    size = file.tell()
    file.seek(0)
    if size > MAX_AVATAR_SIZE:
        return jsonify({'error': '头像大小不能超过 2MB'}), 400

    user_id = request.session.get('user_id')
    if not user_id:
        return jsonify({'error': '未登录'}), 401

    user = User.query.get(user_id)
    if not user:
        return jsonify({'error': '用户不存在'}), 404

    uploads_dir = _get_uploads_dir()
    ext = file.filename.rsplit('.', 1)[1].lower()
    filename = f'user_{user_id}_{uuid.uuid4().hex[:8]}.{ext}'
    filepath = os.path.join(uploads_dir, filename)

    try:
        file.save(filepath)
        avatar_url = f'/uploads/avatars/{filename}'
        user.avatar_url = avatar_url
        db.session.commit()
        info(f"用户 {user.username} 头像已更新")
        return jsonify({
            'message': '头像上传成功',
            'avatar_url': avatar_url,
            'user': {
                'id': user.id,
                'username': user.username,
                'avatar_url': user.avatar_url,
                'is_admin': user.is_admin
            }
        }), 200
    except Exception as e:
        db.session.rollback()
        if os.path.exists(filepath):
            try:
                os.remove(filepath)
            except Exception:
                pass
        current_app.logger.exception(e)
        return jsonify({'error': '头像保存失败'}), 500


@upload_bp.route('/models/<int:model_id>/avatar', methods=['POST'])
@login_required
def upload_model_avatar(model_id: int):
    """
    上传模型头像
    multipart/form-data, 字段名: avatar 或 file
    """
    if 'avatar' not in request.files and 'file' not in request.files:
        return jsonify({'error': '请选择要上传的头像文件'}), 400

    file = request.files.get('avatar') or request.files.get('file')
    if not file or file.filename == '':
        return jsonify({'error': '请选择要上传的头像文件'}), 400

    if not _allowed_file(file.filename):
        return jsonify({'error': '仅支持 png、jpg、jpeg、gif、webp 格式'}), 400

    file.seek(0, 2)
    size = file.tell()
    file.seek(0)
    if size > MAX_AVATAR_SIZE:
        return jsonify({'error': '头像大小不能超过 2MB'}), 400

    model = AIModel.query.get(model_id)
    if not model:
        return jsonify({'error': '模型不存在'}), 404

    uploads_dir = _get_uploads_dir()
    ext = file.filename.rsplit('.', 1)[1].lower()
    filename = f'model_{model_id}_{uuid.uuid4().hex[:8]}.{ext}'
    filepath = os.path.join(uploads_dir, filename)

    try:
        file.save(filepath)
        avatar_url = f'/uploads/avatars/{filename}'
        model.avatar_url = avatar_url
        db.session.commit()
        info(f"模型 {model.name} 头像已更新")
        return jsonify({
            'message': '头像上传成功',
            'avatar_url': avatar_url,
            'model': model.to_dict()
        }), 200
    except Exception as e:
        db.session.rollback()
        if os.path.exists(filepath):
            try:
                os.remove(filepath)
            except Exception:
                pass
        current_app.logger.exception(e)
        return jsonify({'error': '头像保存失败'}), 500
