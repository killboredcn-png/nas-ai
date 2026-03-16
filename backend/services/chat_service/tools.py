"""工具执行与格式化"""
import json
from typing import Any, Dict, List, Tuple

from app.tools import get_all_tools, get_tool
from app.tools.skill_executor import (
    build_skills_tools_schema,
    execute_skill_tool,
    is_skill_tool,
    get_skill_slug_from_tool_name,
)
from utils.logger import logger


def build_tools_schema() -> List[Dict[str, Any]]:
    """构建技能工具 schema 列表"""
    return build_skills_tools_schema()


def execute_tool(tool_name: str, arguments: Dict[str, Any]) -> Tuple[bool, Any]:
    """执行工具函数"""
    try:
        if is_skill_tool(tool_name):
            slug = get_skill_slug_from_tool_name(tool_name)
            action = arguments.get('action', 'query')
            sub_tool = arguments.get('tool_name')
            sub_args = arguments.get('arguments') or {}
            success, result = execute_skill_tool(slug, action, sub_tool, sub_args)
            logger.info(f"技能工具执行 - 技能：{slug}, action：{action}, 成功：{success}")
            return success, result

        tools_dict = get_all_tools()
        tool_info = tools_dict.get(tool_name) if isinstance(tools_dict, dict) else None
        if not tool_info:
            logger.warning(f"未找到工具：{tool_name}")
            return False, f"工具 '{tool_name}' 不存在"
        tool_func = tool_info.get('func')
        if not tool_func:
            logger.warning(f"工具 {tool_name} 没有关联的函数")
            return False, f"工具 '{tool_name}' 不可执行"
        raw = tool_func(**arguments)
        if isinstance(raw, tuple) and len(raw) == 2:
            return raw[0], raw[1]
        logger.info(f"工具执行成功 - 工具：{tool_name}, 结果：{raw}")
        return True, raw
    except Exception as e:
        logger.error(f"工具执行失败 - 工具：{tool_name}, 错误：{str(e)}")
        return False, f"执行失败：{str(e)}"


def truncate_error_for_ai(result: Any, tool_name: str, arguments: Dict = None, max_lines: int = 10) -> Any:
    """
    Docker 工具错误过长时，截取最后 max_lines 行发给 AI，避免 token 浪费。
    """
    if not isinstance(result, dict) or 'error' not in result:
        return result
    name = (tool_name or '').lower()
    sub_tool = (arguments or {}).get('tool_name', '')
    if 'docker' not in name and 'docker' not in str(sub_tool).lower():
        return result
    err = result.get('error')
    if not isinstance(err, str):
        return result
    lines = [ln for ln in err.strip().split('\n') if ln]
    if len(lines) <= max_lines:
        return result
    truncated = '\n'.join(lines[-max_lines:])
    return {**result, 'error': truncated}


def is_tool_call_content(content: str) -> bool:
    """判断 content 是否为工具调用消息"""
    try:
        if not content or not isinstance(content, str) or not content.strip().startswith('{'):
            return False
        j = json.loads(content)
        return j.get('type') == 'tool_call' or j.get('t') == 'tc'
    except Exception:
        return False


def normalize_tool_call_for_display(j: Dict) -> Dict:
    """将紧凑/旧格式转为前端展示格式"""
    if j.get('t') == 'tc':
        return {
            'type': 'tool_call',
            'tool_name': j.get('n', ''),
            'arguments': j.get('a', {}),
            'result': j.get('r'),
            'error': j.get('e'),
            'prompt': j.get('q'),
            'summary': j.get('s')
        }
    return {**j, 'summary': j.get('s')}


def tool_result_to_markdown(tool_name: str, result: Any, error: str, summary: str) -> str:
    """将工具执行结果转为 markdown 展示"""
    MAX_LEN = 500

    def _truncate(s: str, n: int = MAX_LEN) -> str:
        if not s or len(s) <= n:
            return s or ''
        return s[:n] + '...'

    def _generic_fallback() -> str:
        if error:
            return str(error)
        if result is None:
            return '执行中...'
        if isinstance(result, str):
            return result
        if isinstance(result, list):
            return f'共 {len(result)} 项'
        if isinstance(result, dict):
            if result.get('error'):
                return str(result['error'])
            items = result.get('data') or result.get('results') or result.get('list') or result.get('items') or []
            if isinstance(items, list):
                total = result.get('total', len(items))
                return f'共 {total} 项'
            if result.get('path'):
                return str(result['path'])
            if result.get('content'):
                return str(result['content'])[:200]
        return '已执行'

    def _looks_like_json(s: str) -> bool:
        if not s or len(s) < 20:
            return False
        t = str(s).strip()
        if not (t.startswith('[') or t.startswith('{')):
            return False
        return ':' in t or '"' in t or "'" in t

    text = summary if (summary and str(summary).strip()) else None
    if text and _looks_like_json(text):
        text = None
    if text is None:
        if isinstance(result, dict) and result.get('skill') and isinstance(result.get('tools'), list):
            tools = result['tools']
            lines = [f"技能「{result.get('skill', '')}」下共有 {len(tools)} 个工具"]
            for t in tools[:10]:
                lines.append(f"- **{t.get('name', '')}**：{t.get('description', '') or ''}")
            if len(tools) > 10:
                lines.append(f"- ... 还有 {len(tools) - 10} 个")
            text = '\n'.join(lines)
        else:
            text = _generic_fallback()

    text = _truncate(str(text))
    block = text.replace(chr(10), chr(10) + '> ')
    return f"> {block}\n\n"
