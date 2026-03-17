"""
计划任务数据模型
支持两种类型：message=向 AI 发送消息，notify_user=向用户发送消息
message：消息放入统一会话，由 AI 处理
notify_user：通过聊天工具（飞书/企业微信）向可通知用户推送
支持 cron 表达式，可设置仅执行一次（run_once）
"""
from datetime import datetime

from app.models.base import db


def _now_beijing():
    from utils.datetime_utils import now_beijing
    return now_beijing()


def _old_to_cron(scheduled_time: str, days_of_week: str) -> str:
    """将旧格式 scheduled_time + days_of_week 转为 cron 表达式"""
    try:
        h, m = map(int, (scheduled_time or '09:00').strip().split(':'))
    except (ValueError, AttributeError):
        return '0 9 * * *'
    dow = (days_of_week or '0,1,2,3,4,5,6').strip()
    if not dow or dow == '0,1,2,3,4,5,6':
        return f'{m} {h} * * *'
    parts = [x.strip() for x in dow.split(',') if x.strip()]
    if len(parts) == 1:
        return f'{m} {h} * * {parts[0]}'
    if len(parts) == 5 and set(parts) == {'1', '2', '3', '4', '5'}:
        return f'{m} {h} * * 1-5'
    return f'{m} {h} * * {",".join(sorted(parts))}'


# 计划任务类型
TASK_TYPE_MESSAGE = 'message'      # 向 AI 发送消息，由 AI 处理
TASK_TYPE_NOTIFY_USER = 'notify_user'  # 向用户发送消息（通过聊天工具推送）


class PlanTask(db.Model):
    """
    计划任务模型
    task_type: message=向 AI 发送消息，notify_user=向用户发送消息
    cron_expression: 标准 5 段 cron（分 时 日 月 周），如 "0 9 * * *" 表示每天 9:00
    run_once: 仅执行一次，执行后自动停用
    """
    __tablename__ = 'plan_task'

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False, comment='任务标题，必填')
    task_type = db.Column(db.String(20), default=TASK_TYPE_MESSAGE, nullable=False, comment='message=向AI发送, notify_user=向用户发送')
    # cron 表达式：分 时 日 月 周，如 "0 9 * * *" 每天 9:00，"0 9 * * 1-5" 工作日 9:00
    cron_expression = db.Column(db.String(80), nullable=True, comment='cron 表达式')
    # 仅执行一次，执行后自动停用
    run_once = db.Column(db.Boolean, default=False, comment='仅执行一次')
    message_content = db.Column(db.Text, nullable=False, comment='要发送给 AI 的消息内容')
    is_active = db.Column(db.Boolean, default=True, comment='是否启用')
    created_at = db.Column(db.DateTime, default=_now_beijing, comment='创建时间（北京时间）')
    updated_at = db.Column(db.DateTime, default=_now_beijing, onupdate=_now_beijing, comment='更新时间（北京时间）')
    last_run_at = db.Column(db.DateTime, nullable=True, comment='上次执行时间')
    last_run_status = db.Column(db.String(20), nullable=True, comment='上次执行状态：success/failed')
    last_run_error = db.Column(db.Text, nullable=True, comment='上次执行失败时的错误信息')
    # 兼容旧数据（迁移后可为空）
    scheduled_time = db.Column(db.String(10), nullable=True, comment='已废弃，用 cron_expression')
    days_of_week = db.Column(db.String(20), nullable=True, comment='已废弃，用 cron_expression')

    def get_effective_cron(self) -> str:
        """获取有效的 cron 表达式（兼容旧数据）"""
        if self.cron_expression and self.cron_expression.strip():
            return self.cron_expression.strip()
        return _old_to_cron(self.scheduled_time or '09:00', self.days_of_week or '0,1,2,3,4,5,6')

    def get_next_run_at(self):
        """获取下次执行时间（datetime），用于排序。解析失败或停用任务返回 None"""
        if not self.is_active:
            return None
        try:
            from croniter import croniter
            from utils.datetime_utils import now_beijing
            cron_expr = self.get_effective_cron()
            if not cron_expr:
                return None
            now = now_beijing()
            cron = croniter(cron_expr, now, ret_type=datetime)
            return cron.get_next(datetime)
        except Exception:
            return None

    def get_schedule_display(self) -> str:
        """
        获取计划时间的可读展示
        - run_once：显示执行时间，如「2026年3月16日 23:59执行」
        - 重复执行：显示下次执行时间，如「下次执行：2026年3月17日 09:00」
        """
        try:
            from croniter import croniter
            from utils.datetime_utils import now_beijing
        except ImportError:
            return self.get_effective_cron() or ''

        cron_expr = self.get_effective_cron()
        if not cron_expr:
            return ''

        try:
            now = now_beijing()
            cron = croniter(cron_expr, now, ret_type=datetime)
            next_run = cron.get_next(datetime)
            # 格式：2026年3月16日 23:59
            fmt = f'{next_run.year}年{next_run.month}月{next_run.day}日 {next_run.hour:02d}:{next_run.minute:02d}'
            if self.run_once:
                return f'{fmt}执行'
            return f'下次执行：{fmt}'
        except Exception:
            return self.get_effective_cron() or ''

    def to_dict(self):
        """转换为字典"""
        return {
            'id': self.id,
            'title': self.title or '',
            'task_type': self.task_type,
            'cron_expression': self.get_effective_cron(),
            'run_once': self.run_once,
            'schedule_display': self.get_schedule_display(),
            'message_content': self.message_content,
            'is_active': self.is_active,
            'last_run_at': self.last_run_at.isoformat() if self.last_run_at else None,
            'last_run_status': self.last_run_status,
            'last_run_error': self.last_run_error,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }

    @classmethod
    def init_default_plan_tasks(cls):
        """初始化默认计划任务：清理项目日志（每月1号凌晨2点向 AI 发送清理指令）"""
        from app.models.system_context import SystemContext

        logs_path = SystemContext.get_project_logs_path()
        message_content = f'清理一月以前的项目日志，日志目录：{logs_path}'

        existing = cls.query.filter_by(title='清理项目日志').first()
        if not existing:
            task = cls(
                title='清理项目日志',
                task_type=TASK_TYPE_MESSAGE,
                cron_expression='0 2 1 * *',  # 每月1号凌晨2点
                run_once=False,
                message_content=message_content,
                is_active=True,
            )
            db.session.add(task)
            db.session.commit()
