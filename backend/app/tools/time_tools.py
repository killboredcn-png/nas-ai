"""
时间技能下的工具
获取当前北京时间（CST）
"""
from app.tools.base import ToolRegistry


@ToolRegistry.register(
    name='get_current_time',
    description='获取当前北京时间（CST，格式：YYYY-MM-DD HH:MM:SS）',
    parameters={
        'type': 'object',
        'properties': {},
        'required': [],
    },
    result_to_string=lambda r, s: r.get('current_time', str(r)) if isinstance(r, dict) else str(r),
)
def get_current_time() -> tuple:
    """获取当前北京时间（CST）"""
    from utils.datetime_utils import now_beijing
    return True, {'current_time': now_beijing().strftime('%Y-%m-%d %H:%M:%S')}
