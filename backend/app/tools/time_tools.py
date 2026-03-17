"""
时间技能下的工具
获取当前北京时间（优先从网络 API，确保准确）
"""
from app.tools.base import ToolRegistry


@ToolRegistry.register(
    name='get_current_time',
    description='获取当前北京时间（格式：YYYY-MM-DD HH:MM:SS）。优先从网络 API 获取，确保时间准确',
    parameters={
        'type': 'object',
        'properties': {},
        'required': [],
    },
    result_to_string=lambda r, s: r.get('current_time', str(r)) if isinstance(r, dict) else str(r),
)
def get_current_time() -> tuple:
    """获取当前北京时间"""
    from utils.datetime_utils import now_beijing_for_display
    return True, {'current_time': now_beijing_for_display().strftime('%Y-%m-%d %H:%M:%S')}
