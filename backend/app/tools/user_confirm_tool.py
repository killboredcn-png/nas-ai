from .base import ToolRegistry


@ToolRegistry.register(
    name='user_confirm',
    description='向用户请求确认，用户可以选择同意或拒绝',
    parameters={
        'type': 'object',
        'properties': {
            'message': {
                'type': 'string',
                'description': '需要用户确认的消息内容',
                'required': True
            }
        },
        'required': ['message']
    }
)
def user_confirm(message: str) -> dict:
    """
    向用户请求确认
    
    Args:
        message: 需要用户确认的消息内容
        
    Returns:
        等待用户确认的标记信息
    """
    return {
        'type': 'user_confirm',
        'message': message,
        'status': 'waiting',
        'options': ['同意', '拒绝']
    }
