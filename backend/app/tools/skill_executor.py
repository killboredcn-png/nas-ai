"""
技能执行器
将技能作为工具暴露给 AI，AI 调用技能可查询下属工具或执行具体工具
"""
from typing import Any, Dict, List, Tuple
from app.models.skill import Skill
from app.models.tool import Tool as ToolModel
from app.tools import get_all_tools


def get_skills_for_ai() -> List[Dict[str, Any]]:
    """
    获取所有启用的技能，用于构建 AI 工具 schema
    """
    skills = Skill.query.filter_by(is_active=True).order_by(Skill.sort_order, Skill.id).all()
    return [s.to_dict() for s in skills]


def _is_skill_configured(skill) -> bool:
    """
    检查技能的关键参数是否已配置。
    若 config_schema 有 required 字段，则 config 中必须包含所有 required 的 key 且值为非空。
    无 required 或 required 为空时，视为已配置。
    """
    schema = skill.config_schema or {}
    required = schema.get('required')
    if not required:
        return True
    config = skill.config or {}
    for key in required:
        val = config.get(key)
        if val is None or (isinstance(val, str) and not val.strip()):
            return False
    return True


def build_skills_tools_schema() -> List[Dict[str, Any]]:
    """
    构建技能工具 schema 列表，传给 AI 的 tools 参数
    AI 只能看到技能，每个技能是一个工具
    仅包含关键参数已配置的技能，未配置的技能不会传给 AI
    """
    skills = Skill.query.filter_by(is_active=True).order_by(Skill.sort_order, Skill.id).all()
    schema_list = []

    for skill in skills:
        if not _is_skill_configured(skill):
            continue
        tool_name = f"skill_{skill.slug}"
        schema_list.append({
            "type": "function",
            "function": {
                "name": tool_name,
                "description": f"【{skill.name}】{skill.description or ''}。调用时：1) action=query 可查询该技能下有哪些工具；2) action=execute 可执行具体工具，需传入 tool_name 和对应参数。",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "action": {
                            "type": "string",
                            "enum": ["query", "execute"],
                            "description": "query=查询该技能下有哪些工具；execute=执行具体工具"
                        },
                        "tool_name": {
                            "type": "string",
                            "description": "当 action=execute 时必填，要执行的工具名称，如 list_directory、read_file"
                        },
                        "arguments": {
                            "type": "object",
                            "description": "当 action=execute 时传入，工具的参数，如 {\"path\": \"/tmp\"}"
                        }
                    },
                    "required": ["action"]
                }
            }
        })

    return schema_list


def execute_skill_tool(skill_slug: str, action: str, tool_name: str = None, arguments: Dict[str, Any] = None) -> Tuple[bool, Any]:
    """
    执行技能工具
    
    Args:
        skill_slug: 技能 slug，如 time、file
        action: query 或 execute
        tool_name: 当 action=execute 时的工具名
        arguments: 当 action=execute 时的工具参数
        
    Returns:
        (success, result)
    """
    skill = Skill.query.filter_by(slug=skill_slug, is_active=True).first()
    if not skill:
        return False, {"error": f"技能不存在或已禁用：{skill_slug}"}

    if action == "query":
        tools = ToolModel.query.filter_by(skill_id=skill.id, is_active=True).order_by(ToolModel.name).all()
        tools_dict = get_all_tools()
        result = []
        for t in tools:
            reg = tools_dict.get(t.name) if isinstance(tools_dict, dict) else None
            item = {
                "name": t.name,
                "description": t.description or "",
                "parameters": t.parameters or {}
            }
            if reg:
                item["description"] = reg.get("description", item["description"])
                item["parameters"] = reg.get("parameters", item["parameters"])
            result.append(item)
        return True, {"skill": skill.name, "tools": result}

    if action == "execute":
        if not tool_name:
            return False, {"error": "action=execute 时必须提供 tool_name"}
        # 校验工具属于该技能
        tool_model = ToolModel.query.filter_by(name=tool_name, skill_id=skill.id, is_active=True).first()
        if not tool_model:
            return False, {"error": f"工具 {tool_name} 不属于技能 {skill.name} 或不存在"}
        # 执行实际工具
        tools_dict = get_all_tools()
        tool_info = tools_dict.get(tool_name) if isinstance(tools_dict, dict) else None
        if not tool_info:
            return False, {"error": f"工具 {tool_name} 未注册"}
        tool_func = tool_info.get("func")
        if not tool_func:
            return False, {"error": f"工具 {tool_name} 不可执行"}
        try:
            merged_args = dict(arguments or {})
            # 注入技能配置，供需要配置的工具使用（如 Emby 的 server_url、api_key）
            if skill.config:
                merged_args['skill_config'] = skill.config
            raw = tool_func(**merged_args)
            # 工具若返回 (success, data) 元组，则直接透传，便于 result_to_string 正确解析
            if isinstance(raw, tuple) and len(raw) == 2:
                return raw[0], raw[1]
            return True, raw
        except Exception as e:
            return False, {"error": str(e)}

    return False, {"error": f"未知 action：{action}"}


def is_skill_tool(tool_name: str) -> bool:
    """判断是否为技能工具"""
    return tool_name and tool_name.startswith("skill_")


def get_skill_slug_from_tool_name(tool_name: str) -> str:
    """从技能工具名提取 slug"""
    if tool_name and tool_name.startswith("skill_"):
        return tool_name[6:]
    return ""
