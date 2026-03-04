from datetime import datetime
from pytz import timezone
from .base import ToolRegistry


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
    }
)
def get_current_time(time_format: str = '%Y-%m-%d %H:%M:%S') -> str:
    """
    获取当前北京时间
    
    Args:
        time_format: 时间格式字符串，默认 '%Y-%m-%d %H:%M:%S'
        
    Returns:
        格式化的北京时间字符串
    """
    beijing_tz = timezone('Asia/Shanghai')
    now = datetime.now(beijing_tz)
    return now.strftime(time_format)
