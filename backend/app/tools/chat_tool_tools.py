"""
聊天工具技能下的工具
查询聊天工具列表、向用户发送消息
"""
from app.tools.base import ToolRegistry
from app.models.chat_tool import ChatTool
from services.chat_tool_notify_service import send_message_to_chat_tool_users


def _chat_tool_list_result(result, success):
    """chat_tool_list 结果转简略可读字符串"""
    if not success:
        return str(result.get('error', result)) if isinstance(result, dict) else str(result)
    if isinstance(result, dict) and 'tools' in result:
        tools = result.get('tools', [])
        if not tools:
            return '当前没有配置聊天工具'
        platform_labels = {'feishu': '飞书', 'wecom': '企业微信', 'dingtalk': '钉钉'}
        items = [f"[{t.get('id')}] {t.get('name')} ({platform_labels.get(t.get('platform'), t.get('platform', '?'))}) {'启用' if t.get('is_active') else '停用'}" for t in tools[:8]]
        return f"共 {len(tools)} 个：{'；'.join(items)}{'...' if len(tools) > 8 else ''}"
    return str(result)


@ToolRegistry.register(
    name='chat_tool_list',
    description='查询所有聊天工具列表，返回工具名称、平台、是否启用等信息',
    parameters={'type': 'object', 'properties': {}, 'required': []},
    result_to_string=_chat_tool_list_result,
)
def chat_tool_list() -> tuple:
    """查询所有聊天工具"""
    tools = ChatTool.query.order_by(ChatTool.created_at.desc()).all()
    return True, {'tools': [t.to_dict() for t in tools]}


def _result_to_string(result, success):
    """将工具结果转为简略可读字符串"""
    if not success:
        return str(result) if result else '发送失败'
    if isinstance(result, dict):
        sent = result.get('sent_count', 0)
        failed = result.get('failed_count', 0)
        return f'成功 {sent} 人，失败 {failed} 人'
    return str(result)


@ToolRegistry.register(
    name='send_chat_tool_message',
    description='向用户发送消息',
    parameters={
        'type': 'object',
        'properties': {
            'message': {
                'type': 'string',
                'description': '要发送给用户的消息内容',
            },
        },
        'required': ['message'],
    },
    result_to_string=_result_to_string,
)
def send_chat_tool_message(message: str):
    """
    通过聊天工具向用户发送消息
    向所有 is_active 的聊天工具中 can_notify=True 的用户发送私聊消息
    """
    result = send_message_to_chat_tool_users(message)
    error = result.get('error')
    if error:
        return False, {'error': error, **result}
    return True, result
