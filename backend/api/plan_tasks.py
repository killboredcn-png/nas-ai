"""
计划任务 API
"""
from flask import Blueprint, jsonify, request

from app.models.plan_task import PlanTask, TASK_TYPE_MESSAGE, TASK_TYPE_NOTIFY_USER
from app.models.base import db
from utils.decorators import login_required


plan_tasks_bp = Blueprint('plan_tasks', __name__)


VALID_TASK_TYPES = (TASK_TYPE_MESSAGE, TASK_TYPE_NOTIFY_USER)


def _validate_cron(expr: str) -> bool:
    """校验 cron 表达式（5 段：分 时 日 月 周）"""
    if not expr or not isinstance(expr, str):
        return False
    expr = expr.strip()
    parts = expr.split()
    if len(parts) != 5:
        return False
    try:
        from croniter import croniter
        croniter(expr)
        return True
    except Exception:
        return False


@plan_tasks_bp.route('/plan-tasks/parse-schedule', methods=['GET'])
@login_required
def parse_schedule():
    """解析 cron 表达式，返回可读的执行时间展示（用于表单预览）"""
    cron_expr = (request.args.get('cron_expression') or '').strip()
    run_once = request.args.get('run_once', 'false').lower() in ('true', '1', 'yes')
    if not cron_expr:
        return jsonify({'success': True, 'schedule_display': ''}), 200
    if not _validate_cron(cron_expr):
        return jsonify({'success': False, 'error': 'cron 表达式格式错误', 'schedule_display': ''}), 400
    try:
        from croniter import croniter
        from utils.datetime_utils import now_beijing
        from datetime import datetime
        now = now_beijing()
        cron = croniter(cron_expr, now, ret_type=datetime)
        next_run = cron.get_next(datetime)
        fmt = f'{next_run.year}年{next_run.month}月{next_run.day}日 {next_run.hour:02d}:{next_run.minute:02d}'
        if run_once:
            display = f'{fmt}执行'
        else:
            display = f'下次执行：{fmt}'
        return jsonify({'success': True, 'schedule_display': display}), 200
    except Exception as e:
        return jsonify({'success': False, 'error': str(e), 'schedule_display': ''}), 400


def _sort_key_for_display(task):
    """排序键：启用的按下次执行时间升序（最近的在前面），停用的排最后"""
    from datetime import datetime
    far_future = datetime(2099, 12, 31)  # 无法解析或停用时排最后
    if not task.is_active:
        return (1, far_future)  # 停用的排最后
    next_run = task.get_next_run_at()
    if next_run is None:
        return (0, far_future)  # 启用但无法解析 cron 的排启用组末尾
    return (0, next_run)


@plan_tasks_bp.route('/plan-tasks', methods=['GET'])
@login_required
def get_plan_tasks():
    """获取所有计划任务，按下次执行时间排序（最近在前），停用的在最下面"""
    tasks = PlanTask.query.all()
    tasks = sorted(tasks, key=_sort_key_for_display)
    return jsonify({
        'success': True,
        'data': [t.to_dict() for t in tasks],
    }), 200


@plan_tasks_bp.route('/plan-tasks', methods=['POST'])
@login_required
def create_plan_task():
    """新增计划任务"""
    data = request.get_json() or {}
    title = (data.get('title') or '').strip()
    message_content = (data.get('message_content') or '').strip()
    cron_expression = (data.get('cron_expression') or '').strip()
    run_once = bool(data.get('run_once', False))
    task_type = (data.get('task_type') or TASK_TYPE_MESSAGE).strip()
    if task_type not in VALID_TASK_TYPES:
        task_type = TASK_TYPE_MESSAGE

    if not title:
        return jsonify({'success': False, 'error': '任务标题不能为空'}), 400
    if not message_content:
        return jsonify({'success': False, 'error': '消息内容不能为空'}), 400
    if not _validate_cron(cron_expression):
        return jsonify({
            'success': False,
            'error': 'cron 表达式格式错误，应为 5 段：分 时 日 月 周，如 "0 9 * * *" 表示每天 9:00'
        }), 400

    task = PlanTask(
        title=title,
        task_type=task_type,
        cron_expression=cron_expression,
        run_once=run_once,
        message_content=message_content,
        is_active=True,
        scheduled_time='09:00',  # 兼容旧表 NOT NULL，实际用 cron_expression
        days_of_week='0,1,2,3,4,5,6',
    )
    db.session.add(task)
    db.session.commit()
    return jsonify({'success': True, 'data': task.to_dict()}), 201


@plan_tasks_bp.route('/plan-tasks/<int:task_id>', methods=['PUT'])
@login_required
def update_plan_task(task_id):
    """更新计划任务"""
    task = PlanTask.query.get(task_id)
    if not task:
        return jsonify({'success': False, 'error': '计划任务不存在'}), 404

    data = request.get_json() or {}
    if 'title' in data:
        v = (data['title'] or '').strip()
        if not v:
            return jsonify({'success': False, 'error': '任务标题不能为空'}), 400
        task.title = v
    if 'task_type' in data:
        v = (data['task_type'] or '').strip()
        if v in VALID_TASK_TYPES:
            task.task_type = v
    if 'message_content' in data:
        v = (data['message_content'] or '').strip()
        if not v:
            return jsonify({'success': False, 'error': '消息内容不能为空'}), 400
        task.message_content = v
    if 'cron_expression' in data:
        v = (data['cron_expression'] or '').strip()
        if not _validate_cron(v):
            return jsonify({'success': False, 'error': 'cron 表达式格式错误'}), 400
        task.cron_expression = v
    if 'run_once' in data:
        task.run_once = bool(data['run_once'])
    if 'is_active' in data:
        task.is_active = bool(data['is_active'])

    db.session.commit()
    return jsonify({'success': True, 'data': task.to_dict()}), 200


@plan_tasks_bp.route('/plan-tasks/<int:task_id>', methods=['DELETE'])
@login_required
def delete_plan_task(task_id):
    """删除计划任务"""
    task = PlanTask.query.get(task_id)
    if not task:
        return jsonify({'success': False, 'error': '计划任务不存在'}), 404
    db.session.delete(task)
    db.session.commit()
    return jsonify({'success': True}), 200


@plan_tasks_bp.route('/plan-tasks/<int:task_id>/run', methods=['POST'])
@login_required
def run_plan_task(task_id):
    """立即执行一次计划任务（用于测试）"""
    from services.plan_task_service import execute_plan_task
    task = PlanTask.query.get(task_id)
    if not task:
        return jsonify({'success': False, 'error': '计划任务不存在'}), 404
    success, err = execute_plan_task(task)
    if success:
        return jsonify({'success': True, 'message': '执行成功'}), 200
    return jsonify({'success': False, 'error': err or '执行失败'}), 500
