"""
AI模型配置模型
"""
from typing import Optional, Dict, Any

from app.models.base import db


def _now_beijing():
    from utils.datetime_utils import now_beijing
    return now_beijing()


class AIModel(db.Model):
    """AI 模型配置模型"""
    __tablename__ = 'ai_models'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    provider = db.Column(db.String(50), nullable=False)
    api_key = db.Column(db.String(256), nullable=False)
    api_base = db.Column(db.String(256), nullable=True)
    avatar_url = db.Column(db.String(512), nullable=True)  # 模型头像 URL
    is_active = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=_now_beijing, comment='创建时间（北京时间）')
    updated_at = db.Column(
        db.DateTime,
        default=_now_beijing,
        onupdate=_now_beijing,
        comment='更新时间（北京时间）'
    )

    # 关系定义
    sessions = db.relationship(
        'ChatSession',
        backref='model',
        lazy='dynamic',
        cascade='all, delete-orphan'
    )
    messages = db.relationship(
        'ChatMessage',
        backref='model',
        lazy='dynamic',
        cascade='all, delete-orphan'
    )

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典（不包含 api_key）"""
        return {
            'id': self.id,
            'name': self.name,
            'provider': self.provider,
            'api_base': self.api_base,
            'avatar_url': self.avatar_url,
            'is_active': self.is_active,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }

    def __repr__(self) -> str:
        return f'<AIModel {self.name}>'

