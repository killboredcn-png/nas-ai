"""
用户模型
"""
from typing import Optional
from werkzeug.security import generate_password_hash, check_password_hash

from app.models.base import db


class User(db.Model):
    """用户模型 - 单用户模式"""
    __tablename__ = 'users'

    id: int = db.Column(db.Integer, primary_key=True)
    username: str = db.Column(db.String(64), unique=True, nullable=False, index=True)
    password_hash: str = db.Column(db.String(256), nullable=False)
    avatar_url: str = db.Column(db.String(512), nullable=True)  # 用户头像 URL
    is_admin: bool = db.Column(db.Boolean, default=True)

    def set_password(self, password: str) -> None:
        """设置密码"""
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        """验证密码"""
        return check_password_hash(self.password_hash, password)

    def __repr__(self) -> str:
        return f'<User {self.username}>'
