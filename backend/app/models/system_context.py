"""
系统上下文数据模型
用于存储 NAS 系统的关键参数和信息
"""
import os
from app.models.base import db


def _now_beijing():
    from utils.datetime_utils import now_beijing
    return now_beijing()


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
    def get_project_logs_path(cls) -> str:
        """获取项目日志目录的绝对路径（backend/logs）"""
        backend_dir = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
        return os.path.abspath(os.path.join(backend_dir, 'logs'))

    @classmethod
    def init_default_contexts(cls):
        """初始化默认系统上下文：工作目录、项目日志"""
        backend_dir = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
        project_root = os.path.dirname(backend_dir)
        workspace_path = os.path.abspath(os.path.join(project_root, 'workspace'))
        logs_path = os.path.abspath(os.path.join(backend_dir, 'logs'))

        # 工作目录（可能已存在）
        existing = cls.query.filter_by(name='工作目录').first()
        if existing:
            if existing.value != workspace_path:
                existing.value = workspace_path
                db.session.commit()
        else:
            ctx = cls(name='工作目录', value=workspace_path)
            db.session.add(ctx)
            db.session.commit()

        # 项目日志：本项目的日志目录
        existing_logs = cls.query.filter_by(name='项目日志').first()
        if existing_logs:
            if existing_logs.value != logs_path:
                existing_logs.value = logs_path
                db.session.commit()
        else:
            ctx_logs = cls(name='项目日志', value=logs_path)
            db.session.add(ctx_logs)
            db.session.commit()

