"""
聊天工具数据模型
用于存储聊天平台（如企业微信）的配置信息
"""
from app.models.base import db


def _now_beijing():
    from utils.datetime_utils import now_beijing
    return now_beijing()


class ChatTool(db.Model):
    """
    聊天工具模型
    用于配置接入的聊天平台（企业微信等），后续可扩展飞书、钉钉等
    """
    __tablename__ = 'chat_tool'

    id = db.Column(db.Integer, primary_key=True)
    platform = db.Column(db.String(50), nullable=False, comment='平台类型：wecom=企业微信')
    name = db.Column(db.String(100), nullable=False, comment='显示名称')
    config = db.Column(db.JSON, nullable=True, comment='平台配置，如 corpid、corpsecret、agent_id 等')
    is_active = db.Column(db.Boolean, default=True, comment='是否启用')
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

    def to_dict(self):
        """转换为字典，config 中敏感字段脱敏"""
        config_safe = dict(self.config) if self.config else {}
        # 脱敏：各类密钥不返回明文
        for key in ('corpsecret', 'secret', 'encoding_aes_key', 'token', 'app_secret', 'client_secret'):
            if key in config_safe and config_safe[key]:
                config_safe[key] = '****'
        return {
            'id': self.id,
            'platform': self.platform,
            'name': self.name,
            'config': config_safe,
            'is_active': self.is_active,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }
