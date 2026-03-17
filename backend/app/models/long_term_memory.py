"""
长期记忆数据模型
存储为一个个记忆片段，支持关键字和 RAG 相似度检索
"""
from app.models.base import db


def _now_beijing():
    from utils.datetime_utils import now_beijing
    return now_beijing()


class LongTermMemory(db.Model):
    """
    长期记忆模型
    每个记忆片段包含内容、关键字，可选存储 embedding 用于 RAG 相似度检索
    """
    __tablename__ = 'long_term_memory'

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=True, comment='分类标题，多个片段可共用，如：用户偏好、游戏模式')
    content = db.Column(db.Text, nullable=False, comment='记忆内容')
    keywords = db.Column(db.JSON, nullable=True, comment='关键字列表，用于快速匹配')
    embedding = db.Column(db.JSON, nullable=True, comment='向量 embedding，用于 RAG 相似度检索')
    created_at = db.Column(
        db.DateTime,
        default=_now_beijing,
        comment='创建时间（北京时间）'
    )

    def to_dict(self):
        """转换为字典"""
        return {
            'id': self.id,
            'title': self.title,
            'content': self.content,
            'keywords': self.keywords or [],
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }
