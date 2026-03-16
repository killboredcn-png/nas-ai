"""
计划任务调度器
每分钟检查一次，执行到期的计划任务
使用 croniter 解析 cron 表达式
仅执行一次（run_once）的任务，执行结束后次日自动删除
"""
from datetime import datetime, time
from typing import Optional

from app import create_app
from app.models.plan_task import PlanTask
from app.models.base import db
from utils.datetime_utils import now_beijing
from utils.logger import logger
from services.plan_task_service import execute_plan_task


def _should_run_now(task: PlanTask) -> bool:
    """
    判断任务是否应在当前分钟执行
    使用 croniter 解析 cron 表达式
    run_once 任务执行后由 execute_plan_task 侧停用
    """
    try:
        from croniter import croniter
    except ImportError:
        logger.warning('[计划任务调度] croniter 未安装，无法解析 cron')
        return False

    now = now_beijing()
    cron_expr = task.get_effective_cron()
    if not cron_expr:
        return False

    try:
        cron = croniter(cron_expr, now, ret_type=datetime)
        prev_run = cron.get_prev()
        # 若上一次触发时间与当前时间在同一分钟内，则应执行
        if prev_run and abs((now - prev_run).total_seconds()) < 90:
            if task.last_run_at and (now - task.last_run_at).total_seconds() < 55:
                return False  # 同一分钟内不重复执行
            return True
    except Exception as e:
        logger.warning('[计划任务调度] cron 解析失败 task_id=%s expr=%s: %s', task.id, cron_expr, e)
        return False
    return False


def _cleanup_run_once_tasks() -> None:
    """删除已执行且已过次日的 run_once 任务"""
    now = now_beijing()
    today_start = datetime.combine(now.date(), time.min)
    to_delete = PlanTask.query.filter(
        PlanTask.run_once == True,
        PlanTask.is_active == False,
        PlanTask.last_run_at != None,
        PlanTask.last_run_at < today_start,
    ).all()
    for t in to_delete:
        db.session.delete(t)
        logger.info('[计划任务调度] 已删除次日 run_once 任务 task_id=%s', t.id)
    if to_delete:
        db.session.commit()


def run_due_plan_tasks() -> None:
    """执行所有到期的计划任务"""
    app = create_app()
    with app.app_context():
        try:
            _cleanup_run_once_tasks()
            tasks = PlanTask.query.filter_by(is_active=True).all()
            for task in tasks:
                if _should_run_now(task):
                    run_once = task.run_once
                    logger.info('[计划任务调度] 开始执行 task_id=%s', task.id)
                    success, err = execute_plan_task(task)
                    if success:
                        logger.info('[计划任务调度] 执行成功 task_id=%s', task.id)
                        if run_once:
                            t = PlanTask.query.get(task.id)
                            if t:
                                t.is_active = False
                                db.session.commit()
                                logger.info('[计划任务调度] 单次任务已停用 task_id=%s', task.id)
                    else:
                        logger.warning('[计划任务调度] 执行失败 task_id=%s: %s', task.id, err)
        except Exception as e:
            logger.exception('[计划任务调度] 异常: %s', e)


def start_scheduler() -> None:
    """启动计划任务调度器，每分钟执行一次到期任务检查"""
    try:
        from apscheduler.schedulers.background import BackgroundScheduler
    except ImportError:
        logger.warning('[计划任务调度] APScheduler 未安装，计划任务不可用')
        return
    scheduler = BackgroundScheduler()
    scheduler.add_job(run_due_plan_tasks, 'interval', minutes=1, id='plan_task_check')
    scheduler.start()
    logger.info('[计划任务调度] 已启动，每分钟检查到期任务')
