"""
AI 聊天服务模块
提供两种聊天入口：
1. 简单聊天：不带记忆和工具
2. 高级聊天：带记忆、工具和上下文
"""
from typing import Any, Dict, List, Optional, Tuple, Generator
from datetime import datetime, timezone
import os
import json
import requests

from app.models.ai_model import AIModel, ChatMessage, ChatSession
from app.models.base import db
from app.tools import get_all_tools
from utils.logger import logger


# 灵魂记忆文件路径
SOUL_MEMORY_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    'ai_memories',
    'soul.md'
)


def _load_soul_memory() -> str:
    """
    加载灵魂记忆文件内容
    
    Returns:
        灵魂记忆内容字符串
    """
    try:
        if os.path.exists(SOUL_MEMORY_PATH):
            with open(SOUL_MEMORY_PATH, 'r', encoding='utf-8') as f:
                return f.read().strip()
    except Exception as e:
        logger.warning(f"加载灵魂记忆文件失败：{e}")
    return ""


def _get_system_context() -> str:
    """
    获取系统上下文信息
    
    Returns:
        系统上下文描述
    """
    return """## 系统上下文

### 运行环境
- 应用名称：NAS AI
- 运行位置：NAS 设备
- 主要功能：帮助用户管理和使用 NAS 设备

### 可用能力
1. 文件管理：浏览、搜索、整理 NAS 文件
2. 系统配置：网络、存储、用户权限配置
3. 应用部署：Docker 容器、虚拟机管理
4. 故障排查：诊断和解决 NAS 问题
5. 数据备份：备份策略建议和实施"""


def _build_tools_schema() -> List[Dict[str, Any]]:
    """
    构建工具函数 schema 列表，用于 AI 模型调用
    
    Returns:
        工具函数 schema 列表
    """
    tools_dict = get_all_tools()
    tools_schema = []
    
    # 处理字典形式的工具返回
    if isinstance(tools_dict, dict):
        tools_list = list(tools_dict.values())
    else:
        tools_list = tools_dict
    
    for tool in tools_list:
        if hasattr(tool, 'to_dict'):
            tool_info = tool.to_dict()
        else:
            tool_info = {
                'name': getattr(tool, 'name', 'unknown'),
                'description': getattr(tool, 'description', ''),
                'parameters': getattr(tool, 'parameters', {})
            }
        
        tool_dict = {
            "type": "function",
            "function": {
                "name": tool_info.get('name', ''),
                "description": tool_info.get('description', ''),
                "parameters": tool_info.get('parameters', {
                    "type": "object",
                    "properties": {},
                    "required": []
                })
            }
        }
        tools_schema.append(tool_dict)
    
    return tools_schema


def _execute_tool(tool_name: str, arguments: Dict[str, Any]) -> Tuple[bool, Any]:
    """
    执行工具函数
    
    Args:
        tool_name: 工具名称
        arguments: 工具参数
        
    Returns:
        (success, result) 元组
    """
    try:
        tools_dict = get_all_tools()
        
        # 处理字典形式的工具返回
        if isinstance(tools_dict, dict):
            tool = tools_dict.get(tool_name)
        else:
            tool = None
            for t in tools_dict:
                if hasattr(t, 'name') and t.name == tool_name:
                    tool = t
                    break
        
        if not tool:
            logger.warning(f"未找到工具：{tool_name}")
            return False, f"工具 '{tool_name}' 不存在"
        
        # 执行工具
        if hasattr(tool, 'execute'):
            result = tool.execute(**arguments)
        else:
            logger.warning(f"工具 {tool_name} 没有 execute 方法")
            return False, f"工具 '{tool_name}' 不可执行"
        
        logger.info(f"工具执行成功 - 工具：{tool_name}, 结果：{result}")
        return True, result
        
    except Exception as e:
        logger.error(f"工具执行失败 - 工具：{tool_name}, 错误：{str(e)}")
        return False, f"执行失败：{str(e)}"


def _get_conversation_history(
    session_id: int,
    limit: int = 20
) -> List[Dict[str, str]]:
    """
    获取会话历史消息
    
    Args:
        session_id: 会话 ID
        limit: 获取消息数量限制
        
    Returns:
        消息列表
    """
    messages = ChatMessage.query.filter_by(
        session_id=session_id
    ).order_by(ChatMessage.created_at.desc()).limit(limit).all()
    
    messages.reverse()
    return [{'role': msg.role, 'content': msg.content} for msg in messages]


def _save_message(
    session_id: int,
    model_id: int,
    role: str,
    content: str
) -> ChatMessage:
    """
    保存聊天消息到数据库
    
    Args:
        session_id: 会话 ID
        model_id: 模型 ID
        role: 角色 ('user' 或 'assistant')
        content: 消息内容
        
    Returns:
        保存的消息实例
    """
    message = ChatMessage(
        session_id=session_id,
        model_id=model_id,
        role=role,
        content=content
    )
    db.session.add(message)
    db.session.commit()
    return message


def _save_tool_call_result(
    session_id: int,
    model_id: int,
    tool_name: str,
    arguments: Dict[str, Any],
    result: Any,
    success: bool
) -> None:
    """
    保存工具调用结果到聊天历史
    
    Args:
        session_id: 会话 ID
        model_id: 模型 ID
        tool_name: 工具名称
        arguments: 调用参数
        result: 执行结果
        success: 是否成功
    """
    content = json.dumps({
        'type': 'tool_result',
        'tool_name': tool_name,
        'arguments': arguments,
        'result': result,
        'success': success
    }, ensure_ascii=False)
    
    _save_message(
        session_id=session_id,
        model_id=model_id,
        role='tool',
        content=content
    )


def chat_simple(
    model_id: int,
    message: str,
    max_tokens: int = 2048,
    temperature: float = 0.7
) -> Dict[str, Any]:
    """
    简单聊天函数（不带记忆和工具）
    
    Args:
        model_id: 模型 ID
        message: 用户消息内容
        max_tokens: 最大生成 token 数
        temperature: 温度参数
        
    Returns:
        包含响应数据的字典：
        - success: 是否成功
        - response: AI 响应内容
        - error: 错误信息（如果失败）
    """
    try:
        model = AIModel.query.get(model_id)
        if not model:
            return {
                'success': False,
                'response': None,
                'error': '模型不存在'
            }
        
        api_base = model.api_base or 'https://api.openai.com/v1'
        headers = {
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {model.api_key}'
        }
        
        payload = {
            'model': model.name,
            'messages': [
                {'role': 'user', 'content': message}
            ],
            'max_tokens': max_tokens,
            'temperature': temperature
        }
        
        logger.info(f"简单聊天请求 - 模型：{model.name}")
        
        response = requests.post(
            f'{api_base}/chat/completions',
            headers=headers,
            json=payload,
            timeout=60
        )
        
        if response.status_code == 200:
            result = response.json()
            assistant_message = result['choices'][0]['message']['content']
            
            return {
                'success': True,
                'response': assistant_message,
                'error': None
            }
        else:
            error_data = response.json()
            error_msg = error_data.get('error', {}).get('message', '未知错误')
            logger.error(f"简单聊天请求失败 - 错误：{error_msg}")
            
            return {
                'success': False,
                'response': None,
                'error': f'AI 响应失败：{error_msg}'
            }
            
    except requests.exceptions.Timeout:
        logger.error("简单聊天请求超时")
        return {
            'success': False,
            'response': None,
            'error': '请求超时，请重试'
        }
    except requests.exceptions.RequestException as e:
        logger.error(f"简单聊天请求失败 - 错误：{str(e)}")
        return {
            'success': False,
            'response': None,
            'error': f'请求失败：{str(e)}'
        }
    except Exception as e:
        logger.error(f"简单聊天发生异常 - 错误：{str(e)}")
        return {
            'success': False,
            'response': None,
            'error': f'处理失败：{str(e)}'
        }


def chat_advanced(
    model_id: int,
    message: str,
    chat_mode: str = 'chat',
    session_id: Optional[int] = None,
    max_tokens: int = 4096,
    temperature: float = 0.7,
    enable_tools: bool = True,
    enable_memory: bool = True,
    max_history_messages: int = 20
) -> Dict[str, Any]:
    """
    高级聊天函数（带记忆、工具和上下文）
    
    Args:
        model_id: 模型 ID
        message: 用户消息内容
        chat_mode: 聊天模式 ('chat' - 与人聊天，'task' - 任务模式)
        session_id: 会话 ID（可选，不提供则创建新会话）
        max_tokens: 最大生成 token 数
        temperature: 温度参数
        enable_tools: 是否启用工具调用
        enable_memory: 是否启用灵魂记忆
        max_history_messages: 历史消息数量限制
        
    Returns:
        包含响应数据的字典：
        - success: 是否成功
        - response: AI 响应内容
        - session_id: 会话 ID
        - message_id: 用户消息 ID
        - ai_message_id: AI 消息 ID
        - tool_calls: 工具调用列表
        - error: 错误信息（如果失败）
    """
    try:
        model = AIModel.query.get(model_id)
        if not model:
            return {
                'success': False,
                'response': None,
                'error': '模型不存在'
            }
        
        # 创建或获取会话
        chat_session: Optional[ChatSession] = None
        if not session_id:
            chat_session = ChatSession(model_id=model_id)
            db.session.add(chat_session)
            db.session.commit()
            session_id = chat_session.id
            logger.info(f"创建新会话：{session_id}")
        else:
            chat_session = ChatSession.query.get(session_id)
            if not chat_session:
                return {
                    'success': False,
                    'response': None,
                    'error': '会话不存在'
                }
        
        # 保存用户消息
        user_msg = _save_message(
            session_id=session_id,
            model_id=model_id,
            role='user',
            content=message
        )
        logger.info(f"用户消息已保存 - 会话：{session_id}, 消息 ID: {user_msg.id}")
        
        # 构建系统消息
        system_messages = []
        
        # 1. 添加灵魂记忆
        if enable_memory:
            soul_memory = _load_soul_memory()
            if soul_memory:
                system_messages.append({
                    'role': 'system',
                    'content': f"# AI 灵魂记忆\n\n{soul_memory}"
                })
                logger.debug(f"已加载灵魂记忆，长度：{len(soul_memory)}")
        
        # 2. 添加系统上下文
        system_context = _get_system_context()
        system_messages.append({
            'role': 'system',
            'content': system_context
        })
        
        # 3. 根据模式添加特定指令
        if chat_mode == 'task':
            system_messages.append({
                'role': 'system',
                'content': "## 当前模式：任务模式\n\n你正在帮助用户执行具体任务。请专注于任务目标，提供准确、可执行的步骤和结果。"
            })
        else:
            system_messages.append({
                'role': 'system',
                'content': "## 当前模式：聊天模式\n\n你正在与用户进行日常对话。保持友好、自然的交流风格。"
            })
        
        # 4. 获取历史消息
        history_messages = _get_conversation_history(
            session_id=session_id,
            limit=max_history_messages
        )
        
        # 5. 构建完整消息列表
        messages = system_messages + history_messages
        
        # 调试输出：打印完整消息列表
        logger.debug(f"=== 完整消息列表 (共 {len(messages)} 条) ===")
        for idx, msg in enumerate(messages):
            role = msg.get('role', 'unknown')
            content_preview = msg.get('content', '')[:200] if msg.get('content') else 'None'
            logger.debug(f"消息 [{idx}] - 角色：{role}, 内容预览：{content_preview}...")
        logger.debug("=== 消息列表结束 ===")
        
        # 6. 添加工具 schema（如果启用）
        tools_schema = []
        if enable_tools:
            tools_schema = _build_tools_schema()
            logger.debug(f"已加载 {len(tools_schema)} 个工具")
        
        # 调用 AI 模型
        api_base = model.api_base or 'https://api.openai.com/v1'
        headers = {
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {model.api_key}'
        }
        
        payload = {
            'model': model.name,
            'messages': messages,
            'max_tokens': max_tokens,
            'temperature': temperature
        }
        
        # 添加工具参数
        if enable_tools and tools_schema:
            payload['tools'] = tools_schema
            payload['tool_choice'] = 'auto'
        
        logger.info(f"高级聊天请求 - 模型：{model.name}, 会话：{session_id}, 模式：{chat_mode}")
        
        response = requests.post(
            f'{api_base}/chat/completions',
            headers=headers,
            json=payload,
            timeout=120
        )
        
        if response.status_code == 200:
            result = response.json()
            choice = result['choices'][0]
            assistant_message = choice['message']
            content = assistant_message.get('content', '')
            tool_calls = assistant_message.get('tool_calls', [])
            
            # 保存 AI 响应
            ai_msg = _save_message(
                session_id=session_id,
                model_id=model_id,
                role='assistant',
                content=content if content else json.dumps({
                    'type': 'tool_calls',
                    'tool_calls': tool_calls
                }, ensure_ascii=False)
            )
            
            # 更新会话时间
            if chat_session:
                chat_session.updated_at = datetime.now(timezone.utc)
                if not chat_session.title:
                    chat_session.title = message[:50]
                db.session.commit()
            
            logger.info(f"AI 响应已保存 - 会话：{session_id}, 消息 ID: {ai_msg.id}")
            
            # 处理工具调用
            executed_tool_results = []
            if tool_calls and enable_tools:
                logger.info(f"检测到 {len(tool_calls)} 个工具调用")
                
                for tool_call in tool_calls:
                    tool_name = tool_call.get('function', {}).get('name', '')
                    tool_args_str = tool_call.get('function', {}).get('arguments', '{}')
                    call_id = tool_call.get('id', '')
                    
                    try:
                        tool_args = json.loads(tool_args_str) if tool_args_str else {}
                    except json.JSONDecodeError:
                        tool_args = {}
                    
                    logger.info(f"执行工具 - 工具：{tool_name}, 参数：{tool_args}")
                    
                    # 执行工具
                    success, tool_result = _execute_tool(tool_name, tool_args)
                    
                    # 保存工具调用结果
                    _save_tool_call_result(
                        session_id=session_id,
                        model_id=model_id,
                        tool_name=tool_name,
                        arguments=tool_args,
                        result=tool_result,
                        success=success
                    )
                    
                    executed_tool_results.append({
                        'call_id': call_id,
                        'tool_name': tool_name,
                        'arguments': tool_args,
                        'result': tool_result,
                        'success': success
                    })
                
                # 如果有工具调用，需要再次调用 AI 来处理工具结果
                if executed_tool_results:
                    # 添加工具调用和结果到消息
                    tool_messages = []
                    
                    # 添加 AI 的工具调用消息
                    tool_call_msg = {
                        'role': 'assistant',
                        'content': None,
                        'tool_calls': tool_calls
                    }
                    tool_messages.append(tool_call_msg)
                    
                    # 添加每个工具的结果
                    for tool_result_item in executed_tool_results:
                        tool_result_msg = {
                            'role': 'tool',
                            'tool_call_id': tool_result_item['call_id'],
                            'content': json.dumps(tool_result_item['result'], ensure_ascii=False)
                        }
                        tool_messages.append(tool_result_msg)
                    
                    # 再次调用 AI 获取最终响应
                    payload['messages'] = messages + [{'role': 'user', 'content': message}] + tool_messages
                    
                    logger.info(f"发送工具结果给 AI 进行二次处理 - 会话：{session_id}")
                    
                    response2 = requests.post(
                        f'{api_base}/chat/completions',
                        headers=headers,
                        json=payload,
                        timeout=120
                    )
                    
                    if response2.status_code == 200:
                        result2 = response2.json()
                        final_content = result2['choices'][0]['message'].get('content', '')
                        
                        # 更新 AI 消息内容
                        ai_msg.content = final_content
                        db.session.commit()
                        
                        content = final_content
                        logger.info(f"AI 最终响应已更新 - 会话：{session_id}")
            
            return {
                'success': True,
                'response': content,
                'session_id': session_id,
                'message_id': user_msg.id,
                'ai_message_id': ai_msg.id,
                'tool_calls': executed_tool_results if executed_tool_results else None,
                'error': None
            }
            
        else:
            error_data = response.json()
            error_msg = error_data.get('error', {}).get('message', '未知错误')
            logger.error(f"高级聊天请求失败 - 错误：{error_msg}")
            
            return {
                'success': False,
                'response': None,
                'session_id': session_id,
                'error': f'AI 响应失败：{error_msg}'
            }
            
    except requests.exceptions.Timeout:
        logger.error("高级聊天请求超时")
        return {
            'success': False,
            'response': None,
            'session_id': session_id,
            'error': '请求超时，请重试'
        }
    except requests.exceptions.RequestException as e:
        logger.error(f"高级聊天请求失败 - 错误：{str(e)}")
        return {
            'success': False,
            'response': None,
            'session_id': session_id,
            'error': f'请求失败：{str(e)}'
        }
    except Exception as e:
        logger.error(f"高级聊天发生异常 - 错误：{str(e)}", exc_info=True)
        return {
            'success': False,
            'response': None,
            'session_id': session_id,
            'error': f'处理失败：{str(e)}'
        }


def chat_stream_advanced(
    model_id: int,
    message: str,
    chat_mode: str = 'chat',
    session_id: Optional[int] = None,
    max_tokens: int = 4096,
    temperature: float = 0.7,
    enable_tools: bool = True,
    enable_memory: bool = True,
    max_history_messages: int = 20,
    wait_for_tool_result: bool = True
) -> Generator[Dict[str, Any], None, None]:
    """
    高级聊天函数（流式响应版本）
    
    Args:
        model_id: 模型 ID
        message: 用户消息内容
        chat_mode: 聊天模式 ('chat' - 与人聊天，'task' - 任务模式)
        session_id: 会话 ID（可选，不提供则创建新会话）
        max_tokens: 最大生成 token 数
        temperature: 温度参数
        enable_tools: 是否启用工具调用
        enable_memory: 是否启用灵魂记忆
        max_history_messages: 历史消息数量限制
        wait_for_tool_result: 是否等待工具结果（True 时会在工具调用后 yield 一个特殊事件并等待）
        
    Yields:
        流式响应数据块：
        - type: 'start' - 响应开始
        - type: 'chunk' - 响应内容块
        - type: 'complete' - 响应完成
        - type: 'tool_call' - 工具调用（wait_for_tool_result=True 时会等待前端返回结果）
        - type: 'tool_result' - 工具执行结果（后端自动执行时）
        - type: 'tool_result_needed' - 需要前端执行工具（wait_for_tool_result=True 时）
        - type: 'error' - 错误
    """
    try:
        model = AIModel.query.get(model_id)
        if not model:
            yield {
                'type': 'error',
                'content': None,
                'error': '模型不存在'
            }
            return
        
        # 创建或获取会话
        chat_session: Optional[ChatSession] = None
        if not session_id:
            chat_session = ChatSession(model_id=model_id)
            db.session.add(chat_session)
            db.session.commit()
            session_id = chat_session.id
            logger.info(f"创建新会话：{session_id}")
        else:
            chat_session = ChatSession.query.get(session_id)
            if not chat_session:
                yield {
                    'type': 'error',
                    'content': None,
                    'error': '会话不存在'
                }
                return
        
        # 保存用户消息
        user_msg = _save_message(
            session_id=session_id,
            model_id=model_id,
            role='user',
            content=message
        )
        
        # 构建系统消息
        system_messages = []
        
        if enable_memory:
            soul_memory = _load_soul_memory()
            if soul_memory:
                system_messages.append({
                    'role': 'system',
                    'content': f"# AI 灵魂记忆\n\n{soul_memory}"
                })
        
        system_context = _get_system_context()
        system_messages.append({
            'role': 'system',
            'content': system_context
        })
        
        if chat_mode == 'task':
            system_messages.append({
                'role': 'system',
                'content': "## 当前模式：任务模式\n\n你正在帮助用户执行具体任务。"
            })
        else:
            system_messages.append({
                'role': 'system',
                'content': "## 当前模式：聊天模式\n\n你正在与用户进行日常对话。"
            })
        
        history_messages = _get_conversation_history(
            session_id=session_id,
            limit=max_history_messages
        )
        
        messages = system_messages + history_messages
        
        # 调试输出：打印完整消息列表
        logger.debug(f"=== 完整消息列表 (共 {len(messages)} 条) ===")
        for idx, msg in enumerate(messages):
            role = msg.get('role', 'unknown')
            content_preview = msg.get('content', '')[:200] if msg.get('content') else 'None'
            logger.debug(f"消息 [{idx}] - 角色：{role}, 内容预览：{content_preview}...")
        logger.debug("=== 消息列表结束 ===")
        
        # 构建工具 schema
        tools_schema = []
        if enable_tools:
            tools_schema = _build_tools_schema()
        
        # 调用 AI 模型（流式）
        api_base = model.api_base or 'https://api.openai.com/v1'
        headers = {
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {model.api_key}'
        }
        
        payload = {
            'model': model.name,
            'messages': messages,
            'max_tokens': max_tokens,
            'temperature': temperature,
            'stream': True,
            'stream_options': {'include_usage': True}
        }
        
        if enable_tools and tools_schema:
            payload['tools'] = tools_schema
            payload['tool_choice'] = 'auto'
        
        logger.info(f"高级流式聊天请求 - 模型：{model.name}, 会话：{session_id}")
        
        # 发送开始事件
        yield {
            'type': 'start',
            'session_id': session_id,
            'model': model.name
        }
        
        response = requests.post(
            f'{api_base}/chat/completions',
            headers=headers,
            json=payload,
            timeout=120,
            stream=True
        )
        
        if response.status_code == 200:
            full_response = ""
            tool_calls = []
            chunk_count = 0
            
            for line in response.iter_lines():
                if line:
                    line = line.decode('utf-8')
                    
                    if not line.startswith('data: '):
                        continue
                    
                    data_str = line[6:]
                    
                    if data_str.strip() == '[DONE]':
                        break
                    
                    try:
                        chunk = json.loads(data_str)
                        
                        if 'usage' in chunk and chunk['usage']:
                            continue
                        
                        choices = chunk.get('choices', [])
                        if not choices:
                            continue
                        
                        delta = choices[0].get('delta', {})
                        
                        if 'tool_calls' in delta and delta['tool_calls']:
                            tool_calls.extend(delta['tool_calls'])
                        
                        content = delta.get('content', '')
                        if content:
                            full_response += content
                            chunk_count += 1
                            
                            yield {
                                'type': 'chunk',
                                'content': content,
                                'session_id': session_id,
                                'chunk_id': chunk_count
                            }
                    
                    except json.JSONDecodeError:
                        continue
                    except Exception:
                        continue
            
            # 保存完整响应
            if full_response or tool_calls:
                ai_msg = _save_message(
                    session_id=session_id,
                    model_id=model_id,
                    role='assistant',
                    content=full_response if full_response else json.dumps({
                        'type': 'tool_calls',
                        'tool_calls': tool_calls
                    }, ensure_ascii=False)
                )
                
                if chat_session:
                    chat_session.updated_at = datetime.now(timezone.utc)
                    if not chat_session.title:
                        chat_session.title = message[:50]
                    db.session.commit()
                
                # 处理工具调用
                if tool_calls and enable_tools:
                    # 发送工具调用详情给前端
                    tool_call_details = []
                    for tool_call in tool_calls:
                        tool_name = tool_call.get('function', {}).get('name', 'unknown')
                        tool_args = tool_call.get('function', {}).get('arguments', '{}')
                        call_id = tool_call.get('id', 'unknown')
                        
                        try:
                            tool_args_dict = tool_args if isinstance(tool_args, dict) else (
                                json.loads(tool_args) if tool_args else {}
                            )
                        except json.JSONDecodeError:
                            tool_args_dict = {}
                        
                        tool_call_details.append({
                            'call_id': call_id,
                            'tool_name': tool_name,
                            'arguments': tool_args_dict
                        })
                    
                    # 如果需要等待前端返回工具结果
                    if wait_for_tool_result:
                        # 发送需要工具调用的事件
                        yield {
                            'type': 'tool_result_needed',
                            'tool_calls': tool_call_details,
                            'session_id': session_id,
                            'message_id': ai_msg.id
                        }
                        # 注意：这里会暂停，等待前端通过 tool:result 事件返回结果
                        # 实际的二次调用会在 websocket_chat.py 中处理
                        return
                    else:
                        # 后端自动执行工具（旧逻辑）
                        executed_tool_results = []
                        for tool_call_detail in tool_call_details:
                            tool_name = tool_call_detail['tool_name']
                            tool_args = tool_call_detail['arguments']
                            call_id = tool_call_detail['call_id']
                            
                            logger.info(f"后端自动执行工具 - 工具：{tool_name}, 参数：{tool_args}")
                            
                            # 执行工具
                            success, tool_result = _execute_tool(tool_name, tool_args)
                            
                            # 保存工具调用结果
                            _save_tool_call_result(
                                session_id=session_id,
                                model_id=model_id,
                                tool_name=tool_name,
                                arguments=tool_args,
                                result=tool_result,
                                success=success
                            )
                            
                            executed_tool_results.append({
                                'call_id': call_id,
                                'tool_name': tool_name,
                                'arguments': tool_args,
                                'result': tool_result,
                                'success': success
                            })
                            
                            # 发送工具执行结果事件
                            yield {
                                'type': 'tool_result',
                                'call_id': call_id,
                                'tool_name': tool_name,
                                'result': tool_result,
                                'success': success,
                                'session_id': session_id
                            }
                        
                        # 如果有工具调用，再次调用 AI 来处理工具结果
                        if executed_tool_results:
                            # 添加工具调用和结果到消息
                            tool_messages = []
                            
                            # 添加 AI 的工具调用消息
                            tool_call_msg = {
                                'role': 'assistant',
                                'content': None,
                                'tool_calls': tool_calls
                            }
                            tool_messages.append(tool_call_msg)
                            
                            # 添加每个工具的结果
                            for tool_result_item in executed_tool_results:
                                tool_result_msg = {
                                    'role': 'tool',
                                    'tool_call_id': tool_result_item['call_id'],
                                    'content': json.dumps(tool_result_item['result'], ensure_ascii=False)
                                }
                                tool_messages.append(tool_result_msg)
                            
                            # 再次调用 AI 获取最终响应
                            payload['messages'] = messages + [{'role': 'user', 'content': message}] + tool_messages
                            
                            logger.info(f"发送工具结果给 AI 进行二次处理 - 会话：{session_id}")
                            
                            response2 = requests.post(
                                f'{api_base}/chat/completions',
                                headers=headers,
                                json=payload,
                                timeout=120,
                                stream=True
                            )
                            
                            if response2.status_code == 200:
                                # 处理第二次流式响应
                                for line in response2.iter_lines():
                                    if line:
                                        line = line.decode('utf-8')
                                        
                                        if not line.startswith('data: '):
                                            continue
                                        
                                        data_str = line[6:]
                                        
                                        if data_str.strip() == '[DONE]':
                                            break
                                        
                                        try:
                                            chunk = json.loads(data_str)
                                            
                                            if 'usage' in chunk and chunk['usage']:
                                                continue
                                            
                                            choices = chunk.get('choices', [])
                                            if not choices:
                                                continue
                                            
                                            delta = choices[0].get('delta', {})
                                            content = delta.get('content', '')
                                            
                                            if content:
                                                full_response += content
                                                chunk_count += 1
                                                
                                                yield {
                                                    'type': 'chunk',
                                                    'content': content,
                                                    'session_id': session_id,
                                                    'chunk_id': chunk_count
                                                }
                                        
                                        except json.JSONDecodeError:
                                            continue
                                        except Exception:
                                            continue
                                
                                # 更新 AI 消息内容
                                if full_response:
                                    ai_msg.content = full_response
                                    db.session.commit()
                                    logger.info(f"AI 最终响应已更新 - 会话：{session_id}")
                
                yield {
                    'type': 'complete',
                    'content': full_response,
                    'session_id': session_id,
                    'message_id': ai_msg.id,
                    'chunk_count': chunk_count
                }
            else:
                yield {
                    'type': 'error',
                    'content': None,
                    'session_id': session_id,
                    'error': 'AI 返回空响应'
                }
        else:
            try:
                error_data = response.json()
                error_msg = error_data.get('error', {}).get('message', '未知错误')
            except Exception:
                error_msg = f'HTTP {response.status_code}'
            
            yield {
                'type': 'error',
                'content': None,
                'session_id': session_id,
                'error': error_msg
            }
            
    except requests.exceptions.Timeout:
        yield {
            'type': 'error',
            'content': None,
            'session_id': session_id,
            'error': '请求超时，请重试'
        }
    except requests.exceptions.RequestException as e:
        yield {
            'type': 'error',
            'content': None,
            'session_id': session_id,
            'error': f'请求失败：{str(e)}'
        }
    except Exception as e:
        logger.error(f"流式聊天发生异常 - 错误：{str(e)}", exc_info=True)
        yield {
            'type': 'error',
            'content': None,
            'session_id': session_id,
            'error': f'处理失败：{str(e)}'
        }


def continue_chat_with_tool_result(
    model_id: int,
    session_id: int,
    tool_call_id: str,
    tool_name: str,
    tool_result: Any,
    success: bool,
    tool_calls: Optional[List[Dict[str, Any]]] = None,
    max_tokens: int = 4096,
    temperature: float = 0.7,
    enable_memory: bool = True,
    max_history_messages: int = 20
) -> Generator[Dict[str, Any], None, None]:
    """
    在收到工具执行结果后，继续与 AI 对话
    
    Args:
        model_id: 模型 ID
        session_id: 会话 ID
        tool_call_id: 工具调用 ID
        tool_name: 工具名称
        tool_result: 工具执行结果
        success: 是否执行成功
        tool_calls: AI 的工具调用列表
        max_tokens: 最大生成 token 数
        temperature: 温度参数
        enable_memory: 是否启用灵魂记忆
        max_history_messages: 历史消息数量限制
        
    Yields:
        流式响应数据块
    """
    try:
        model = AIModel.query.get(model_id)
        if not model:
            yield {
                'type': 'error',
                'content': None,
                'error': '模型不存在'
            }
            return
        
        # 保存工具调用结果到数据库
        _save_tool_call_result(
            session_id=session_id,
            model_id=model_id,
            tool_name=tool_name,
            arguments={},  # 参数已包含在 tool_call 中
            result=tool_result,
            success=success
        )
        
        # 获取历史消息
        history_messages = _get_conversation_history(
            session_id=session_id,
            limit=max_history_messages
        )
        
        # 构建消息列表
        messages = []
        
        # 添加系统消息
        if enable_memory:
            soul_memory = _load_soul_memory()
            if soul_memory:
                messages.append({
                    'role': 'system',
                    'content': f"# AI 灵魂记忆\n\n{soul_memory}"
                })
        
        messages.append({
            'role': 'system',
            'content': _get_system_context()
        })
        
        messages.extend(history_messages)
        
        # 添加工具调用和结果
        tool_messages = []
        
        # AI 的工具调用消息
        if tool_calls:
            tool_call_msg = {
                'role': 'assistant',
                'content': None,
                'tool_calls': tool_calls
            }
            tool_messages.append(tool_call_msg)
        
        # 工具结果消息
        tool_result_msg = {
            'role': 'tool',
            'tool_call_id': tool_call_id,
            'content': json.dumps(tool_result, ensure_ascii=False) if not isinstance(tool_result, str) else tool_result
        }
        tool_messages.append(tool_result_msg)
        
        # 调用 AI 模型
        api_base = model.api_base or 'https://api.openai.com/v1'
        headers = {
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {model.api_key}'
        }
        
        payload = {
            'model': model.name,
            'messages': messages + tool_messages,
            'max_tokens': max_tokens,
            'temperature': temperature,
            'stream': True,
            'stream_options': {'include_usage': True}
        }
        
        logger.info(f"继续处理工具结果 - 模型：{model.name}, 会话：{session_id}")
        
        response = requests.post(
            f'{api_base}/chat/completions',
            headers=headers,
            json=payload,
            timeout=120,
            stream=True
        )
        
        if response.status_code == 200:
            full_response = ""
            chunk_count = 0
            
            for line in response.iter_lines():
                if line:
                    line = line.decode('utf-8')
                    
                    if not line.startswith('data: '):
                        continue
                    
                    data_str = line[6:]
                    
                    if data_str.strip() == '[DONE]':
                        break
                    
                    try:
                        chunk = json.loads(data_str)
                        
                        if 'usage' in chunk and chunk['usage']:
                            continue
                        
                        choices = chunk.get('choices', [])
                        if not choices:
                            continue
                        
                        delta = choices[0].get('delta', {})
                        content = delta.get('content', '')
                        
                        if content:
                            full_response += content
                            chunk_count += 1
                            
                            yield {
                                'type': 'chunk',
                                'content': content,
                                'session_id': session_id,
                                'chunk_id': chunk_count
                            }
                    
                    except json.JSONDecodeError:
                        continue
                    except Exception:
                        continue
            
            # 保存 AI 响应
            if full_response:
                ai_msg = _save_message(
                    session_id=session_id,
                    model_id=model_id,
                    role='assistant',
                    content=full_response
                )
                
                # 更新会话
                chat_session = ChatSession.query.get(session_id)
                if chat_session:
                    chat_session.updated_at = datetime.now(timezone.utc)
                    db.session.commit()
                
                yield {
                    'type': 'complete',
                    'content': full_response,
                    'session_id': session_id,
                    'message_id': ai_msg.id,
                    'chunk_count': chunk_count
                }
        else:
            try:
                error_data = response.json()
                error_msg = error_data.get('error', {}).get('message', '未知错误')
            except Exception:
                error_msg = f'HTTP {response.status_code}'
            
            yield {
                'type': 'error',
                'content': None,
                'session_id': session_id,
                'error': error_msg
            }
            
    except requests.exceptions.Timeout:
        yield {
            'type': 'error',
            'content': None,
            'session_id': session_id,
            'error': '请求超时，请重试'
        }
    except requests.exceptions.RequestException as e:
        yield {
            'type': 'error',
            'content': None,
            'session_id': session_id,
            'error': f'请求失败：{str(e)}'
        }
    except Exception as e:
        logger.error(f"继续处理工具结果时发生异常 - 错误：{str(e)}", exc_info=True)
        yield {
            'type': 'error',
            'content': None,
            'session_id': session_id,
            'error': f'处理失败：{str(e)}'
        }
