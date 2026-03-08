import { useState, useEffect, useRef, useCallback } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { Button, message } from 'antd'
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
import { modelsAPI, chatAPI } from '../../api'
import { wsService } from '../../utils/websocket'
import ConnectionStatus from '../../components/ConnectionStatus'

function Chat() {
  const location = useLocation()
  const navigate = useNavigate()
  const [activeModel, setActiveModel] = useState(null)
  const [activeSession, setActiveSession] = useState(null)
  const [messages, setMessages] = useState([])
  const messagesRef = useRef([])  // 保存最新的消息列表引用
  const activeSessionRef = useRef(null)  // 保存 activeSession 的最新值，避免闭包问题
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
  const activeModelRef = useRef(null)  // 保存 activeModel 的最新值，避免闭包问题

  // 同步更新 activeModelRef
  useEffect(() => {
    activeModelRef.current = activeModel
  }, [activeModel])

  // 同步更新 messagesRef
  useEffect(() => {
    messagesRef.current = messages
  }, [messages])

  useEffect(() => {
    activeSessionRef.current = activeSession
  }, [activeSession])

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
    const handleWsMessageSaved = (data) => {
      console.log('[WebSocket] 消息已保存:', data)
      // 如果后端返回了 session_id 且当前没有 activeSession，更新它
      // 使用 activeSessionRef 来避免闭包问题
      if (data.session_id) {
        const currentSessionId = activeSessionRef.current?.id
        if (!currentSessionId) {
          console.log('[WebSocket] 检测到新会话 ID，更新 activeSession:', data.session_id)
          const newSession = { id: data.session_id, model_id: activeModelRef.current?.id }
          setActiveSession(newSession)
          // 通知 Dashboard 同步 activeSession 状态，确保历史会话列表高亮正确
          window.dispatchEvent(new CustomEvent('switchChatModel', {
            detail: {
              model: activeModelRef.current,
              session: newSession,
              messages: messagesRef.current
            }
          }))
        } else if (currentSessionId !== data.session_id) {
          // 如果 session_id 发生变化，也更新（切换会话的情况）
          console.log('[WebSocket] 检测到会话切换，更新 activeSession:', data.session_id)
          const newSession = { id: data.session_id, model_id: activeModelRef.current?.id }
          setActiveSession(newSession)
          // 通知 Dashboard 同步 activeSession 状态
          window.dispatchEvent(new CustomEvent('switchChatModel', {
            detail: {
              model: activeModelRef.current,
              session: newSession,
              messages: messagesRef.current
            }
          }))
        }
      }
    }

    const handleWsResponseStart = (data) => {
      console.log('[WebSocket] 响应开始:', data)
      setIsStreaming(true)
      streamStartTimeRef.current = Date.now()

      // 如果是二次响应（工具调用后的继续响应），不创建新消息
      if (data.is_continuation) {
        console.log('[WebSocket] 二次响应，复用当前流式消息')
        return
      }

      // 创建流式消息
      streamingMessageRef.current = {
        id: Date.now(),
        role: 'assistant',
        content: '',
        created_at: new Date().toISOString(),
        isStreaming: true
      }
      // 暂不添加到消息列表，等待收到 content 后再添加
      console.log('[WebSocket] 创建流式消息（暂不添加）')
    }

    const handleWsResponseChunk = (data) => {
      // 确保有流式消息
      if (!streamingMessageRef.current) {
        // 创建新的流式消息（可能是调用后的 content）
        streamingMessageRef.current = {
          id: Date.now(),
          role: 'assistant',
          content: '',
          created_at: new Date().toISOString(),
          isStreaming: true
        }
        // 立即添加到消息列表
        setMessages(prev => [...prev, streamingMessageRef.current])
        console.log('[WebSocket] 创建新的流式消息（可能是工具调用后的 content）')
      } else {
        // 第一次响应的第一个 chunk，添加到消息列表
        if (streamingMessageRef.current.content === '') {
          setMessages(prev => [...prev, streamingMessageRef.current])
          console.log('[WebSocket] 第一次响应，添加流式消息到列表')
        }
      }
      
      // 累积流式内容并更新消息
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

    const handleWsResponseComplete = (data) => {
      console.log('[WebSocket] 响应完成:', data)
      console.log('[WebSocket] streamingMessageRef:', streamingMessageRef.current)
      
      setIsStreaming(false)
      setSending(false)

      const elapsed = Date.now() - streamStartTimeRef.current
      console.log(`[WebSocket] 流式传输完成，耗时：${elapsed}ms, 块数：${data.chunk_count}`)

      // 清空流式消息引用，为下一次响应做准备
      streamingMessageRef.current = null

      // 使用函数式更新，不依赖外部变量
      setMessages(prev => {
        console.log('[WebSocket] 更新前的消息数量:', prev.length)
        const newMessages = prev.map(msg => {
          // 检查是否是当前的流式消息
          if (msg.isStreaming === true && msg.role === 'assistant') {
            console.log('[WebSocket] 找到流式消息 ID:', msg.id, '更新为 isStreaming=false')
            return {
              ...msg,
              content: data.content || msg.content,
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
            content: data.content || streamingMessageRef.current.content,
            isStreaming: false,
            message_id: data.message_id
          })
        }
        
        console.log('[WebSocket] 更新后的消息数量:', newMessages.length)
        return newMessages
      })

      // 不清空 streamingMessageRef，以便 handleWsResponseChunk 检查
      // streamingMessageRef.current = null

      // 刷新 Dashboard 的会话列表
      window.dispatchEvent(new CustomEvent('refreshSessions', { detail: { skipFetch: true } }))
    }

    const handleWsToolCall = (data) => {
      console.log('[WebSocket] 工具调用:', data)
      console.log('[WebSocket] 工具调用详情:', {
        call_id: data.call_id,
        tool_name: data.tool_name,
        arguments: data.arguments,
        session_id: data.session_id
      })
      
      const { call_id, tool_name, arguments: args, session_id } = data
      
      // 检查工具名称是否为 unknown，如果是则跳过
      if (tool_name === 'unknown') {
        console.log('[WebSocket] 跳过未知工具调用:', tool_name)
        return
      }
      
      // 确保 call_id 存在，如果不存在则生成一个临时 ID
      const effectiveCallId = call_id || `temp-${Date.now()}`
      
      // 使用最新的 messagesRef 检查是否已经存在相同 call_id 的工具调用消息
      const existingToolCallIndex = messagesRef.current.findIndex(msg => msg.call_id === effectiveCallId)
      if (existingToolCallIndex !== -1) {
        console.log('[WebSocket] 工具调用已存在，跳过重复添加:', effectiveCallId)
        return
      }
      
      // 添加工具调用到待处理列表
      const toolCall = {
        call_id: effectiveCallId,
        tool_name,
        arguments: args,
        session_id,
        status: 'calling',
        result: null,
        error: null
      }
      
      toolCallsRef.current[effectiveCallId] = toolCall
      
      // 关键：结束当前的流式消息（调用前的 content）
      if (streamingMessageRef.current && streamingMessageRef.current.content) {
        console.log('[WebSocket] 检测到工具调用，结束当前流式消息（调用前的 content）')
        
        // 1. 立即更新 streamingMessageRef 的状态
        const preToolMessage = {
          ...streamingMessageRef.current,
          isStreaming: false
        }
        streamingMessageRef.current = null  // 清空引用，让 handleWsResponseChunk 创建新的
        
        // 2. 更新消息列表
        setMessages(prev => {
          const newMessages = [...prev]
          const streamingIndex = newMessages.findIndex(m => m.id === preToolMessage.id)
          if (streamingIndex !== -1) {
            newMessages[streamingIndex] = preToolMessage
          }
          return newMessages
        })
        
        console.log('[WebSocket] 已清空 streamingMessageRef，等待创建新的流式消息')
      }
      
      // 添加工具调用消息到聊天列表
      const toolCallMsg = {
        id: `tool-${effectiveCallId}`,
        role: 'tool_call',
        call_id: effectiveCallId,
        tool_name,
        arguments: args,
        status: 'calling',
        created_at: new Date().toISOString()
      }
      setMessages(prev => {
        // 添加到流式消息之后（或末尾）
        const newMessages = [...prev]
        const streamingIndex = newMessages.findIndex(m => m.isStreaming)
        if (streamingIndex !== -1) {
          // 插入到流式消息之后
          newMessages.splice(streamingIndex + 1, 0, toolCallMsg)
          console.log('[WebSocket] 工具调用消息已添加到流式消息之后:', effectiveCallId)
        } else {
          // 否则添加到末尾
          newMessages.push(toolCallMsg)
          console.log('[WebSocket] 工具调用消息已添加到末尾:', effectiveCallId)
        }
        return newMessages
      })
      
      // 对于 user_confirm 和 ask_user 工具，需要等待用户交互
      if (tool_name === 'user_confirm') {
        console.log('[WebSocket] user_confirm 工具，等待用户确认')
        // 不立即发送结果，等待用户点击按钮
      } else if (tool_name === 'ask_user') {
        console.log('[WebSocket] ask_user 工具，等待用户回答')
        // 不立即发送结果，等待用户输入或选择
      } else {
        // 其他工具将由后端自动执行，等待后端返回结果
        console.log('[WebSocket] 等待后端自动执行工具:', tool_name)
      }
    }

    const handleWsToolExecuted = (data) => {
      console.log('[WebSocket] 工具执行结果:', data)
      
      const { call_id, tool_name, result, success, session_id } = data
      
      // 1. 更新工具调用状态（使用 call_id 精确匹配）
      if (toolCallsRef.current[call_id]) {
        console.log('[WebSocket] 找到工具调用引用，更新状态:', call_id)
        toolCallsRef.current[call_id] = {
          ...toolCallsRef.current[call_id],
          status: success ? 'completed' : 'failed',
          result: success ? result : null,
          error: success ? null : (result?.error || '执行失败')
        }
      } else {
        console.warn('[WebSocket] 未找到工具调用引用:', call_id)
        // 尝试通过 tool_name 和 session_id 匹配（兼容性处理）
        const fallbackCallId = Object.keys(toolCallsRef.current).find(
          id => toolCallsRef.current[id].tool_name === tool_name && 
                toolCallsRef.current[id].session_id === session_id &&
                toolCallsRef.current[id].status === 'calling'
        )
        if (fallbackCallId) {
          console.log('[WebSocket] 通过 fallback 匹配到 call_id:', fallbackCallId)
          toolCallsRef.current[fallbackCallId] = {
            ...toolCallsRef.current[fallbackCallId],
            status: success ? 'completed' : 'failed',
            result: success ? result : null,
            error: success ? null : (result?.error || '执行失败')
          }
        }
      }
      
      // 2. 查找并更新工具调用消息（使用 call_id 精确匹配）
      setMessages(prev => {
        const newMessages = [...prev]
        const toolCallMsgIndex = newMessages.findIndex(msg => msg.call_id === call_id)
        
        if (toolCallMsgIndex !== -1) {
          // 更新工具调用状态和结果
          newMessages[toolCallMsgIndex] = {
            ...newMessages[toolCallMsgIndex],
            status: success ? 'completed' : 'failed',
            result: success ? result : null,
            error: success ? null : (result?.error || '执行失败')
          }
          console.log('[WebSocket] 工具调用消息已更新:', call_id, '状态:', success ? 'completed' : 'failed')
        } else {
          console.warn('[WebSocket] 未找到工具调用消息:', call_id)
          // 尝试通过 tool_name 和 session_id 匹配（兼容性处理）
          const fallbackIndex = newMessages.findIndex(msg => 
            msg.role === 'tool_call' && 
            msg.tool_name === tool_name &&
            msg.status === 'calling'
          )
          if (fallbackIndex !== -1) {
            console.log('[WebSocket] 通过 fallback 匹配到消息索引:', fallbackIndex)
            newMessages[fallbackIndex] = {
              ...newMessages[fallbackIndex],
              status: success ? 'completed' : 'failed',
              result: success ? result : null,
              error: success ? null : (result?.error || '执行失败')
            }
          }
        }
        return newMessages
      })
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

    wsService.on('message:saved', handleWsMessageSaved)
    wsService.on('response:start', handleWsResponseStart)
    wsService.on('response:chunk', handleWsResponseChunk)
    wsService.on('response:complete', handleWsResponseComplete)
    wsService.on('tool:call', handleWsToolCall)
    wsService.on('tool:executed', handleWsToolExecuted)
    wsService.on('error', handleWsError)
    wsService.on('disconnected', handleWsDisconnected)

    return () => {
      wsService.off('message:saved', handleWsMessageSaved)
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
        const messagesData = await chatAPI.getMessages(active.id)
        const messages = messagesData.messages || []
        setMessages(messages)

        // 如果有消息，获取对应的会话并通知 Dashboard 更新 activeSession
        if (messages.length > 0 && messages[0].session_id) {
          // 查找会话列表中对应该会话的项
          const sessionId = messages[0].session_id
          setActiveSession({ id: sessionId, model_id: active.id })
          // 通知 Dashboard 同步 activeSession 状态
          window.dispatchEvent(new CustomEvent('switchChatModel', {
            detail: {
              model: active,
              session: { id: sessionId, model_id: active.id },
              messages: messages
            }
          }))
        }
      }
    } catch (err) {
      console.error('获取模型列表失败:', err)
    }
  }, [])

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  // 从路由 state 恢复新会话（解决 Dashboard 新对话后 navigate 先于 Chat 挂载导致漏收 newChat 的问题）
  useEffect(() => {
    const state = location.state
    if (state?.newSession) {
      console.log('[Chat] 从路由 state 恢复新会话:', state.newSession?.id)
      setActiveSession(state.newSession)
      setMessages([])
      toolCallsRef.current = {}
      // 清除 state 避免刷新或返回时重复应用
      navigate(location.pathname, { replace: true, state: {} })
    }
  }, [location.pathname, location.state, navigate])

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
      // 清空待处理的工具调用，避免会话切换后工具结果发送到错误的会话
      if (Object.keys(toolCallsRef.current).length > 0) {
        console.log('[Chat] 切换会话，清空待处理工具调用:', Object.keys(toolCallsRef.current).length)
        toolCallsRef.current = {}
      }
    }

    const handleNewChatEvent = (event) => {
      const { session } = event.detail || {}
      console.log('[Chat] 收到 newChat 事件:', { session, sessionId: session?.id })
      // 从 Dashboard 来的新会话事件，直接执行，不检查当前会话是否有内容
      setActiveSession(session || null)
      setMessages([])
      setIsStreaming(false)
      streamingMessageRef.current = null
      toolCallsRef.current = {}
    }

    window.addEventListener('switchChatModel', handleSwitchModel)
    window.addEventListener('newChat', handleNewChatEvent)

    return () => {
      window.removeEventListener('switchChatModel', handleSwitchModel)
      window.removeEventListener('newChat', handleNewChatEvent)
    }
  }, [fetchActiveModel])

  // 当路由变化到聊天页面时，重新获取模型和会话信息，确保历史会话列表同步
  useEffect(() => {
    // 只在已经有活跃会话时跳过，避免重复获取
    if (activeSession) {
      console.log('[Chat] 已有活跃会话，跳过重新获取')
      return
    }
    console.log('[Chat] 路由变化，重新获取模型和会话信息')
    fetchActiveModel()
  }, [location.pathname])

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

    // 使用 WebSocket 发送（优先用 ref 避免闭包拿到旧 session_id 导致会话错乱）
    const sessionIdToSend = activeSessionRef.current?.id ?? activeSession?.id
    try {
      wsService.sendMessage(activeModel.id, userMsg, sessionIdToSend)
    } catch (err) {
      console.error('WebSocket 发送失败:', err)
      setSending(false)
      setMessages(prev => prev.filter(m => m.id !== userMsgObj.id))
      setInputMessage(userMsg)
      message.error('发送失败，请检查网络连接')
    }
  }

  const handleUserConfirm = (callId, approved) => {
    console.log('[Chat] 用户确认结果:', { callId, approved, currentSessionId: activeSession?.id })
    
    const toolCall = toolCallsRef.current[callId]
    if (!toolCall) {
      console.error('[Chat] 未找到工具调用:', callId)
      return
    }
    
    const result = {
      approved,
      response: approved ? '同意' : '拒绝',
      message: toolCall.arguments?.message
    }
    
    // 更新工具调用状态
    toolCallsRef.current[callId] = {
      ...toolCall,
      status: 'completed',
      result,
      error: null
    }
    
    // 更新消息列表中的工具调用状态
    setMessages(prev => {
      const newMessages = [...prev]
      const toolCallMsgIndex = newMessages.findIndex(msg => msg.call_id === callId)
      if (toolCallMsgIndex !== -1) {
        newMessages[toolCallMsgIndex] = {
          ...newMessages[toolCallMsgIndex],
          status: 'completed',
          result,
          error: null
        }
      }
      return newMessages
    })
    
    // 通过 WebSocket 发送用户确认结果给后端（优先用 ref 保证会话隔离）
    try {
      wsService.sendToolResult(callId, 'user_confirm', result, activeSessionRef.current?.id ?? toolCall.session_id, true)
      console.log('[Chat] 已发送用户确认结果给后端，使用会话 ID:', activeSessionRef.current?.id ?? toolCall.session_id)
    } catch (err) {
      console.error('[Chat] 发送确认结果失败:', err)
      message.error('发送确认结果失败')
    }
  }

  const handleUserAnswer = (callId, answer) => {
    console.log('[Chat] 用户回答结果:', { callId, answer })
    
    const toolCall = toolCallsRef.current[callId]
    if (!toolCall) {
      console.error('[Chat] 未找到工具调用:', callId)
      return
    }
    
    const result = {
      answer,
      response: answer,
      question: toolCall.arguments?.question,
      options: toolCall.arguments?.options
    }
    
    // 更新工具调用状态
    toolCallsRef.current[callId] = {
      ...toolCall,
      status: 'completed',
      result,
      error: null
    }
    
    // 更新消息列表中的工具调用状态
    setMessages(prev => {
      const newMessages = [...prev]
      const toolCallMsgIndex = newMessages.findIndex(msg => msg.call_id === callId)
      if (toolCallMsgIndex !== -1) {
        newMessages[toolCallMsgIndex] = {
          ...newMessages[toolCallMsgIndex],
          status: 'completed',
          result,
          error: null
        }
      }
      return newMessages
    })
    
    // 通过 WebSocket 发送用户回答结果给后端（优先用 ref 保证会话隔离）
    try {
      wsService.sendToolResult(callId, 'ask_user', result, activeSessionRef.current?.id ?? toolCall.session_id, true)
      console.log('[Chat] 已发送用户回答结果给后端，使用会话 ID:', activeSessionRef.current?.id ?? toolCall.session_id)
    } catch (err) {
      console.error('[Chat] 发送回答结果失败:', err)
      message.error('发送回答结果失败')
    }
  }

  const handleNewChat = (session) => {
    console.log('[Chat] 创建新会话:', session)
    setActiveSession(session || null)
    setMessages([])
    setIsStreaming(false)
    streamingMessageRef.current = null
    // 清空待处理的工具调用
    toolCallsRef.current = {}
  }

  // 处理点击"新对话"按钮，检查当前会话是否有内容
  const handleNewChatButtonClick = () => {
    // 如果当前会话没有内容，不执行任何操作，避免创建多余的空会话
    // 判断条件：已经有活跃会话 且 消息列表为空，说明刚创建的新会话还没有内容
    if (activeSession && messages.length === 0) {
      console.log('[Chat] 当前会话无内容，跳过新会话操作')
      message.info('当前会话暂无内容，请先发送消息或点击"新对话"按钮前的对话')
      return
    }
    handleNewChat(null)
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
                        onConfirm={msg.tool_name === 'user_confirm' && msg.status === 'calling' 
                          ? (approved) => handleUserConfirm(msg.call_id, approved)
                          : undefined
                        }
                        onAnswer={msg.tool_name === 'ask_user' && msg.status === 'calling'
                          ? (answer) => handleUserAnswer(msg.call_id, answer)
                          : undefined
                        }
                      />
                    ) : msg.role === 'assistant' && msg.content && typeof msg.content === 'string' && msg.content.startsWith('{') ? (
                      // 检查是否是结构化存储的工具调用消息
                      (() => {
                        try {
                          const content = JSON.parse(msg.content);
                          if (content.type === 'tool_call') {
                            return (
                              <ToolCallDisplay
                                toolName={content.tool_name}
                                arguments={content.arguments}
                                status={content.success ? 'completed' : 'failed'}
                                result={content.result}
                                error={content.error}
                              />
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
          <Button
            className="new-chat-btn"
            icon={<EditOutlined />}
            onClick={handleNewChatButtonClick}
          >
            新对话
          </Button>
          <ConnectionStatus />
        </div>

        <div className="input-wrapper" onClick={() => textareaRef.current?.focus()}>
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
