"""
计划任务技能下的工具
管理计划任务：新增、删除、更新、查询
支持两种类型：message=向AI发送，notify_user=向用户发送
支持 cron 表达式和 run_once（仅执行一次）
"""
from typing import Any, Dict, List

from app.tools.base import ToolRegistry
from app.models.plan_task import PlanTask, TASK_TYPE_MESSAGE, TASK_TYPE_NOTIFY_USER
from app.models.base import db


TYPE_LABELS = {TASK_TYPE_MESSAGE: '向AI', TASK_TYPE_NOTIFY_USER: '向用户'}


def _get_schedule_display(cron: str, run_once: bool) -> str:
    """将 cron 转为可读执行时间（与 PlanTask.get_schedule_display 逻辑一致）"""
    if not cron:
        return ''
    try:
        from croniter import croniter
        from datetime import datetime
        from utils.datetime_utils import now_beijing
        now = now_beijing()
        cron_obj = croniter(cron.strip(), now, ret_type=datetime)
        next_run = cron_obj.get_next(datetime)
        fmt = f'{next_run.year}年{next_run.month}月{next_run.day}日 {next_run.hour:02d}:{next_run.minute:02d}'
        return f'{fmt}执行' if run_once else f'下次执行：{fmt}'
    except Exception:
        return cron


def _result_to_string(result, success):
    """将工具结果转为人类可读的简略展示"""
    if not success:
        return str(result.get('error', result)) if isinstance(result, dict) else str(result)
    if isinstance(result, dict):
        if 'tasks' in result:
            tasks = result.get('tasks', [])
            if not tasks:
                return '当前没有计划任务'
            items = [
                f"[{t.get('id')}] {t.get('title') or '未命名'} {TYPE_LABELS.get(t.get('task_type'), t.get('task_type', ''))} {t.get('schedule_display') or t.get('cron_expression')}"
                for t in tasks[:8]
            ]
            return f"共 {len(tasks)} 个计划任务：{'；'.join(items)}{'...' if len(tasks) > 8 else ''}"
        if 'task' in result:
            t = result['task']
            title = (t.get('title') or '')[:30]
            if title and len(str(t.get('title', ''))) > 30:
                title += '…'
            msg = (t.get('message_content') or '')[:30]
            if msg and len(str(t.get('message_content', ''))) > 30:
                msg += '…'
            tt = TYPE_LABELS.get(t.get('task_type'), t.get('task_type', ''))
            time_desc = _get_schedule_display(t.get('cron_expression') or '', t.get('run_once', False))
            if title or msg:
                return f"新增了计划任务：{title or msg}（{tt}，{time_desc or t.get('cron_expression')}）"
            return f"新增了计划任务 id={t.get('id')}，{tt}，{time_desc or t.get('cron_expression')}"
        if 'deleted' in result:
            return f"已删除计划任务 id={result.get('deleted')}"
        if 'updated' in result:
            t = result.get('task', {})
            return f"已更新计划任务 id={result.get('updated') or t.get('id')}"
    return str(result)


def _validate_cron(expr: str) -> bool:
    try:
        from croniter import croniter
        croniter(expr)
        return True
    except Exception:
        return False


@ToolRegistry.register(
    name='plan_task_list',
    description='查询所有计划任务，返回任务列表（含 id、任务类型、cron、是否仅执行一次、消息内容、是否启用）。任务类型：向AI=message，向用户=notify_user',
    parameters={
        'type': 'object',
        'properties': {},
        'required': [],
    },
    result_to_string=_result_to_string,
)
def plan_task_list() -> tuple:
    """查询所有计划任务"""
    tasks = PlanTask.query.order_by(PlanTask.created_at.desc()).all()
    return True, {'tasks': [t.to_dict() for t in tasks]}


@ToolRegistry.register(
    name='plan_task_add',
    description='新增计划任务。task_type: message=向AI发送消息由AI处理，notify_user=向用户发送消息（通过飞书/企业微信推送）。cron_expression 为 5 段 cron。run_once 为 true 时仅执行一次',
    parameters={
        'type': 'object',
        'properties': {
            'title': {
                'type': 'string',
                'description': '任务标题，必填',
            },
            'task_type': {
                'type': 'string',
                'description': '任务类型：message=向AI发送，notify_user=向用户发送',
                'enum': ['message', 'notify_user'],
            },
            'message_content': {
                'type': 'string',
                'description': '消息内容。向AI时作为用户消息，向用户时直接推送',
            },
            'cron_expression': {
                'type': 'string',
                'description': 'cron 表达式，5 段：分 时 日 月 周。例：0 9 * * * 每天 9:00',
            },
            'run_once': {
                'type': 'boolean',
                'description': '是否仅执行一次，执行后自动停用',
            },
        },
        'required': ['title', 'message_content', 'cron_expression'],
    },
    result_to_string=_result_to_string,
)
def plan_task_add(title: str, message_content: str, cron_expression: str, task_type: str = TASK_TYPE_MESSAGE, run_once: bool = False) -> tuple:
    """新增计划任务"""
    t = (title or '').strip()
    if not t:
        return False, {'error': '任务标题不能为空'}
    msg = (message_content or '').strip()
    if not msg:
        return False, {'error': '消息内容不能为空'}
    expr = (cron_expression or '').strip()
    if not _validate_cron(expr):
        return False, {'error': 'cron 表达式格式错误，应为 5 段：分 时 日 月 周，如 "0 9 * * *"'}
    tt = (task_type or TASK_TYPE_MESSAGE).strip()
    if tt not in (TASK_TYPE_MESSAGE, TASK_TYPE_NOTIFY_USER):
        tt = TASK_TYPE_MESSAGE
    task = PlanTask(
        title=t,
        task_type=tt,
        cron_expression=expr,
        run_once=bool(run_once),
        message_content=msg,
        is_active=True,
        scheduled_time='09:00',  # 兼容旧表 NOT NULL，实际用 cron_expression
        days_of_week='0,1,2,3,4,5,6',
    )
    db.session.add(task)
    db.session.commit()
    return True, {'task': task.to_dict()}


@ToolRegistry.register(
    name='plan_task_delete',
    description='删除计划任务',
    parameters={
        'type': 'object',
        'properties': {
            'task_id': {
                'type': 'integer',
                'description': '要删除的计划任务 ID，可通过 plan_task_list 查询',
            },
        },
        'required': ['task_id'],
    },
    result_to_string=_result_to_string,
)
def plan_task_delete(task_id: int) -> tuple:
    """删除计划任务"""
    task = PlanTask.query.get(task_id)
    if not task:
        return False, {'error': f'计划任务 id={task_id} 不存在'}
    db.session.delete(task)
    db.session.commit()
    return True, {'deleted': task_id}


@ToolRegistry.register(
    name='plan_task_update',
    description='更新计划任务。可修改 task_type（message/notify_user）、message_content、cron_expression、run_once、is_active。传入 task_id 和要修改的字段即可',
    parameters={
        'type': 'object',
        'properties': {
            'task_id': {
                'type': 'integer',
                'description': '要更新的计划任务 ID，可通过 plan_task_list 查询',
            },
            'title': {
                'type': 'string',
                'description': '任务标题，可选，传入则覆盖',
            },
            'task_type': {
                'type': 'string',
                'description': '任务类型：message=向AI发送，notify_user=向用户发送',
                'enum': ['message', 'notify_user'],
            },
            'message_content': {
                'type': 'string',
                'description': '消息内容',
            },
            'cron_expression': {
                'type': 'string',
                'description': 'cron 表达式，5 段：分 时 日 月 周',
            },
            'run_once': {
                'type': 'boolean',
                'description': '是否仅执行一次',
            },
            'is_active': {
                'type': 'boolean',
                'description': '是否启用',
            },
        },
        'required': ['task_id'],
    },
    result_to_string=_result_to_string,
)
def plan_task_update(
    task_id: int,
    title: str = None,
    task_type: str = None,
    message_content: str = None,
    cron_expression: str = None,
    run_once: bool = None,
    is_active: bool = None,
) -> tuple:
    """更新计划任务"""
    task = PlanTask.query.get(task_id)
    if not task:
        return False, {'error': f'计划任务 id={task_id} 不存在'}
    if title is not None:
        t = (title or '').strip()
        if not t:
            return False, {'error': '任务标题不能为空'}
        task.title = t
    if task_type is not None:
        tt = (task_type or '').strip()
        if tt in (TASK_TYPE_MESSAGE, TASK_TYPE_NOTIFY_USER):
            task.task_type = tt
    if message_content is not None:
        msg = (message_content or '').strip()
        if not msg:
            return False, {'error': '消息内容不能为空'}
        task.message_content = msg
    if cron_expression is not None:
        expr = (cron_expression or '').strip()
        if not _validate_cron(expr):
            return False, {'error': 'cron 表达式格式错误，应为 5 段：分 时 日 月 周，如 "0 9 * * *"'}
        task.cron_expression = expr
    if run_once is not None:
        task.run_once = bool(run_once)
    if is_active is not None:
        task.is_active = bool(is_active)
    db.session.commit()
    return True, {'updated': task_id, 'task': task.to_dict()}
