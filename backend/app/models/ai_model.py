from app.models.base import db
from datetime import datetime


class AIModel(db.Model):
    """AI 模型配置"""
    __tablename__ = 'ai_models'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)  # 模型名称，如 gpt-4, claude-3
    provider = db.Column(db.String(50), nullable=False)  # 提供商，如 openai, anthropic
    api_key = db.Column(db.String(256), nullable=False)  # API 密钥
    api_base = db.Column(db.String(256), nullable=True)  # API 基础 URL（可选，用于兼容服务）
    is_active = db.Column(db.Boolean, default=False)  # 是否为当前激活的模型
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        """转换为字典（不包含 api_key）"""
        return {
            'id': self.id,
            'name': self.name,
            'provider': self.provider,
            'api_base': self.api_base,
            'is_active': self.is_active,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }

    def __repr__(self):
        return f'<AIModel {self.name}>'


class ChatMessage(db.Model):
    """聊天消息"""
    __tablename__ = 'chat_messages'

    id = db.Column(db.Integer, primary_key=True)
    model_id = db.Column(db.Integer, db.ForeignKey('ai_models.id'), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # 'user' or 'assistant'
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    model = db.relationship('AIModel', backref='messages')

    def to_dict(self):
        return {
            'id': self.id,
            'model_id': self.model_id,
            'role': self.role,
            'content': self.content,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

    def __repr__(self):
        return f'<ChatMessage {self.role} at {self.created_at}>'
