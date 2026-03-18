"""
聊天消息模型
统一支持前端聊天和聊天工具的消息，含工具调用链（assistant+tool 结果）
"""
from typing import Dict, Any

from app.models.base import db


def _now_beijing():
    from utils.datetime_utils import now_beijing
    return now_beijing()


class ChatMessage(db.Model):
    """
    聊天消息模型
    统一存储前端和聊天工具的消息，含工具调用结果（role=assistant, content 为紧凑 JSON）
    """
    __tablename__ = 'chat_messages'

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey('chat_sessions.id'), nullable=True)
    model_id = db.Column(db.Integer, db.ForeignKey('ai_models.id'), nullable=False)
    model_name = db.Column(db.String(100), nullable=True, comment='模型名称，保存时写入便于展示和历史追溯')
    role = db.Column(db.String(20), nullable=False)  # 'user' or 'assistant'（含工具调用结果）
    content = db.Column(db.Text, nullable=False)
    platform_message_id = db.Column(db.String(128), nullable=True, comment='平台消息ID，如飞书 message_id')
    platform_user_name = db.Column(db.String(128), nullable=True, comment='发送者名称，群聊时每条消息可不同')
    chat_tool_name = db.Column(db.String(100), nullable=True, comment='来源聊天工具名称，如企业微信、飞书')
    created_at = db.Column(db.DateTime, default=_now_beijing, comment='创建时间（北京时间）')

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        model_name = self.model_name
        if model_name is None and self.model:
            model_name = self.model.name
        d = {
            'id': self.id,
            'session_id': self.session_id,
            'model_id': self.model_id,
            'model_name': model_name,
            'role': self.role,
            'content': self.content,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }
        if self.platform_user_name is not None:
            d['platform_user_name'] = self.platform_user_name
        if self.chat_tool_name is not None:
            d['chat_tool_name'] = self.chat_tool_name
        return d

    def __repr__(self) -> str:
        return f'<ChatMessage {self.role} at {self.created_at}>'
