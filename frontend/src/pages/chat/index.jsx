import { useState, useEffect, useRef, useCallback } from 'react'
import { Button, Dropdown, message } from 'antd'
import {
  SendOutlined,
  BulbOutlined,
  ReadOutlined,
  ToolOutlined,
  FileTextOutlined,
  EditOutlined,
  RobotOutlined,
  UserOutlined,
} from '@ant-design/icons'
import logo from '../../assets/logo.png'
import './Chat.css'
import MarkdownRenderer from '../../components/MarkdownRenderer'
import ToolCallDisplay from '../../components/ToolCallDisplay'
import { modelsAPI, chatAPI, toolsAPI } from '../../api'
import { wsService } from '../../utils/websocket'
import ConnectionStatus from '../../components/ConnectionStatus'

function Chat() {
  const [activeModel, setActiveModel] = useState(null)
  const [activeSession, setActiveSession] = useState(null)
  const [messages, setMessages] = useState([])
  const [inputMessage, setInputMessage] = useState('')
  const [sending, setSending] = useState(false)
  const [isComposing, setIsComposing] = useState(false)
  const [wsConnected, setWsConnected] = useState(false)
  const [userAvatar, setUserAvatar] = useState(null)

  // 流式响应状态
  const [isStreaming, setIsStreaming] = useState(false)
  


  const messagesEndRef = useRef(null)
  const textareaRef = useRef(null)
  const streamingMessageRef = useRef(null)
  const streamStartTimeRef = useRef(null)
  const toolCallsRef = useRef({})  // 存储工具调用信息

  // 初始化 WebSocket 连接
  useEffect(() => {
    const initWebSocket = async () => {
      try {
        await wsService.connect()
        setWsConnected(true)
        console.log('[Chat] WebSocket 连接成功')
      } catch (err) {
        console.error('WebSocket 连接失败:', err)
        message.warning('实时连接失败，将使用普通模式')
      }
    }

    initWebSocket()

    // 注册事件监听
    const handleWsResponseStart = (data) => {
      console.log('[WebSocket] 响应开始:', data)
      setIsStreaming(true)
      streamStartTimeRef.current = Date.now()

      // 创建流式消息引用
      streamingMessageRef.current = {
        id: Date.now(),
        role: 'assistant',
        content: '',
        created_at: new Date().toISOString(),
        isStreaming: true
      }
      
      // 检查是否是工具调用后的继续响应
      const isContinuation = data.is_continuation || false
      
      // 如果是继续响应，立即添加到消息列表
      if (isContinuation) {
        setMessages(prev => [...prev, streamingMessageRef.current])
      }
      // 否则，暂不添加到消息列表，等待工具调用完成后再添加
      // 这样可以确保工具调用消息在AI回复消息之前显示
    }
    


    const handleWsResponseChunk = (data) => {
      // 累积流式内容并更新消息
      
      // 检查是否是工具调用后的继续响应
      const isContinuation = data.is_continuation || false
      
      // 如果是继续响应且没有流式消息引用，创建一个新的
      if (isContinuation && !streamingMessageRef.current) {
        streamingMessageRef.current = {
          id: Date.now(),
          role: 'assistant',
          content: '',
          created_at: new Date().toISOString(),
          isStreaming: true
        }
      }
      
      // 如果没有流式消息引用，创建一个新的
      if (!streamingMessageRef.current) {
        streamingMessageRef.current = {
          id: Date.now(),
          role: 'assistant',
          content: '',
          created_at: new Date().toISOString(),
          isStreaming: true
        }
      }
      
      // 累积内容
      streamingMessageRef.current.content += data.content
      
      // 触发重新渲染
      setMessages(prev => {
        const newMessages = [...prev]
        const idx = newMessages.findIndex(m => m.id === streamingMessageRef.current?.id)
        if (idx !== -1) {
          newMessages[idx] = { ...streamingMessageRef.current }
        } else {
          // 如果消息还没有添加到列表中，添加它
          newMessages.push(streamingMessageRef.current)
        }
        return newMessages
      })
    }

    const handleWsResponseComplete = (data) => {
      console.log('[WebSocket] 响应完成:', data)
      console.log('[WebSocket] streamingMessageRef:', streamingMessageRef.current)
      
      setIsStreaming(false)
      setSending(false)

      const elapsed = Date.now() - streamStartTimeRef.current
      console.log(`[WebSocket] 流式传输完成，耗时：${elapsed}ms, 块数：${data.chunk_count}`)

      // 使用函数式更新，不依赖外部变量
      setMessages(prev => {
        console.log('[WebSocket] 更新前的消息数量:', prev.length)
        const newMessages = prev.map(msg => {
          // 检查是否是当前的流式消息
          if (msg.isStreaming === true && msg.role === 'assistant') {
            console.log('[WebSocket] 找到流式消息 ID:', msg.id, '更新为 isStreaming=false')
            return {
              ...msg,
              content: data.content,
              isStreaming: false,
              message_id: data.message_id
            }
          }
          return msg
        })
        
        // 如果消息还没有添加到列表中，添加它
        const idx = newMessages.findIndex(m => m.id === streamingMessageRef.current?.id)
        if (idx === -1 && streamingMessageRef.current) {
          newMessages.push({
            ...streamingMessageRef.current,
            content: data.content,
            isStreaming: false,
            message_id: data.message_id
          })
        }
        
        console.log('[WebSocket] 更新后的消息数量:', newMessages.length)
        return newMessages
      })

      streamingMessageRef.current = null

      // 刷新 Dashboard 的会话列表
      window.dispatchEvent(new CustomEvent('refreshSessions', { detail: { skipFetch: true } }))
    }

    const handleWsToolCall = (data) => {
      console.log('[WebSocket] 工具调用:', data)
      
      const { call_id, tool_name, arguments: args, session_id } = data
      
      // 检查工具名称是否为 unknown，如果是则跳过
      if (tool_name === 'unknown') {
        console.log('[WebSocket] 跳过未知工具调用:', tool_name)
        return
      }
      
      // 确保 call_id 存在，如果不存在则生成一个临时 ID
      const effectiveCallId = call_id || `temp-${Date.now()}`
      
      // 直接在 setMessages 回调中检查和添加工具调用消息
      setMessages(prev => {
        // 检查是否已经存在相同 call_id 的工具调用消息
        const existingToolCallIndex = prev.findIndex(msg => msg.call_id === effectiveCallId)
        if (existingToolCallIndex === -1) {
          // 添加工具调用消息到聊天列表（初始状态为 calling）
          const toolCallMsg = {
            id: `tool-${effectiveCallId}`,
            role: 'tool_call',
            call_id: effectiveCallId,
            tool_name,
            arguments: args || {}, // 确保 arguments 不是 undefined 或 null
            status: 'calling',
            session_id: session_id || activeSession?.id || null, // 保存 session_id
            created_at: new Date().toISOString()
          }
          return [...prev, toolCallMsg]
        } else {
          console.log('[WebSocket] 工具调用已存在，跳过重复添加:', effectiveCallId)
          return prev
        }
      })
      
      // 注意：工具现在由后端直接执行，前端只负责显示
      // 不需要调用 API，也不需要发送结果给后端
    }

    const handleWsToolExecuted = (data) => {
      console.log('[WebSocket] 工具执行完成:', data)
      
      const { call_id, tool_name, result, success, session_id } = data
      
      // 确保 call_id 存在
      const effectiveCallId = call_id || `temp-${Date.now()}`
      
      console.log('[WebSocket] 查找工具消息 call_id:', effectiveCallId)
      console.log('[WebSocket] 工具名称:', tool_name)
      console.log('[WebSocket] 执行结果:', result)
      console.log('[WebSocket] 执行是否成功:', success)
      
      // 直接在 setMessages 回调中操作最新的消息列表
      setMessages(prev => {
        // 遍历所有消息，查找匹配的工具调用消息
        console.log('[WebSocket] 当前消息列表:', prev)
        
        let updated = false
        const newMessages = prev.map(msg => {
          if (msg.role === 'tool_call' && msg.call_id === effectiveCallId) {
            updated = true
            console.log('[WebSocket] 找到匹配的工具消息，更新状态')
            
            // 特殊处理 user_confirmation 工具
            if (tool_name === 'user_confirmation' && success) {
              // 检查结果类型，如果是 confirmation_request，保持状态为 calling
              if (result.type === 'confirmation_request') {
                console.log('[WebSocket] user_confirmation 工具返回确认请求，保持状态为 calling')
                return { ...msg, result } // 只更新 result，不改变状态
              }
            }
            
            // 普通工具的状态更新
            if (success) {
              return { ...msg, status: 'completed', result }
            } else {
              const error = result?.error || '执行失败'
              return { ...msg, status: 'failed', error }
            }
          }
          return msg
        })
        
        if (!updated) {
          console.warn('[WebSocket] 未找到对应的工具消息，可能还未创建或 call_id 不匹配')
          // 如果消息不存在，添加一个新的
          newMessages.push({
            id: `tool-${effectiveCallId}`,
            role: 'tool_call',
            call_id: effectiveCallId,
            tool_name,
            arguments: args || {},
            status: success ? (tool_name === 'user_confirmation' && result?.type === 'confirmation_request' ? 'calling' : 'completed') : 'failed',
            result: success ? result : null,
            error: success ? null : (result?.error || '执行失败'),
            session_id: session_id || activeSession?.id || null,
            created_at: new Date().toISOString()
          })
        }
        
        return newMessages
      })
    }

    // 处理用户确认
    const handleUserConfirm = (callId) => {
      console.log('[Chat] 用户确认工具调用:', callId)
      try {
        // 检查当前消息列表，找到对应的工具调用消息，获取 session_id
        const toolCallMsg = messages.find(msg => msg.call_id === callId)
        const sessionId = toolCallMsg?.session_id || activeSession?.id || null
        
        // 只有当工具调用消息存在且状态为 calling 时才发送确认结果
        if (toolCallMsg && toolCallMsg.status === 'calling') {
          wsService.sendUserConfirmationResult(callId, sessionId, true)
          
          // 更新工具调用消息的状态为 completed，表示已经处理过了
          setMessages(prev => prev.map(msg => {
            if (msg.call_id === callId) {
              return { ...msg, status: 'completed', user_confirmed: true }
            }
            return msg
          }))
        }
      } catch (error) {
        console.error('[Chat] 发送确认结果失败:', error)
      }
    }

    // 处理用户拒绝
    const handleUserReject = (callId) => {
      console.log('[Chat] 用户拒绝工具调用:', callId)
      try {
        // 检查当前消息列表，找到对应的工具调用消息，获取 session_id
        const toolCallMsg = messages.find(msg => msg.call_id === callId)
        const sessionId = toolCallMsg?.session_id || activeSession?.id || null
        
        // 只有当工具调用消息存在且状态为 calling 时才发送拒绝结果
        if (toolCallMsg && toolCallMsg.status === 'calling') {
          wsService.sendUserConfirmationResult(callId, sessionId, false)
          
          // 更新工具调用消息的状态为 completed，表示已经处理过了
          setMessages(prev => prev.map(msg => {
            if (msg.call_id === callId) {
              return { ...msg, status: 'completed', user_confirmed: false }
            }
            return msg
          }))
        }
      } catch (error) {
        console.error('[Chat] 发送拒绝结果失败:', error)
      }
    }

    const handleWsError = (data) => {
      console.error('[WebSocket] 错误:', data)
      message.error(data.message || '发生错误')
      setSending(false)
      setIsStreaming(false)
    }

    const handleWsDisconnected = () => {
      setWsConnected(false)
    }

    wsService.on('response:start', handleWsResponseStart)
    wsService.on('response:chunk', handleWsResponseChunk)
    wsService.on('response:complete', handleWsResponseComplete)
    wsService.on('tool:call', handleWsToolCall)
    wsService.on('tool:executed', handleWsToolExecuted)
    wsService.on('error', handleWsError)
    wsService.on('disconnected', handleWsDisconnected)

    return () => {
      wsService.off('response:start', handleWsResponseStart)
      wsService.off('response:chunk', handleWsResponseChunk)
      wsService.off('response:complete', handleWsResponseComplete)
      wsService.off('tool:call', handleWsToolCall)
      wsService.off('tool:executed', handleWsToolExecuted)
      wsService.off('error', handleWsError)
      wsService.off('disconnected', handleWsDisconnected)
    }
  }, [])

  const fetchMessages = async (modelId) => {
    if (!modelId) return
    try {
      const data = await chatAPI.getMessages(modelId)
      setMessages(data.messages || [])
    } catch (err) {
      console.error('获取消息历史失败:', err)
    }
  }

  const fetchActiveModel = useCallback(async () => {
    try {
      const data = await modelsAPI.getAll()
      const active = data.models?.find(m => m.is_active)
      if (active) {
        setActiveModel(active)
        fetchMessages(active.id)
      }
    } catch (err) {
      console.error('获取模型列表失败:', err)
    }
  }, [])

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  useEffect(() => {
    fetchActiveModel()

    // 获取用户头像
    const fetchUserAvatar = async () => {
      try {
        const res = await fetch('/api/auth/check')
        const data = await res.json()
        if (data.authenticated && data.user) {
          setUserAvatar(data.user.avatar_url)
        }
      } catch (err) {
        console.error('获取用户头像失败:', err)
      }
    }
    fetchUserAvatar()

    const handleSwitchModel = (event) => {
      const { model, session, messages: newMessages } = event.detail
      setActiveModel(model)
      setActiveSession(session || null)
      setMessages(newMessages)
    }

    const handleNewChatEvent = (event) => {
      const { session } = event.detail || {}
      handleNewChat(session)
    }

    window.addEventListener('switchChatModel', handleSwitchModel)
    window.addEventListener('newChat', handleNewChatEvent)

    return () => {
      window.removeEventListener('switchChatModel', handleSwitchModel)
      window.removeEventListener('newChat', handleNewChatEvent)
    }
  }, [fetchActiveModel])

  useEffect(() => {
    scrollToBottom()
  }, [messages, isStreaming])

  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto'
      textareaRef.current.style.height = Math.min(textareaRef.current.scrollHeight, 200) + 'px'
    }
  }, [inputMessage])

  const handleSendMessage = () => {
    if (!inputMessage.trim() || !activeModel || sending || isStreaming) return

    const userMsg = inputMessage.trim()
    console.log('[DEBUG] 发送消息:', { 
      modelId: activeModel.id, 
      sessionId: activeSession?.id, 
      message: userMsg 
    })
    
    setInputMessage('')
    setSending(true)

    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto'
    }

    // 添加用户消息到列表
    const userMsgObj = {
      id: Date.now(),
      role: 'user',
      content: userMsg,
      created_at: new Date().toISOString()
    }
    setMessages(prev => [...prev, userMsgObj])

    // 使用 WebSocket 发送
    if (wsConnected) {
      try {
        wsService.sendMessage(activeModel.id, userMsg, activeSession?.id)
      } catch (err) {
        console.error('WebSocket 发送失败，使用 HTTP 备用:', err)
        sendViaHTTP(userMsg, userMsgObj)
      }
    } else {
      sendViaHTTP(userMsg, userMsgObj)
    }
  }

  const sendViaHTTP = async (userMsg, userMsgObj) => {
    try {
      const data = await chatAPI.send(activeModel.id, userMsg, activeSession?.id)

      if (data.session_id && !activeSession) {
        const newSession = { id: data.session_id, model_id: activeModel.id }
        setActiveSession(newSession)
      }

      setMessages(prev => [
        ...prev.filter(m => m.id !== userMsgObj.id),
        userMsgObj,
        {
          id: Date.now() + 1,
          role: 'assistant',
          content: data.ai_response,
          created_at: new Date().toISOString()
        }
      ])

      window.dispatchEvent(new CustomEvent('refreshSessions', { detail: { skipFetch: true } }))
    } catch (err) {
      console.error('发送消息失败:', err)
      setMessages(prev => prev.filter(m => m.id !== userMsgObj.id))
      setInputMessage(userMsg)
      message.error(err.message || '发送失败，请检查网络')
    } finally {
      setSending(false)
    }
  }

  const handleNewChat = (session) => {
    setActiveSession(session)
    setMessages([])
    setIsStreaming(false)
    streamingMessageRef.current = null
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !isComposing) {
      e.preventDefault()
      handleSendMessage()
    }
  }

  const handleCompositionStart = () => {
    setIsComposing(true)
  }

  const handleCompositionEnd = () => {
    setIsComposing(false)
  }

  const suggestionCards = [
    { icon: <BulbOutlined />, text: '帮我分析一下存储使用情况' },
    { icon: <ReadOutlined />, text: '生成一份系统健康报告' },
    { icon: <ToolOutlined />, text: '如何优化系统性能？' },
    { icon: <FileTextOutlined />, text: '文件管理最佳实践' },
  ]

  if (!activeModel) {
    return (
      <div className="chat-no-model">
        <div className="no-model-icon">⚙️</div>
        <h2>暂无可用模型</h2>
        <p>请先在模型配置中添加并激活一个 AI 模型</p>
      </div>
    )
  }

  return (
    <div className="chat-container">
      <div className="messages-container">
        {messages.length === 0 ? (
          <div className="welcome-screen">
            <img src={logo} alt="NAS AI" className="welcome-logo" />
            <h1>NAS AI</h1>
            <p className="welcome-subtitle">智能存储管理系统</p>
            <p className="welcome-text">当前模型：<strong>{activeModel.name}</strong></p>
            <div className="connection-status-wrapper">
              <ConnectionStatus />
            </div>
            <div className="suggestion-cards">
              {suggestionCards.map((card, index) => (
                <div
                  key={index}
                  className="suggestion-card"
                  onClick={() => setInputMessage(card.text)}
                >
                  <span className="suggestion-icon">{card.icon}</span>
                  <p>{card.text}</p>
                </div>
              ))}
            </div>
          </div>
        ) : (
          <div className="messages-list">
            {messages.map((msg) => (
              <div key={msg.id} className={`message ${msg.role}`}>
                <div className="message-avatar">
                  {msg.role === 'user' ? (
                    userAvatar ? (
                      <img src={userAvatar} alt="User" className="user-avatar-img" />
                    ) : (
                      <div className="user-avatar-icon">{userAvatar?.charAt(0).toUpperCase() || 'U'}</div>
                    )
                  ) : msg.role === 'tool_call' ? (
                    <ToolOutlined />
                  ) : (
                    <RobotOutlined />
                  )}
                </div>
                <div className="message-content">
                  <div className="message-role">
                    {msg.role === 'user' ? '你' : msg.role === 'tool_call' ? '工具调用' : activeModel.name}
                  </div>
                  <div className="message-text">
                    {msg.role === 'tool_call' ? (
                      <ToolCallDisplay
                        toolName={msg.tool_name}
                        arguments={msg.arguments}
                        status={msg.status}
                        result={msg.result}
                        error={msg.error}
                        callId={msg.call_id}
                        onConfirm={handleUserConfirm}
                        onReject={handleUserReject}
                      />
                    ) : msg.role === 'assistant' && msg.content && typeof msg.content === 'string' && msg.content.startsWith('{') ? (
                      // 检查是否是旧格式的工具调用消息
                      (() => {
                        try {
                          const content = JSON.parse(msg.content);
                          if (content.type === 'tool_calls' && content.tool_calls) {
                            return (
                              <div className="tool-call-message">
                                <p><strong>工具调用：</strong></p>
                                {content.tool_calls.map((tool_call, index) => (
                                  <div key={index} className="tool-call-item">
                                    <p><strong>工具：</strong>{tool_call.function?.name || 'unknown'}</p>
                                    <p><strong>参数：</strong>{JSON.stringify(tool_call.function?.arguments || {})}</p>
                                  </div>
                                ))}
                              </div>
                            );
                          }
                        } catch (e) {
                          // 不是 JSON 格式，按普通消息处理
                        }
                        return <MarkdownRenderer content={msg.content} />;
                      })()
                    ) : msg.role === 'user' ? (
                      msg.content
                    ) : msg.isStreaming ? (
                      <>
                        <MarkdownRenderer content={msg.content || ''} />
                        <span className="cursor-blink">▋</span>
                      </>
                    ) : (
                      <MarkdownRenderer content={msg.content} />
                    )}
                  </div>
                  <div className="message-time">
                    {new Date(msg.created_at).toLocaleString('zh-CN')}
                  </div>
                </div>
              </div>
            ))}
            <div ref={messagesEndRef} />
          </div>
        )}
      </div>

      <div className="input-area">
        <div className="input-header">
          <Dropdown
            menu={{
              items: [
                {
                  key: 'new-chat',
                  icon: <EditOutlined />,
                  label: '新对话',
                  onClick: handleNewChat,
                },
              ],
            }}
            trigger={['hover']}
          >
            <Button className="new-chat-dropdown-btn">
              <EditOutlined /> 新对话
            </Button>
          </Dropdown>
          <ConnectionStatus />
        </div>

        <div className="input-wrapper">
          <textarea
            ref={textareaRef}
            value={inputMessage}
            onChange={e => setInputMessage(e.target.value)}
            onKeyDown={handleKeyDown}
            onCompositionStart={handleCompositionStart}
            onCompositionEnd={handleCompositionEnd}
            placeholder="给 NAS AI 发送消息..."
            disabled={sending || isStreaming}
            rows={1}
          />
          <Button
            type="primary"
            className="send-btn"
            icon={<SendOutlined />}
            onClick={handleSendMessage}
            disabled={sending || isStreaming || !inputMessage.trim()}
          />
        </div>
        <p className="input-hint">按 Enter 发送，Shift + Enter 换行</p>
      </div>
    </div>
  )
}

export default Chat
