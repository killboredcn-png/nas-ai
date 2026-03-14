"""
聊天工具用户模型
记录向机器人发送过消息的用户，用于 AI 主动通知
"""
from app.models.base import db


def _now_beijing():
    from utils.datetime_utils import now_beijing
    return now_beijing()


class ChatToolUser(db.Model):
    """
    聊天工具用户
    记录向机器人发送消息的用户，可选择是否允许 AI 主动通知
    """
    __tablename__ = 'chat_tool_user'

    id = db.Column(db.Integer, primary_key=True)
    chat_tool_id = db.Column(db.Integer, db.ForeignKey('chat_tool.id'), nullable=False, comment='所属聊天工具')
    platform_user_id = db.Column(db.String(128), nullable=False, comment='平台用户ID，如飞书 open_id')
    platform_user_name = db.Column(db.String(128), nullable=True, comment='平台用户名称')
    platform = db.Column(db.String(50), nullable=False, default='feishu', comment='平台类型')
    can_notify = db.Column(db.Boolean, default=False, comment='是否允许 AI 主动通知')
    last_message_at = db.Column(db.DateTime, nullable=True, comment='最后发送消息时间（北京时间）')
    created_at = db.Column(
        db.DateTime,
        default=_now_beijing,
        comment='创建时间（北京时间）'
    )
    updated_at = db.Column(
        db.DateTime,
        default=_now_beijing,
        onupdate=_now_beijing,
        comment='更新时间（北京时间）'
    )

    __table_args__ = (
        db.UniqueConstraint('chat_tool_id', 'platform_user_id', name='uq_chat_tool_platform_user'),
    )

    def to_dict(self):
        return {
            'id': self.id,
            'chat_tool_id': self.chat_tool_id,
            'platform_user_id': self.platform_user_id,
            'platform_user_name': self.platform_user_name or '',
            'platform': self.platform,
            'can_notify': self.can_notify,
            'last_message_at': self.last_message_at.isoformat() if self.last_message_at else None,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }
