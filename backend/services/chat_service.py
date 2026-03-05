"""AI 聊天服务模块
提供高级流式聊天入口：带记忆、工具和上下文
"""
from typing import Any, Dict, List, Optional, Generator, Tuple
from datetime import datetime, timezone
import os
import json
import requests

from app.models.ai_model import AIModel, ChatSession, ChatMessage
from app.models.system_context import SystemContext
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
    保存工具调用结果到聊天历史（Markdown格式）
    
    Args:
        session_id: 会话 ID
        model_id: 模型 ID
        tool_name: 工具名称
        arguments: 调用参数
        result: 执行结果
        success: 是否成功
    """
    # 使用 Markdown 格式记录工具调用和结果
    if success:
        result_str = json.dumps(result, ensure_ascii=False, indent=2) if isinstance(result, (dict, list)) else str(result)
        content = f"### 🔧 工具调用结果\n\n**工具名称**: `{tool_name}`\n\n**调用参数**:\n```json\n{json.dumps(arguments, ensure_ascii=False, indent=2)}\n```\n\n**执行结果**:\n```\n{result_str}\n```\n"
    else:
        error_msg = result.get('error', '未知错误') if isinstance(result, dict) else str(result)
        content = f"### 🔧 工具调用结果\n\n**工具名称**: `{tool_name}`\n\n**调用参数**:\n```json\n{json.dumps(arguments, ensure_ascii=False, indent=2)}\n```\n\n**执行失败**:\n```\n{error_msg}\n```\n"
    
    _save_message(
        session_id=session_id,
        model_id=model_id,
        role='assistant',
        content=content
    )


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
        wait_for_tool_result: 是否等待工具结果（True 时会在工具调用后等待前端返回结果）
        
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
                'content': "## 当前模式：任务模式\n\n你正在帮助用户执行具体任务。"
            })
        else:
            system_messages.append({
                'role': 'system',
                'content': "## 当前模式：聊天模式\n\n你正在与用户进行日常对话。"
            })
        
        # 4. 获取历史消息
        history_messages = _get_conversation_history(
            session_id=session_id,
            limit=max_history_messages
        )
        
        # 5. 构建完整消息列表
        messages = system_messages + history_messages
        
        # 6. 构建工具 schema
        tools_schema = []
        if enable_tools:
            tools_schema = _build_tools_schema()
            logger.debug(f"已加载 {len(tools_schema)} 个工具")
        
        # 调用 AI 模型（流式）
        api_base = model.api_base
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
            'model': model.name,
            'message_id': user_msg.id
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
            tool_calls_dict = {}  # 使用字典来存储和拼接流式工具调用，key为工具调用索引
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
                        
                        # 处理工具调用：在流式响应中，工具调用会被分成多个chunk返回，需要正确拼接
                        if 'tool_calls' in delta and delta['tool_calls']:
                            for tool_call_delta in delta['tool_calls']:
                                if not tool_call_delta or not isinstance(tool_call_delta, dict):
                                    continue
                                    
                                # 获取工具调用的索引和内容
                                index = tool_call_delta.get('index', 0)
                                call_id = tool_call_delta.get('id')
                                function_delta = tool_call_delta.get('function', {})
                                
                                # 初始化或更新工具调用
                                if index not in tool_calls_dict:
                                    tool_calls_dict[index] = {
                                        'id': call_id,
                                        'function': {
                                            'name': '',
                                            'arguments': ''
                                        }
                                    }
                                
                                # 更新工具调用的id
                                if call_id:
                                    tool_calls_dict[index]['id'] = call_id
                                
                                # 更新工具调用的function信息
                                if function_delta:
                                    # 更新工具名称
                                    if 'name' in function_delta:
                                        tool_calls_dict[index]['function']['name'] = function_delta['name']
                                    # 更新工具参数（流式参数是增量返回的，需要拼接）
                                    if 'arguments' in function_delta:
                                        tool_calls_dict[index]['function']['arguments'] += function_delta['arguments']
                        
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
            
            # 将拼接完成的工具调用转换为列表，并过滤掉无效的工具调用
            tool_calls = []
            for index in sorted(tool_calls_dict.keys()):
                tool_call = tool_calls_dict[index]
                call_id = tool_call.get('id')
                function_info = tool_call.get('function', {})
                tool_name = function_info.get('name', '')
                
                # 只添加有效的工具调用
                if call_id and tool_name:
                    tool_calls.append(tool_call)
                    logger.debug(f"最终有效的工具调用：id={call_id}, name={tool_name}, arguments={function_info.get('arguments', '')}")
                else:
                    logger.warning(f"过滤掉无效的工具调用：{tool_call}")
            
            # 保存完整响应
            ai_msg = None
            if full_response or tool_calls:
                # 如果有工具调用，处理工具调用
                if tool_calls and enable_tools:
                    logger.info(f"检测到 {len(tool_calls)} 个工具调用")
                    
                    # 更新会话时间
                    if chat_session:
                        chat_session.updated_at = datetime.now(timezone.utc)
                        if not chat_session.title:
                            chat_session.title = message[:50]
                        db.session.commit()
                    
                    # 处理工具调用
                    executed_tool_results = []
                    for tool_call in tool_calls:
                        tool_name = tool_call.get('function', {}).get('name', '')
                        tool_args_str = tool_call.get('function', {}).get('arguments', '{}')
                        call_id = tool_call.get('id', '')
                        
                        try:
                            tool_args = json.loads(tool_args_str) if tool_args_str else {}
                        except json.JSONDecodeError:
                            tool_args = {}
                        
                        logger.info(f"执行工具 - 工具：{tool_name}, 参数：{tool_args}")
                        
                        # 检查user_confirmation工具只能在chat模式下使用
                        if tool_name == 'user_confirmation' and chat_mode != 'chat':
                            logger.warning(f"user_confirmation工具只能在聊天模式下使用，当前模式：{chat_mode}")
                            
                            # 发送工具调用事件
                            yield {
                                'type': 'tool_call',
                                'call_id': call_id,
                                'tool_name': tool_name,
                                'arguments': tool_args,
                                'session_id': session_id
                            }
                            
                            # 返回错误结果
                            success = False
                            tool_result = {'error': 'user_confirmation工具只能在聊天模式下使用，任务模式下不可用。'}
                        else:
                            # 发送工具调用事件
                            yield {
                                'type': 'tool_call',
                                'call_id': call_id,
                                'tool_name': tool_name,
                                'arguments': tool_args,
                                'session_id': session_id
                            }
                            
                            # 执行工具
                            success, tool_result = _execute_tool(tool_name, tool_args)
                        
                        # 发送工具执行结果事件
                        yield {
                            'type': 'tool_result',
                            'call_id': call_id,
                            'tool_name': tool_name,
                            'result': tool_result,
                            'success': success,
                            'session_id': session_id
                        }
                        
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
                    
                    # 如果有工具调用，再次调用 AI 来处理工具结果
                    if executed_tool_results:
                        logger.info(f"发送工具结果给 AI 进行二次处理 - 会话：{session_id}")
                        
                        # 添加工具调用和结果到消息
                        tool_messages = []
                        
                        # 添加 AI 的工具调用消息
                        tool_call_msg = {
                            'role': 'assistant',
                            'content': '',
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
                        
                        response2 = requests.post(
                            f'{api_base}/chat/completions',
                            headers=headers,
                            json=payload,
                            timeout=120,
                            stream=True
                        )
                        
                        if response2.status_code == 200:
                            logger.info(f"第二次 AI 响应开始 - 会话：{session_id}")
                            
                            # 发送响应开始事件（告知前端 AI 开始继续响应）
                            yield {
                                'type': 'start',
                                'content': '',
                                'session_id': session_id,
                                'chunk_id': 0,
                                'is_continuation': True
                            }
                            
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
                                            logger.debug(f"收到 AI chunk #{chunk_count}: {content[:50]}")
                                            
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
                            
                            logger.info(f"第二次 AI 响应结束 - 会话：{session_id}")
                    
                    # 保存最终响应
                    if full_response:
                        ai_msg = _save_message(
                            session_id=session_id,
                            model_id=model_id,
                            role='assistant',
                            content=full_response
                        )
                        logger.info(f"AI 最终响应已保存 - 会话：{session_id}")
                else:
                    # 没有工具调用，保存正常响应
                    if full_response:
                        ai_msg = _save_message(
                            session_id=session_id,
                            model_id=model_id,
                            role='assistant',
                            content=full_response
                        )
                        
                        # 更新会话时间
                        if chat_session:
                            chat_session.updated_at = datetime.now(timezone.utc)
                            if not chat_session.title:
                                chat_session.title = message[:50]
                            db.session.commit()
                
                # 发送完整响应事件
                yield {
                    'type': 'complete',
                    'content': full_response,
                    'session_id': session_id,
                    'message_id': ai_msg.id if ai_msg else None,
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