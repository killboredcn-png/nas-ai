"""AI 聊天服务模块
提供高级流式聊天入口：带记忆、工具和上下文
"""
from typing import Any, Dict, List, Optional, Generator, Tuple
from datetime import datetime, timezone
import os
import json
import requests

from app.models.ai_model import AIModel
from app.models.chat_session import ChatSession
from app.models.chat_message import ChatMessage
from app.models.system_context import SystemContext
from app.models.base import db
from app.tools import get_all_tools
from utils.logger import logger


# 记忆文件路径
SOUL_MEMORY_PATH = os.path.join(
    os.path.dirname(os.path.dirname(__file__)),
    'ai_memories',
    'soul.md'
)

RULES_MEMORY_PATH = os.path.join(
    os.path.dirname(os.path.dirname(__file__)),
    'ai_memories',
    'rules.md'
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


def _load_rules_memory() -> str:
    """
    加载规则记忆文件内容
    
    Returns:
        规则记忆内容字符串
    """
    try:
        if os.path.exists(RULES_MEMORY_PATH):
            with open(RULES_MEMORY_PATH, 'r', encoding='utf-8') as f:
                return f.read().strip()
    except Exception as e:
        logger.warning(f"加载规则记忆文件失败：{e}")
    return ""


def _get_system_context() -> str:
    """
    获取系统上下文信息，从数据库读取
    
    Returns:
        系统上下文描述
    """
    try:
        # 从数据库获取所有活跃的系统上下文
        contexts = SystemContext.query.filter_by(is_active=True).all()
        if not contexts:
            return "## 系统上下文\n\n### 运行环境\n- 应用名称：NAS AI\n- 运行位置：NAS 设备\n- 主要功能：帮助用户管理和使用 NAS 设备"
        
        # 构建系统上下文内容
        context_str = "## 系统上下文\n\n### 运行环境\n- 应用名称：NAS AI\n- 运行位置：NAS 设备\n- 主要功能：帮助用户管理和使用 NAS 设备\n\n### 系统配置\n"
        
        for ctx in contexts:
            context_str += f"- {ctx.name}：{ctx.value}\n"
        
        return context_str
    except Exception as e:
        logger.error(f"获取系统上下文失败：{e}")
        # 返回默认上下文
        return "## 系统上下文\n\n### 运行环境\n- 应用名称：NAS AI\n- 运行位置：NAS 设备\n- 主要功能：帮助用户管理和使用 NAS 设备"


def _build_tools_schema() -> List[Dict[str, Any]]:
    """
    构建工具函数 schema 列表，用于 AI 模型调用
    
    Returns:
        工具函数 schema 列表
    """
    tools_dict = get_all_tools()
    tools_schema = []
    
    # 直接遍历工具字典
    if isinstance(tools_dict, dict):
        for tool_name, tool_info in tools_dict.items():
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
        
        # 获取工具信息
        tool_info = tools_dict.get(tool_name) if isinstance(tools_dict, dict) else None
        
        if not tool_info:
            logger.warning(f"未找到工具：{tool_name}")
            return False, f"工具 '{tool_name}' 不存在"
        
        # 获取工具函数
        tool_func = tool_info.get('func')
        if not tool_func:
            logger.warning(f"工具 {tool_name} 没有关联的函数")
            return False, f"工具 '{tool_name}' 不可执行"
        
        # 执行工具函数
        result = tool_func(**arguments)
        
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
        role: 角色 ('user', 'assistant', 'tool')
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
    保存工具调用结果到聊天历史（结构化 JSON 格式）
    
    Args:
        session_id: 会话 ID
        model_id: 模型 ID
        tool_name: 工具名称
        arguments: 调用参数
        result: 执行结果
        success: 是否成功
    """
    # 使用结构化 JSON 格式记录工具调用和结果
    content = {
        'type': 'tool_call',
        'tool_name': tool_name,
        'arguments': arguments,
        'success': success
    }

    # 交互工具：把 AI 的提问内容显式冗余保存一份，方便回看时直接知道“问了什么”
    if tool_name == 'user_confirm':
        content['prompt'] = {'message': (arguments or {}).get('message')}
    elif tool_name == 'ask_user':
        content['prompt'] = {
            'question': (arguments or {}).get('question'),
            'options': (arguments or {}).get('options')
        }
    
    # 对于 user_confirm 工具，始终保存完整的用户确认结果
    if tool_name == 'user_confirm' and isinstance(result, dict):
        # 在 result 中加入 message，方便前端渲染
        content['result'] = {
            **result,
            'message': (arguments or {}).get('message')
        }
        content['error'] = None
    elif tool_name == 'ask_user' and isinstance(result, dict):
        # 在 result 中加入 question 和 options，方便前端渲染
        content['result'] = {
            **result,
            'question': (arguments or {}).get('question'),
            'options': (arguments or {}).get('options')
        }
        content['error'] = None
    else:
        # 其他工具的处理逻辑
        content['result'] = result if success else None
        content['error'] = result.get('error') if not success and isinstance(result, dict) else (result if not success else None)

    _save_message(
        session_id=session_id,
        model_id=model_id,
        role='assistant',
        content=json.dumps(content, ensure_ascii=False)
    )


def _save_tool_call(
    session_id: int,
    model_id: int,
    tool_name: str,
    arguments: Dict[str, Any],
    call_id: str
) -> None:
    """
    保存工具调用记录到聊天历史（等待用户交互的工具）
    
    Args:
        session_id: 会话 ID
        model_id: 模型 ID
        tool_name: 工具名称
        arguments: 调用参数
        call_id: 工具调用 ID
    """
    content = {
        'type': 'tool_call_pending',
        'tool_name': tool_name,
        'arguments': arguments,
        'call_id': call_id,
        'status': 'pending'
    }
    
    _save_message(
        session_id=session_id,
        model_id=model_id,
        role='assistant',
        content=json.dumps(content, ensure_ascii=False)
    )


def chat_simple(
    model_id: int,
    message: str
) -> Dict[str, Any]:
    """
    简单聊天函数（非流式，不带记忆和工具）
    
    Args:
        model_id: 模型 ID
        message: 用户消息内容
        
    Returns:
        包含聊天结果的字典
    """
    try:
        model = AIModel.query.get(model_id)
        if not model:
            return {
                'success': False,
                'error': '模型不存在'
            }
        
        # 构建简单消息列表
        messages = [
            {
                'role': 'system',
                'content': 'You are a helpful assistant.'
            },
            {
                'role': 'user',
                'content': message
            }
        ]
        
        # 调用 AI 模型
        api_base = model.api_base
        headers = {
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {model.api_key}'
        }
        
        payload = {
            'model': model.name,
            'messages': messages,
            'max_tokens': 2048,
            'temperature': 0.7,
            'stream': False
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
            ai_response = result['choices'][0]['message']['content']
            
            return {
                'success': True,
                'response': ai_response
            }
        else:
            try:
                error_data = response.json()
                error_msg = error_data.get('error', {}).get('message', '未知错误')
            except Exception:
                error_msg = f'HTTP {response.status_code}'
            
            return {
                'success': False,
                'error': error_msg
            }
            
    except requests.exceptions.Timeout:
        return {
            'success': False,
            'error': '请求超时，请重试'
        }
    except requests.exceptions.RequestException as e:
        return {
            'success': False,
            'error': f'请求失败：{str(e)}'
        }
    except Exception as e:
        logger.error(f"简单聊天发生异常 - 错误：{str(e)}", exc_info=True)
        return {
            'success': False,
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
    高级聊天函数（非流式，带记忆、工具和上下文）
    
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
        包含聊天结果的字典
    """
    try:
        # 使用流式高级聊天函数，然后收集所有结果
        full_response = ""
        tool_calls = []
        result_session_id = session_id
        message_id = None
        ai_message_id = None
        
        for chunk in chat_stream_advanced(
            model_id=model_id,
            message=message,
            chat_mode=chat_mode,
            session_id=session_id,
            max_tokens=max_tokens,
            temperature=temperature,
            enable_tools=enable_tools,
            enable_memory=enable_memory,
            max_history_messages=max_history_messages
        ):
            chunk_type = chunk.get('type')
            
            if chunk_type == 'start':
                result_session_id = chunk.get('session_id')
                message_id = chunk.get('message_id')
            elif chunk_type == 'chunk':
                full_response += chunk.get('content', '')
            elif chunk_type == 'tool_call':
                tool_calls.append(chunk)
            elif chunk_type == 'complete':
                ai_message_id = chunk.get('message_id')
            elif chunk_type == 'error':
                return {
                    'success': False,
                    'error': chunk.get('error', '未知错误')
                }
        
        return {
            'success': True,
            'session_id': result_session_id,
            'response': full_response,
            'message_id': message_id,
            'ai_message_id': ai_message_id,
            'tool_calls': tool_calls
        }
        
    except Exception as e:
        logger.error(f"高级聊天发生异常 - 错误：{str(e)}", exc_info=True)
        return {
            'success': False,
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
    max_tool_iterations: int = 5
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
        max_tool_iterations: 最大工具调用迭代次数（防止无限循环）
        
    Yields:
        流式响应数据块：
        - type: 'start' - 响应开始
        - type: 'chunk' - 响应内容块
        - type: 'complete' - 响应完成
        - type: 'tool_call' - 工具调用
        - type: 'tool_result' - 工具执行结果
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
            # 使用用户消息的前 50 个字作为初始标题
            initial_title = message[:50] if message else None
            chat_session = ChatSession(model_id=model_id, title=initial_title)
            db.session.add(chat_session)
            db.session.commit()
            session_id = chat_session.id
            logger.info(f"创建新会话 - 会话 ID：{session_id}, 初始标题：{initial_title}")
        else:
            chat_session = ChatSession.query.get(session_id)
            if not chat_session:
                yield {
                    'type': 'error',
                    'content': None,
                    'session_id': session_id,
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
        
        # 2. 添加规则记忆
        if enable_memory:
            rules_memory = _load_rules_memory()
            if rules_memory:
                system_messages.append({
                    'role': 'system',
                    'content': f"# AI 沟通规则\n\n{rules_memory}"
                })
                logger.debug(f"已加载规则记忆，长度：{len(rules_memory)}")
        
        # 3. 添加系统上下文
        system_context = _get_system_context()
        system_messages.append({
            'role': 'system',
            'content': system_context
        })
        
        # 4. 根据模式添加特定指令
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
        
        # 5. 获取历史消息
        history_messages = _get_conversation_history(
            session_id=session_id,
            limit=max_history_messages
        )
        
        # 6. 构建工具 schema
        tools_schema = []
        if enable_tools:
            tools_schema = _build_tools_schema()
            logger.debug(f"已加载 {len(tools_schema)} 个工具")
        
        # 发送开始事件
        yield {
            'type': 'start',
            'session_id': session_id,
            'model': model.name,
            'message_id': user_msg.id
        }
        
        # 主循环：支持多轮工具调用
        current_message = message
        iteration = 0
        final_response_content = ""
        all_tool_calls = []
        executed_tool_results = []
        
        while iteration < max_tool_iterations:
            iteration += 1
            logger.info(f"开始第 {iteration} 轮对话")
            
            # 第二轮及以后需发送 response:start(is_continuation=True)，否则前端收不到“继续响应”标记导致展示/状态错乱
            if iteration > 1:
                yield {
                    'type': 'start',
                    'session_id': session_id,
                    'model': model.name,
                    'message_id': None,
                    'is_continuation': True
                }
            
            # 构建当前消息列表
            messages = system_messages + history_messages
            
            # 添加工具 schema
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
            
            # 调用 AI 模型（流式）
            api_base = model.api_base
            headers = {
                'Content-Type': 'application/json',
                'Authorization': f'Bearer {model.api_key}'
            }
            
            logger.info(f"AI 请求 - 模型：{model.name}, 会话：{session_id}, 轮次：{iteration}")
            
            response = requests.post(
                f'{api_base}/chat/completions',
                headers=headers,
                json=payload,
                timeout=120,
                stream=True
            )
            
            if response.status_code != 200:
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
                return
            
            # 处理流式响应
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
                        
                        # 检测工具调用 - 流式累积 tool_calls
                        if 'tool_calls' in delta and delta['tool_calls']:
                            for tc in delta['tool_calls']:
                                index = tc.get('index')
                                if index is not None:
                                    if len(tool_calls) <= index:
                                        tool_calls.append({
                                            'id': '',
                                            'type': 'function',
                                            'function': {
                                                'name': '',
                                                'arguments': ''
                                            }
                                        })
                                    
                                    if 'id' in tc and tc['id']:
                                        tool_calls[index]['id'] = tc['id']
                                    if 'type' in tc and tc['type']:
                                        tool_calls[index]['type'] = tc['type']
                                    if 'function' in tc:
                                        if 'name' in tc['function'] and tc['function']['name']:
                                            tool_calls[index]['function']['name'] = tc['function']['name']
                                        if 'arguments' in tc['function'] and tc['function']['arguments']:
                                            tool_calls[index]['function']['arguments'] += tc['function']['arguments']
                        
                        # 累积文本内容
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
                    except Exception as e:
                        logger.warning(f"解析 chunk 失败：{e}")
                        continue
            
            # 如果没有工具调用，结束循环
            if not tool_calls or not enable_tools:
                logger.info(f"没有工具调用，对话结束 - 会话：{session_id}")
                final_response_content = full_response
                break
            
            # 有工具调用，处理工具
            logger.info(f"检测到 {len(tool_calls)} 个工具调用")
            all_tool_calls.extend(tool_calls)
            
            # 等待一小段时间，确保前面的 chunk 消息已经发送到前端
            # 这样可以避免工具调用消息跑到 AI 文本前面
            import time
            if full_response:
                logger.info(f"等待 chunk 消息发送完成 - 会话：{session_id}")
                time.sleep(0.15)  # 150ms 延迟，确保顺序
            
            # 首先发送所有工具调用事件（不执行），让前端按顺序渲染
            # 不要在此处遇到 user_confirm/ask_user 就 return，否则同轮的非交互工具不会被执行，且 API 会缺 tool 结果
            for tool_call in tool_calls:
                tool_name = tool_call.get('function', {}).get('name', '')
                tool_args_str = tool_call.get('function', {}).get('arguments', '{}')
                call_id = tool_call.get('id', '')
                try:
                    tool_args = json.loads(tool_args_str) if tool_args_str else {}
                except json.JSONDecodeError:
                    tool_args = {}
                logger.info(f"发送工具调用事件 - 工具：{tool_name}, 参数：{tool_args}")
                yield {
                    'type': 'tool_call',
                    'call_id': call_id,
                    'tool_name': tool_name,
                    'arguments': tool_args,
                    'session_id': session_id
                }
            
            # 所有工具调用事件都已发送，等待前端渲染完成
            time.sleep(0.1)  # 100ms 等待前端渲染
            
            # 然后执行非交互式工具（按 call_id 去重，避免同一工具被重复执行）
            executed_tool_results = []
            executed_call_ids = set()
            for tool_call in tool_calls:
                call_id = tool_call.get('id', '')
                if call_id in executed_call_ids:
                    logger.warning(f"跳过重复工具调用 - call_id: {call_id}")
                    continue
                executed_call_ids.add(call_id)
                tool_name = tool_call.get('function', {}).get('name', '')
                tool_args_str = tool_call.get('function', {}).get('arguments', '{}')
                try:
                    tool_args = json.loads(tool_args_str) if tool_args_str else {}
                except json.JSONDecodeError:
                    tool_args = {}
                if tool_name in ['user_confirm', 'ask_user']:
                    continue
                success, tool_result = _execute_tool(tool_name, tool_args)
                
                logger.info(f"工具执行完成 - 工具：{tool_name}, 成功：{success}")
                
                # 等待一小段时间，确保 tool_call 消息已经发送到前端并渲染
                time.sleep(0.1)  # 100ms 延迟
                
                # 发送工具执行结果事件
                yield {
                    'type': 'tool_result',
                    'call_id': call_id,
                    'tool_name': tool_name,
                    'result': tool_result,
                    'success': success,
                    'session_id': session_id
                }
                
                executed_tool_results.append({
                    'call_id': call_id,
                    'tool_name': tool_name,
                    'arguments': tool_args,
                    'result': tool_result,
                    'success': success
                })
            
            # 所有工具执行完成后，如果有工具调用但没有用户交互工具，继续循环
            if executed_tool_results:
                # 工具执行完成，继续下一轮循环
                # full_response 已经包含调用前的内容，会在下一轮继续累积
                pass
            
            # 按正确顺序保存消息到数据库
            if tool_calls:
                # 1. 首先保存调用工具前的 AI 响应（如果有的话）
                # 这样确保"我将为你查询文件列表"这类话语先被保存到数据库
                if full_response:
                    pre_tool_msg = _save_message(
                        session_id=session_id,
                        model_id=model_id,
                        role='assistant',
                        content=full_response
                    )
                    logger.info(f"AI 工具调用前的响应已保存 - 会话：{session_id}, 消息 ID: {pre_tool_msg.id}")
                
                # 2. 保存 AI 的工具调用消息到历史（用于后续 AI 对话，不保存到数据库）
                tool_call_msg = {
                    'role': 'assistant',
                    'content': full_response if full_response else None,
                    'tool_calls': tool_calls
                }
                history_messages.append(tool_call_msg)
                
                # 3. 保存每个工具的结果到历史（用于后续 AI 对话）
                for tool_result_item in executed_tool_results:
                    tool_result_msg = {
                        'role': 'tool',
                        'tool_call_id': tool_result_item['call_id'],
                        'content': json.dumps(tool_result_item['result'], ensure_ascii=False)
                    }
                    history_messages.append(tool_result_msg)
                
                # 4. 最后保存工具调用结果到数据库（在 AI 响应之后）
                for tool_result_item in executed_tool_results:
                    _save_tool_call_result(
                        session_id=session_id,
                        model_id=model_id,
                        tool_name=tool_result_item['tool_name'],
                        arguments=tool_result_item['arguments'],
                        result=tool_result_item['result'],
                        success=tool_result_item['success']
                    )
                    logger.info(f"工具调用结果已保存 - 会话：{session_id}, 工具：{tool_result_item['tool_name']}")
            
            # 若本轮含有 user_confirm/ask_user，需等待前端返回结果后再继续，此处先 return
            has_interactive = any(
                t.get('function', {}).get('name') in ['user_confirm', 'ask_user']
                for t in tool_calls
            )
            if has_interactive:
                logger.info("存在需用户交互的工具，等待前端返回结果后由 _handle_tool_result 继续")
                return
            
            # 更新 full_response 为工具执行后的响应（如果有的话）
            if full_response:
                final_response_content = full_response
            
            # 继续下一轮循环，将工具结果作为上下文
            
        # 保存最终响应（在多轮循环结束后）
        ai_msg = None
        
        # 如果有工具执行，最终响应应该在工具结果之后保存
        if executed_tool_results and final_response_content:
            # 保存工具执行后的 AI 最终响应
            ai_msg = _save_message(
                session_id=session_id,
                model_id=model_id,
                role='assistant',
                content=final_response_content
            )
            logger.info(f"AI 最终响应已保存 - 会话：{session_id}, 消息 ID: {ai_msg.id}")
        elif final_response_content:
            # 没有工具调用，直接保存 AI 响应
            ai_msg = _save_message(
                session_id=session_id,
                model_id=model_id,
                role='assistant',
                content=final_response_content
            )
            logger.info(f"AI 响应已保存 - 会话：{session_id}, 消息 ID: {ai_msg.id}")
        elif executed_tool_results:
            # 如果只有工具调用没有最终响应，也记录一条消息说明工具已执行
            tool_summary = f"已执行工具：{', '.join([t['tool_name'] for t in executed_tool_results])}"
            ai_msg = _save_message(
                session_id=session_id,
                model_id=model_id,
                role='assistant',
                content=tool_summary
            )
            logger.info(f"工具执行摘要已保存 - 会话：{session_id}, 消息 ID: {ai_msg.id}")
        
        # 更新会话时间
        if chat_session:
            chat_session.updated_at = datetime.now(timezone.utc)
            # 如果还没有标题（这种情况不应该发生，但为了安全保留）
            if not chat_session.title and message:
                # 使用用户消息生成标题（前 50 个字）
                chat_session.title = message[:50]
            db.session.commit()
        
        # 发送完整响应事件
        yield {
            'type': 'complete',
            'content': final_response_content,
            'session_id': session_id,
            'message_id': ai_msg.id if ai_msg else None,
            'chunk_count': chunk_count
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