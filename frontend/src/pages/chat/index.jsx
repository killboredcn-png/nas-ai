import { useState, useEffect, useRef } from 'react'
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
  
  // 流式响应状态
  const [isStreaming, setIsStreaming] = useState(false)
  
  const messagesEndRef = useRef(null)
  const textareaRef = useRef(null)
  const streamingMessageRef = useRef(null)
  const streamStartTimeRef = useRef(null)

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

      // 创建一个空的流式消息
      streamingMessageRef.current = {
        id: Date.now(),
        role: 'assistant',
        content: '',
        created_at: new Date().toISOString(),
        isStreaming: true
      }
      setMessages(prev => [...prev, streamingMessageRef.current])
    }

    const handleWsResponseChunk = (data) => {
      // 累积流式内容并更新消息
      if (streamingMessageRef.current) {
        streamingMessageRef.current.content += data.content
        
        // 触发重新渲染
        setMessages(prev => {
          const newMessages = [...prev]
          const idx = newMessages.findIndex(m => m.id === streamingMessageRef.current?.id)
          if (idx !== -1) {
            newMessages[idx] = { ...streamingMessageRef.current }
          }
          return newMessages
        })
      }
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
        console.log('[WebSocket] 更新后的消息数量:', newMessages.length)
        return newMessages
      })

      streamingMessageRef.current = null

      // 刷新 Dashboard 的会话列表
      window.dispatchEvent(new CustomEvent('refreshSessions', { detail: { skipFetch: true } }))
    }

    const handleWsToolCall = (data) => {
      console.log('[WebSocket] 工具调用:', data)
      handleToolCall(data)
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
    wsService.on('error', handleWsError)
    wsService.on('disconnected', handleWsDisconnected)

    return () => {
      wsService.off('response:start', handleWsResponseStart)
      wsService.off('response:chunk', handleWsResponseChunk)
      wsService.off('response:complete', handleWsResponseComplete)
      wsService.off('tool:call', handleWsToolCall)
      wsService.off('error', handleWsError)
      wsService.off('disconnected', handleWsDisconnected)
    }
  }, [])

  useEffect(() => {
    fetchActiveModel()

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
  }, [])

  useEffect(() => {
    scrollToBottom()
  }, [messages, isStreaming])

  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto'
      textareaRef.current.style.height = Math.min(textareaRef.current.scrollHeight, 200) + 'px'
    }
  }, [inputMessage])

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  const fetchActiveModel = async () => {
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
  }

  const fetchMessages = async (modelId) => {
    if (!modelId) return
    try {
      const data = await chatAPI.getMessages(modelId)
      setMessages(data.messages || [])
    } catch (err) {
      console.error('获取消息历史失败:', err)
    }
  }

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

  const handleToolCall = async (data) => {
    const { call_id, tool_name, arguments: args, session_id } = data
    
    try {
      // 执行工具
      const result = await toolsAPI.execute(tool_name, args)
      
      // 发送工具执行结果回服务器
      wsService.sendToolResult(call_id, tool_name, result.result, session_id)
      
      message.success(`工具 ${tool_name} 执行完成`)
    } catch (err) {
      console.error('工具执行失败:', err)
      message.error(`工具执行失败：${err.message}`)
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
                    <UserOutlined />
                  ) : (
                    <RobotOutlined />
                  )}
                </div>
                <div className="message-content">
                  <div className="message-role">
                    {msg.role === 'user' ? '你' : activeModel.name}
                  </div>
                  <div className="message-text">
                    {msg.role === 'user' ? (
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
