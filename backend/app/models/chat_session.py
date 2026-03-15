"""
聊天会话模型
统一支持前端聊天和聊天工具（飞书等）会话
"""
from typing import Dict, Any

from app.models.base import db


def _now_beijing():
    from utils.datetime_utils import now_beijing
    return now_beijing()


class ChatSession(db.Model):
    """
    聊天会话模型
    source='chat': 前端网页聊天
    source='chat_tool': 聊天工具（飞书等），需设置 chat_tool_id、chat_tool_user_id
    """
    __tablename__ = 'chat_sessions'

    id = db.Column(db.Integer, primary_key=True)
    model_id = db.Column(db.Integer, db.ForeignKey('ai_models.id'), nullable=False)
    title = db.Column(db.String(200), nullable=True)
    source = db.Column(db.String(20), default='chat', nullable=False, comment='chat=前端, chat_tool=聊天工具, plan_task=计划任务')
    chat_tool_id = db.Column(db.Integer, db.ForeignKey('chat_tool.id'), nullable=True, comment='聊天工具ID，仅 source=chat_tool 时')
    chat_tool_user_id = db.Column(db.Integer, db.ForeignKey('chat_tool_user.id'), nullable=True, comment='平台用户ID，私聊时；群聊时为空')
    platform_chat_id = db.Column(db.String(128), nullable=True, comment='平台会话ID，群聊时为 chat_id；私聊时为空')
    created_at = db.Column(db.DateTime, default=_now_beijing, comment='创建时间（北京时间）')
    updated_at = db.Column(
        db.DateTime,
        default=_now_beijing,
        onupdate=_now_beijing,
        comment='更新时间（北京时间）'
    )

    # 关系定义
    messages = db.relationship(
        'ChatMessage',
        backref='session',
        lazy='dynamic',
        cascade='all, delete-orphan'
    )
    chat_tool = db.relationship('ChatTool', backref='sessions')
    chat_tool_user = db.relationship('ChatToolUser', backref='chat_sessions')

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        d = {
            'id': self.id,
            'model_id': self.model_id,
            'model_name': self.model.name if self.model else None,
            'title': self.title or f'会话 {self.id}',
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }
        if self.source == 'chat_tool':
            d['source'] = 'chat_tool'
            d['chat_tool_id'] = self.chat_tool_id
            d['chat_tool_user_id'] = self.chat_tool_user_id
            d['platform_chat_id'] = self.platform_chat_id
            d['chat_tool_name'] = self.chat_tool.name if self.chat_tool else None
            d['platform_user_name'] = (
                self.chat_tool_user.platform_user_name if self.chat_tool_user else None
            )
            d['is_group_chat'] = bool(self.platform_chat_id)
        elif self.source == 'plan_task':
            d['source'] = 'plan_task'
            d['chat_tool_id'] = self.chat_tool_id
            d['chat_tool_name'] = self.chat_tool.name if self.chat_tool else None
            d['platform_user_name'] = '计划任务'
        else:
            d['source'] = 'chat'
        d['message_count'] = self.messages.count()
        return d

    def __repr__(self) -> str:
        return f'<ChatSession {self.id} {self.source} for Model {self.model_id}>'
