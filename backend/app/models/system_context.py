"""
系统上下文数据模型
用于存储 NAS 系统的关键参数和信息
"""
from datetime import datetime, timezone
from app.models.base import db


class SystemContext(db.Model):
    """
    系统上下文模型
    用于存储 AI 需要知道的系统参数和用户配置信息
    """
    __tablename__ = 'system_context'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False, comment='配置名称')
    value = db.Column(db.Text, nullable=True, comment='配置值')
    is_active = db.Column(db.Boolean, default=True, comment='是否启用')
    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        comment='创建时间'
    )
    updated_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        comment='更新时间'
    )

    def to_dict(self):
        """转换为字典"""
        return {
            'id': self.id,
            'name': self.name,
            'value': self.value,
            'is_active': self.is_active,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }

    @classmethod
    def init_default_contexts(cls):
        """初始化默认系统上下文"""
        defaults = [
            {'name': 'NAS 型号', 'value': ''},
            {'name': '下载目录', 'value': '/volume1/downloads'},
            {'name': '媒体文件目录', 'value': '/volume1/media'},
            {'name': '备份文件目录', 'value': '/volume1/backups'},
            {'name': 'Docker 启用', 'value': 'true'},
            {'name': '首选语言', 'value': 'zh-CN'},
            {'name': '时区', 'value': 'Asia/Shanghai'},
        ]

        # 检查表是否存在
        try:
            cls.query.first()
        except Exception:
            # 表不存在，直接返回
            return

        for item in defaults:
            existing = cls.query.filter_by(name=item['name']).first()
            if not existing:
                context = cls(**item)
                db.session.add(context)

        db.session.commit()
