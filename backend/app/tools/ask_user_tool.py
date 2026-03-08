from .base import ToolRegistry


@ToolRegistry.register(
    name='ask_user',
    description='向用户提问，用户可以输入回答或选择选项',
    parameters={
        'type': 'object',
        'properties': {
            'question': {
                'type': 'string',
                'description': '要向用户提出的问题',
                'required': True
            },
            'options': {
                'type': 'array',
                'items': {
                    'type': 'string'
                },
                'description': '可选的回答选项列表，用户可以从中选择',
                'required': False
            }
        },
        'required': ['question']
    }
)
def ask_user(question: str, options: list = None) -> dict:
    """
    向用户提问
    
    Args:
        question: 要向用户提出的问题
        options: 可选的回答选项列表
        
    Returns:
        等待用户回答的标记信息
    """
    return {
        'type': 'ask_user',
        'question': question,
        'options': options,
        'status': 'waiting'
    }
