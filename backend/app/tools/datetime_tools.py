from datetime import datetime
from pytz import timezone
from .base import ToolRegistry


def _time_result_to_string(result, success):
    if not success or result is None:
        return str(result) if result else '查询失败'
    return str(result)


@ToolRegistry.register(
    name='get_current_time',
    description='获取当前北京时间（Asia/Shanghai 时区）',
    parameters={
        'type': 'object',
        'properties': {
            'format': {
                'type': 'string',
                'description': '时间格式，例如：%Y-%m-%d %H:%M:%S',
                'default': '%Y-%m-%d %H:%M:%S'
            }
        }
    },
    result_to_string=_time_result_to_string
)
def get_current_time(format: str = '%Y-%m-%d %H:%M:%S') -> str:
    """
    获取当前北京时间
    
    Args:
        format: 时间格式字符串，默认 '%Y-%m-%d %H:%M:%S'
        
    Returns:
        格式化的北京时间字符串
    """
    beijing_tz = timezone('Asia/Shanghai')
    now = datetime.now(beijing_tz)
    return now.strftime(format)
