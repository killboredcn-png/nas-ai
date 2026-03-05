# WebSocket 工具调用前端集成指南

## 概述

AI 在聊天过程中可以调用工具，前端需要特殊展示 AI 的工具调用过程和结果，并在工具执行完成后将结果返回给 AI。

## WebSocket 事件流程

### 1. 客户端发送消息

```javascript
socket.emit('chat:message', {
    model_id: 1,
    message: '请帮我查看当前时间',
    session_id: 123,  // 可选
    chat_mode: 'chat'  // 'chat' 或 'task'
});
```

### 2. 接收 AI 响应事件

#### 2.1 响应开始
```javascript
socket.on('response:start', (data) => {
    // data: { session_id, model }
    console.log('AI 开始响应');
});
```

#### 2.2 响应内容块（流式）
```javascript
socket.on('response:chunk', (data) => {
    // data: { content, session_id, chunk_id }
    appendToChat(data.content);
});
```

#### 2.3 工具调用事件（重要）
```javascript
socket.on('tool:call', (data) => {
    // data: { call_id, tool_name, arguments, session_id }
    // 示例：{ call_id: 'call_abc123', tool_name: 'get_current_time', arguments: { format: '%Y-%m-%d' }, session_id: 123 }
    
    // 1. 在聊天界面显示工具调用状态
    showToolCalling(data.tool_name, data.arguments);
    
    // 2. 执行工具（根据工具名称调用相应的前端逻辑）
    executeTool(data.tool_name, data.arguments)
        .then(result => {
            // 3. 工具执行成功后，发送结果给后端
            socket.emit('tool:result', {
                call_id: data.call_id,
                tool_name: data.tool_name,
                result: result,  // 工具执行结果
                success: true,
                session_id: data.session_id
            });
        })
        .catch(error => {
            // 4. 工具执行失败
            socket.emit('tool:result', {
                call_id: data.call_id,
                tool_name: data.tool_name,
                result: { error: error.message },
                success: false,
                session_id: data.session_id
            });
        });
});
```

#### 2.4 工具执行结果通知
```javascript
socket.on('tool:executed', (data) => {
    // data: { call_id, tool_name, result, success, session_id }
    // 更新 UI 显示工具执行结果
    updateToolResult(data);
});
```

#### 2.5 响应完成
```javascript
socket.on('response:complete', (data) => {
    // data: { content, session_id, message_id, chunk_count, elapsed_time }
    console.log('AI 响应完成');
});
```

#### 2.6 错误处理
```javascript
socket.on('error', (data) => {
    // data: { message, session_id }
    showError(data.message);
});
```

## 前端实现示例

### React 示例组件

```javascript
import { useEffect, useState, useRef } from 'react';
import { io } from 'socket.io-client';

function ChatComponent() {
    const [messages, setMessages] = useState([]);
    const [toolCalls, setToolCalls] = useState({});
    const socketRef = useRef(null);

    useEffect(() => {
        // 初始化 WebSocket 连接
        socketRef.current = io('http://localhost:18123', {
            transports: ['websocket'],
            withCredentials: true
        });

        const socket = socketRef.current;

        // 连接成功
        socket.on('connect', () => {
            console.log('WebSocket 已连接');
        });

        // 接收消息
        socket.on('response:start', (data) => {
            // 添加 AI 响应消息占位
            setMessages(prev => [...prev, {
                role: 'assistant',
                content: '',
                isStreaming: true
            }]);
        });

        socket.on('response:chunk', (data) => {
            // 追加流式内容
            setMessages(prev => {
                const newMessages = [...prev];
                const lastMsg = newMessages[newMessages.length - 1];
                if (lastMsg && lastMsg.role === 'assistant') {
                    lastMsg.content += data.content;
                }
                return newMessages;
            });
        });

        // 工具调用
        socket.on('tool:call', (data) => {
            console.log('AI 请求调用工具:', data);
            
            // 添加工具调用消息
            const toolCallMsg = {
                role: 'tool_call',
                call_id: data.call_id,
                tool_name: data.tool_name,
                arguments: data.arguments,
                status: 'calling'
            };
            
            setMessages(prev => [...prev, toolCallMsg]);
            setToolCalls(prev => ({ ...prev, [data.call_id]: data }));

            // 执行工具
            executeTool(data.tool_name, data.arguments)
                .then(result => {
                    // 更新工具调用状态
                    setMessages(prev => prev.map(msg => 
                        msg.call_id === data.call_id 
                            ? { ...msg, status: 'completed', result }
                            : msg
                    ));
                    
                    // 发送结果给后端
                    socket.emit('tool:result', {
                        call_id: data.call_id,
                        tool_name: data.tool_name,
                        result: result,
                        success: true,
                        session_id: data.session_id
                    });
                })
                .catch(error => {
                    setMessages(prev => prev.map(msg => 
                        msg.call_id === data.call_id 
                            ? { ...msg, status: 'failed', error: error.message }
                            : msg
                    ));
                    
                    socket.emit('tool:result', {
                        call_id: data.call_id,
                        tool_name: data.tool_name,
                        result: { error: error.message },
                        success: false,
                        session_id: data.session_id
                    });
                });
        });

        // 工具执行结果通知
        socket.on('tool:executed', (data) => {
            console.log('工具执行结果:', data);
            // 可以在这里更新 UI 显示工具执行结果
        });

        // AI 继续响应（工具执行后）
        socket.on('response:chunk', (data) => {
            // 处理 AI 看到工具结果后的继续响应
            setMessages(prev => {
                const newMessages = [...prev];
                const lastMsg = newMessages[newMessages.length - 1];
                if (lastMsg && lastMsg.role === 'assistant') {
                    lastMsg.content += data.content;
                }
                return newMessages;
            });
        });

        socket.on('response:complete', (data) => {
            console.log('AI 响应完成', data);
            setMessages(prev => {
                const newMessages = [...prev];
                const lastMsg = newMessages[newMessages.length - 1];
                if (lastMsg) {
                    lastMsg.isStreaming = false;
                }
                return newMessages;
            });
        });

        socket.on('error', (data) => {
            console.error('WebSocket 错误:', data);
        });

        return () => {
            socket.disconnect();
        };
    }, []);

    // 发送消息
    const sendMessage = (message, sessionId = null) => {
        // 添加用户消息
        setMessages(prev => [...prev, {
            role: 'user',
            content: message,
            timestamp: new Date()
        }]);

        // 发送到 WebSocket
        socketRef.current.emit('chat:message', {
            model_id: 1,
            message: message,
            session_id: sessionId,
            chat_mode: 'chat'
        });
    };

    // 工具执行函数示例
    const executeTool = async (toolName, args) => {
        switch (toolName) {
            case 'get_current_time':
                return new Promise((resolve) => {
                    const now = new Date();
                    const format = args.format || '%Y-%m-%d %H:%M:%S';
                    // 简单格式化（实际应使用更完整的实现）
                    const timeStr = now.toLocaleString('zh-CN');
                    setTimeout(() => resolve({ time: timeStr }), 500);
                });
            
            case 'list_directory':
                // 调用后端 API 获取目录列表
                const response = await fetch('/api/tools/list_directory', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ path: args.path })
                });
                return await response.json();
            
            default:
                throw new Error(`未知工具：${toolName}`);
        }
    };

    return (
        <div className="chat-container">
            {messages.map((msg, index) => (
                <div key={index} className={`message ${msg.role}`}>
                    {msg.role === 'tool_call' ? (
                        <div className="tool-call-message">
                            <div className="tool-icon">🔧</div>
                            <div className="tool-info">
                                <div className="tool-name">
                                    调用工具：{msg.tool_name}
                                </div>
                                <div className="tool-args">
                                    参数：{JSON.stringify(msg.arguments)}
                                </div>
                                {msg.status === 'calling' && (
                                    <div className="tool-status">执行中...</div>
                                )}
                                {msg.status === 'completed' && (
                                    <div className="tool-result">
                                        结果：{JSON.stringify(msg.result)}
                                    </div>
                                )}
                                {msg.status === 'failed' && (
                                    <div className="tool-error">
                                        失败：{msg.error}
                                    </div>
                                )}
                            </div>
                        </div>
                    ) : (
                        <div className="message-content">
                            {msg.content}
                        </div>
                    )}
                </div>
            ))}
        </div>
    );
}
```

## 工具调用 UI 展示建议

### 1. 工具调用卡片
```
┌─────────────────────────────────────┐
│ 🔧 调用工具：get_current_time       │
├─────────────────────────────────────┤
│ 参数：{ format: "%Y-%m-%d" }        │
│ 状态：执行中...                     │
└─────────────────────────────────────┘
```

### 2. 工具执行成功
```
┌─────────────────────────────────────┐
│ ✅ 工具执行成功                     │
├─────────────────────────────────────┤
│ 工具：get_current_time              │
│ 结果：2026-03-05 14:30:00           │
└─────────────────────────────────────┘
```

### 3. 工具执行失败
```
┌─────────────────────────────────────┐
│ ❌ 工具执行失败                     │
├─────────────────────────────────────┤
│ 工具：list_directory                │
│ 错误：权限不足，无法访问该目录      │
└─────────────────────────────────────┘
```

## 完整事件时序图

```
用户                前端                 后端 (WebSocket)           AI 模型
 │                   │                        │                      │
 ├─ 发送消息 ───────>│                        │                      │
 │                   ├─ chat:message ────────>│                      │
 │                   │                        ├─ 调用 AI ──────────>│
 │                   │                        │                      │
 │                   │<─ response:start ──────┤                      │
 │                   │                        │                      │
 │                   │<─ response:chunk ──────┤ (流式内容)           │
 │                   │                        │                      │
 │                   │                        ├─ tool_calls 返回 ───│
 │                   │<─ tool:call ───────────┤                      │
 │                   │                        │                      │
 ├─ 显示工具调用 ───>│                        │                      │
 │                   ├─ 执行工具 ────────────────────────────────────│
 │                   │                        │                      │
 │                   ├─ tool:result ─────────>│                      │
 │                   │                        ├─ 发送工具结果 ─────>│
 │                   │                        │                      │
 │                   │<─ response:chunk ──────┤ (AI 继续响应)        │
 │                   │<─ response:complete ───┤                      │
 │                   │                        │                      │
 ├─ 显示最终结果 ───>│                        │                      │
 │                   │                        │                      │
```

## 注意事项

1. **工具调用状态管理**: 前端需要维护工具调用的状态（待执行、执行中、已完成、失败）
2. **多个工具调用**: AI 可能一次性调用多个工具，需要全部执行完成后才发送结果
3. **错误处理**: 工具执行失败时要及时通知后端，AI 会给出友好的错误提示
4. **UI 反馈**: 在工具执行过程中给用户清晰的视觉反馈
5. **超时处理**: 如果工具执行时间过长，考虑添加超时机制

## 可用工具列表

查看 `backend/app/tools/` 目录下可用的工具及其参数定义。

当前可用工具：
- `get_current_time`: 获取当前时间
- `list_directory`: 列举目录内容
