"""
知识库模型模块
"""
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List

from app.models.base import db


class KnowledgeBase(db.Model):
    """知识库模型"""
    __tablename__ = 'knowledge_base'

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)  # 知识标题
    content = db.Column(db.Text, nullable=False)  # 知识内容
    category = db.Column(db.String(100), nullable=True)  # 分类
    tags = db.Column(db.JSON, default=list)  # 标签列表
    extra_data = db.Column(db.JSON, default=dict)  # 额外元数据
    is_active = db.Column(db.Boolean, default=True)  # 是否启用
    vector_id = db.Column(db.String(100), unique=True, nullable=True)  # 向量数据库中的 ID
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc)
    )

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            'id': self.id,
            'title': self.title,
            'content': self.content,
            'category': self.category,
            'tags': self.tags,
            'extra_data': self.extra_data,
            'is_active': self.is_active,
            'vector_id': self.vector_id,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }

    def __repr__(self) -> str:
        return f'<KnowledgeBase {self.title}>'
