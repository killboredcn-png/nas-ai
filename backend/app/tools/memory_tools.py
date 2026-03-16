"""
记忆技能下的工具
长期记忆：新增、查询、删除
"""
from typing import Any, Dict, List

from app.tools.base import ToolRegistry
from services.memory_service import (
    add_long_term_memory,
    update_long_term_memory,
    search_long_term_memories,
    delete_long_term_memory,
    get_long_term_memory,
    get_recent_long_term_memories,
    get_all_titles,
)


def _result_to_string(result, success):
    """将工具结果转为人类可读的简略展示"""
    if not success:
        return str(result.get('error', result)) if isinstance(result, dict) else str(result)
    if isinstance(result, dict):
        if 'memory' in result:
            m = result['memory']
            content = (m.get('content') or '')[:50]
            if len(str(m.get('content', ''))) > 50:
                content += '…'
            action = '已更新' if result.get('action') == 'update' else '已添加'
            return f"{action}记忆：{content}"
        if 'memories' in result:
            mems = result.get('memories', [])
            if not mems:
                return '未找到相关记忆'
            items = [f"[{m.get('id')}] {(m.get('content') or '')[:40]}…" for m in mems[:5]]
            return f"找到 {len(mems)} 条记忆：{'；'.join(items)}{'...' if len(mems) > 5 else ''}"
        if 'message' in result:
            return result.get('message', '操作成功')
        if 'titles' in result:
            titles = result.get('titles', [])
            if not titles:
                return '暂无记忆标题'
            items = [f"{t.get('title', '')}({t.get('count', 0)}条)" for t in titles[:10]]
            return f"共 {len(titles)} 个标题：{'；'.join(items)}{'...' if len(titles) > 10 else ''}"
    return str(result)


@ToolRegistry.register(
    name='memory_list_titles',
    description='查询所有记忆标题。返回所有分类标题及其数量，用于快速浏览记忆结构',
    parameters={
        'type': 'object',
        'properties': {},
        'required': []
    },
    result_to_string=_result_to_string,
)
def memory_list_titles(**kwargs) -> tuple:
    """查询所有标题"""
    titles = get_all_titles()
    return True, {'titles': titles, 'count': len(titles)}


@ToolRegistry.register(
    name='memory_add',
    description='新增一条长期记忆。用于记录重要信息、用户偏好、经验总结等，供后续对话按关键字和相似度自动加载',
    parameters={
        'type': 'object',
        'properties': {
            'title': {
                'type': 'string',
                'description': '必填，分类标题，如：用户偏好、游戏模式。多个片段可共用'
            },
            'content': {
                'type': 'string',
                'description': '记忆内容，要记住的具体信息'
            },
            'keywords': {
                'type': 'array',
                'items': {'type': 'string'},
                'description': '可选，关键字列表，用于检索时匹配。不传则自动从内容提取'
            }
        },
        'required': ['title', 'content']
    },
    result_to_string=_result_to_string,
)
def memory_add(content: str, title: str = None, keywords: List[str] = None, **kwargs) -> tuple:
    """新增长期记忆"""
    res = add_long_term_memory(content, keywords, title)
    return res.get('success', False), res


@ToolRegistry.register(
    name='memory_update',
    description='更新指定 ID 的长期记忆。可部分更新：仅传入需要修改的字段（content、title、keywords），至少提供一个',
    parameters={
        'type': 'object',
        'properties': {
            'memory_id': {
                'type': 'integer',
                'description': '要更新的记忆 ID'
            },
            'title': {
                'type': 'string',
                'description': '可选，新的分类标题'
            },
            'content': {
                'type': 'string',
                'description': '可选，新的记忆内容'
            },
            'keywords': {
                'type': 'array',
                'items': {'type': 'string'},
                'description': '可选，新的关键字列表。不传则保持原有关键字'
            }
        },
        'required': ['memory_id']
    },
    result_to_string=_result_to_string,
)
def memory_update(
    memory_id: int,
    content: str = None,
    title: str = None,
    keywords: List[str] = None,
    **kwargs
) -> tuple:
    """更新长期记忆"""
    res = update_long_term_memory(memory_id, content=content, title=title, keywords=keywords)
    return res.get('success', False), res


@ToolRegistry.register(
    name='memory_query',
    description='查询长期记忆。支持按关键字搜索、按时间范围搜索。关键字或相似度满足其一即返回',
    parameters={
        'type': 'object',
        'properties': {
            'keyword': {
                'type': 'string',
                'description': '可选，搜索关键字。不传则返回最近记录'
            },
            'start_date': {
                'type': 'string',
                'description': '可选，开始日期，格式 YYYY-MM-DD'
            },
            'end_date': {
                'type': 'string',
                'description': '可选，结束日期，格式 YYYY-MM-DD'
            },
            'limit': {
                'type': 'integer',
                'description': '返回数量上限，默认 20',
                'default': 20
            }
        },
        'required': []
    },
    result_to_string=_result_to_string,
)
def memory_query(
    keyword: str = None,
    start_date: str = None,
    end_date: str = None,
    limit: int = 20,
    **kwargs
) -> tuple:
    """查询长期记忆"""
    memories = search_long_term_memories(
        keyword=keyword,
        start_date=start_date,
        end_date=end_date,
        limit=limit or 20,
    )
    return True, {'memories': memories, 'count': len(memories)}


@ToolRegistry.register(
    name='memory_delete',
    description='删除指定 ID 的长期记忆',
    parameters={
        'type': 'object',
        'properties': {
            'memory_id': {
                'type': 'integer',
                'description': '要删除的记忆 ID'
            }
        },
        'required': ['memory_id']
    },
    result_to_string=_result_to_string,
)
def memory_delete(memory_id: int, **kwargs) -> tuple:
    """删除长期记忆"""
    res = delete_long_term_memory(memory_id)
    return res.get('success', False), res
