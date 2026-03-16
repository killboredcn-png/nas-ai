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
} from '@ant-design/icons'
import logo from '../../assets/logo.png'
import './Chat.css'
import MarkdownRenderer from '../../components/MarkdownRenderer'
import AssistantMessageContent from '../../components/AssistantMessageContent'
import { modelsAPI, chatAPI } from '../../api'
import { wsService } from '../../utils/websocket'
import ConnectionStatus from '../../components/ConnectionStatus'
import { formatToolResultForDisplay, sanitizeToolDisplayText } from '../../utils/toolDisplay'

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
  // 等待响应状态（用户发送后，AI 回复前）
  const [waitingForResponse, setWaitingForResponse] = useState(false)
  // 工具调用后等待 AI 继续回复
  const [waitingForAiAfterTool, setWaitingForAiAfterTool] = useState(false)
  // 是否正在等待内容（发送后为 true，收到任意实质内容后为 false，用于 loading）
  const [waitingForContent, setWaitingForContent] = useState(false)

  const messagesEndRef = useRef(null)
  const textareaRef = useRef(null)
  const streamingMessageRef = useRef(null)
  const streamStartTimeRef = useRef(null)
  const toolCallsRef = useRef({})  // 存储工具调用信息
  const activeModelRef = useRef(null)  // 保存 activeModel 的最新值，避免闭包问题
  const sessionReceivedRef = useRef(false)  // 是否已从 Dashboard 收到会话，避免 fetchActiveModel 覆盖用户选择的模型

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
      } catch (err) {
        console.error('WebSocket 连接失败:', err)
        message.warning('实时连接失败，请刷新页面重试')
      }
    }

    initWebSocket()

    // 注册事件监听
    const handleWsMessageSaved = (data) => {
      // 如果后端返回了 session_id 且当前没有 activeSession，更新它
      // 使用 activeSessionRef 来避免闭包问题
      if (data.session_id) {
        const currentSessionId = activeSessionRef.current?.id
        if (!currentSessionId) {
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
      setIsStreaming(true)
      streamStartTimeRef.current = Date.now()

      // 如果是二次响应（工具调用后的继续响应），不创建新消息
      if (data.is_continuation) {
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
    }

    const handleWsResponseChunk = (data) => {
      if (!streamingMessageRef.current) {
        streamingMessageRef.current = {
          id: Date.now(),
          role: 'assistant',
          content: '',
          parts: [],
          created_at: new Date().toISOString(),
          isStreaming: true
        }
      }
      if (streamingMessageRef.current.content === '' && !streamingMessageRef.current.parts?.length) {
        const hasContent = !!(data.content?.trim())
        setWaitingForResponse(false)
        setWaitingForAiAfterTool(false)
        if (hasContent) {
          setWaitingForContent(false)
          setMessages(prev => {
            const hasStreaming = prev.some(m => m.id === streamingMessageRef.current?.id)
            if (hasStreaming) return prev
            const hasPlaceholder = prev.some(m => m.id === 'loading-placeholder')
            return hasPlaceholder
              ? prev.map(m => m.id === 'loading-placeholder' ? { ...streamingMessageRef.current } : m)
              : [...prev, streamingMessageRef.current]
          })
        }
      }

      const ref = streamingMessageRef.current
      const hasMeaningfulContent = !!(data.content?.trim())
      if (data.content) {
        if (hasMeaningfulContent) {
          setWaitingForContent(false)
          setWaitingForAiAfterTool(false)
        }
      }
      if (ref.parts?.length) {
        const last = ref.parts[ref.parts.length - 1]
        if (last.k === 'text') {
          last.c = (last.c || '') + data.content
        } else {
          ref.parts.push({ k: 'text', c: data.content })
        }
      } else {
        ref.content = (ref.content || '') + data.content
      }

      setMessages(prev => {
        const newMessages = [...prev]
        const idx = newMessages.findIndex(m => m.id === ref?.id)
        if (idx !== -1) newMessages[idx] = { ...ref }
        return newMessages
      })
    }

    const handleWsResponseComplete = (data) => {
      const ref = streamingMessageRef.current
      const hasToolParts = ref?.parts?.length > 0
      const hasTextContent = !!(data.content?.trim())
      const isToolFlowMidway = hasToolParts && !hasTextContent
      const contentFromComplete = data.content?.trim() || ''

      if (isToolFlowMidway) {
        setIsStreaming(false)
        setSending(false)
        setWaitingForResponse(false)
      } else {
        setIsStreaming(false)
        setSending(false)
        setWaitingForResponse(false)
        setWaitingForAiAfterTool(false)
      }

      streamingMessageRef.current = null

      setMessages(prev => {
        const hasStreamingMsg = prev.some(m => m.isStreaming === true && m.role === 'assistant')
        const hasPlaceholder = prev.some(m => m.id === 'loading-placeholder')
        const contentFromMsg = data.content || ''

        return prev
          .map(msg => {
            if (msg.isStreaming === true && msg.role === 'assistant') {
              let finalContent
              if (msg.parts?.length) {
                const parts = [...msg.parts]
                if (data.content?.includes('系统：当前工具调用轮数超出')) {
                  parts.push({ k: 'text', c: '\n\n系统：当前工具调用轮数超出' })
                }
                finalContent = JSON.stringify({ t: 'a', p: parts })
              } else {
                finalContent = data.content || msg.content || ''
              }
              const hasContent = !!(finalContent?.trim())
              if (!hasContent) return null // 空内容流式消息完成时移除，避免渲染空消息
              return {
                ...msg,
                content: finalContent,
                parts: undefined,
                isStreaming: false,
                message_id: data.message_id
              }
            }
            if (hasPlaceholder && !hasStreamingMsg && msg.id === 'loading-placeholder') {
              const hasContent = !!(contentFromMsg?.trim())
              if (!hasContent) return null // 标记移除，避免渲染空消息
              return {
                ...msg,
                content: contentFromMsg,
                loading: false,
                isStreaming: false,
                message_id: data.message_id
              }
            }
            return msg
          })
          .filter(Boolean)
      })
      if (contentFromComplete) setWaitingForContent(false)

      window.dispatchEvent(new CustomEvent('refreshSessions', { detail: { skipFetch: true } }))
    }

        const handleWsToolCall = (data) => {
      const { call_id, tool_name, arguments: args, session_id } = data

      if (tool_name === 'unknown') return

      const effectiveCallId = call_id || `temp-${Date.now()}`
      const existingToolCallIndex = messagesRef.current.findIndex(msg =>
        msg.parts?.some(p => (p.k === 'tool' || p.k === 'text') && p.call_id === effectiveCallId)
      )
      if (existingToolCallIndex !== -1) return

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
      setWaitingForAiAfterTool(true)
      setWaitingForResponse(false)
      setWaitingForContent(false)

      const callingMarkdown = '> 执行中...\n\n'

      if (!streamingMessageRef.current) {
        streamingMessageRef.current = {
          id: Date.now(),
          role: 'assistant',
          content: '',
          parts: [],
          created_at: new Date().toISOString(),
          isStreaming: true
        }
        setMessages(prev => {
          const hasPlaceholder = prev.some(m => m.id === 'loading-placeholder')
          return hasPlaceholder
            ? prev.map(m => m.id === 'loading-placeholder' ? { ...streamingMessageRef.current } : m)
            : [...prev, streamingMessageRef.current]
        })
      }
      const ref = streamingMessageRef.current
      if (!ref.parts) ref.parts = []
      if (ref.content) {
        ref.parts.push({ k: 'text', c: ref.content })
        ref.content = ''
      }
      const toolPart = {
        k: 'text',
        c: callingMarkdown,
        call_id: effectiveCallId
      }
      ref.parts.push(toolPart)
      setMessages(prev => {
        const newMessages = [...prev]
        const idx = newMessages.findIndex(m => m.id === ref.id)
        if (idx !== -1) {
          newMessages[idx] = { ...ref }
        } else {
          newMessages.push({ ...ref })
        }
        return newMessages
      })
    }

    const handleWsToolExecuted = (data) => {
      const { call_id, tool_name, result, success, session_id, summary, markdown } = data

      if (toolCallsRef.current[call_id]) {
        toolCallsRef.current[call_id] = {
          ...toolCallsRef.current[call_id],
          status: success ? 'completed' : 'failed',
          result: success ? result : null,
          error: success ? null : (result?.error || '执行失败')
        }
      } else {
        const fallbackCallId = Object.keys(toolCallsRef.current).find(
          id => toolCallsRef.current[id].tool_name === tool_name &&
                toolCallsRef.current[id].session_id === session_id &&
                toolCallsRef.current[id].status === 'calling'
        )
        if (fallbackCallId) {
          toolCallsRef.current[fallbackCallId] = {
            ...toolCallsRef.current[fallbackCallId],
            status: success ? 'completed' : 'failed',
            result: success ? result : null,
            error: success ? null : (result?.error || '执行失败')
          }
        }
      }

      let displayContent = markdown || (() => {
        const text = summary || formatToolResultForDisplay(tool_name, result, success)
        return `> ${String(text).replace(/\n/g, '\n> ')}\n\n`
      })()
      const innerText = displayContent.replace(/^>\s?/gm, '').replace(/\n+$/, '').trim()
      if (sanitizeToolDisplayText(innerText, tool_name) !== innerText) {
        displayContent = `> ${sanitizeToolDisplayText(innerText, tool_name)}\n\n`
      }

      const streamingRef = streamingMessageRef.current
      if (streamingRef?.parts) {
        const partIdx = streamingRef.parts.findIndex(p => p.call_id === call_id)
        if (partIdx >= 0) {
          streamingRef.parts[partIdx] = { k: 'text', c: displayContent }
        }
      }

      setMessages(prev => prev.map(msg => {
        const partIdx = msg.parts?.findIndex(p => p.call_id === call_id)
        if (partIdx === undefined || partIdx < 0) return msg
        const newParts = [...(msg.parts || [])]
        newParts[partIdx] = { k: 'text', c: displayContent }
        return { ...msg, parts: newParts, loading: false }
      }))

      setWaitingForAiAfterTool(true)
      setWaitingForContent(false)
    }

    const handleWsError = (data) => {
      console.error('[WebSocket] 错误:', data)
      message.error(data.message || '发生错误')
      setSending(false)
      setIsStreaming(false)
      setWaitingForResponse(false)
      setWaitingForAiAfterTool(false)
      setWaitingForContent(false)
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
      if (sessionReceivedRef.current) {
        sessionReceivedRef.current = false
        return
      }
      // 使用 GET /models/active 作为当前模型唯一来源，避免事件同步不稳定
      const { model: active } = await modelsAPI.getActive()
      if (!active) return
      setActiveModel(active)
      const messagesData = await chatAPI.getMessages(active.id)
      const messages = messagesData.messages || []
      setMessages(messages)
      if (messages.length > 0 && messages[0].session_id) {
        const sessionId = messages[0].session_id
        setActiveSession({ id: sessionId, model_id: active.id })
        window.dispatchEvent(new CustomEvent('switchChatModel', {
          detail: {
            model: active,
            session: { id: sessionId, model_id: active.id },
            messages: messages
          }
        }))
      }
    } catch (err) {
      console.error('获取模型失败:', err)
    }
  }, [])

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  // 从路由 state 恢复新会话（解决 Dashboard 新对话后 navigate 先于 Chat 挂载导致漏收 newChat 的问题）
  useEffect(() => {
    const state = location.state
    if (state?.newSession) {
      setActiveSession(state.newSession)
      if (state.newSessionModel) {
        sessionReceivedRef.current = true
        setActiveModel(state.newSessionModel)
      }
      setMessages([])
      toolCallsRef.current = {}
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

    const handleUserAvatarUpdated = (event) => {
      const { avatar_url } = event.detail || {}
      if (avatar_url) setUserAvatar(avatar_url)
    }
    window.addEventListener('userAvatarUpdated', handleUserAvatarUpdated)

    const handleSwitchModel = (event) => {
      const { model, session, messages: newMessages } = event.detail
      if (model && session) sessionReceivedRef.current = true
      setActiveModel(model)
      setActiveSession(session ? { ...session, source: session.source } : null)
      setMessages(newMessages ?? [])
      // 清空待处理的工具调用，避免会话切换后工具结果发送到错误的会话
      if (Object.keys(toolCallsRef.current).length > 0) {
        toolCallsRef.current = {}
      }
    }

    const handleNewChatEvent = async (event) => {
      const { session, model } = event.detail || {}
      if (model && session) sessionReceivedRef.current = true
      setActiveSession(session || null)
      if (model) {
        setActiveModel(model)
      } else if (session?.model_id) {
        try {
          const data = await modelsAPI.getAll()
          const found = data.models?.find(x => x.id === session.model_id)
          if (found) setActiveModel(found)
        } catch {}
      } else if (!session) {
        // 清空会话时，从 API 拉取当前激活模型
        try {
          const { model: active } = await modelsAPI.getActive()
          if (active) setActiveModel(active)
        } catch {}
      }
      setMessages([])
      setIsStreaming(false)
      streamingMessageRef.current = null
      toolCallsRef.current = {}
    }

    window.addEventListener('switchChatModel', handleSwitchModel)
    window.addEventListener('newChat', handleNewChatEvent)

    // 挂载时请求 Dashboard 恢复当前会话（解决从其他页面返回聊天时模型被 is_active 覆盖的问题）
    if (location.pathname.includes('/chat')) {
      window.dispatchEvent(new CustomEvent('chatNeedSession'))
    }

    window.addEventListener('switchChatModel', handleSwitchModel)
    window.addEventListener('newChat', handleNewChatEvent)
    window.addEventListener('userAvatarUpdated', handleUserAvatarUpdated)

    return () => {
      window.removeEventListener('switchChatModel', handleSwitchModel)
      window.removeEventListener('newChat', handleNewChatEvent)
      window.removeEventListener('userAvatarUpdated', handleUserAvatarUpdated)
    }
  }, [fetchActiveModel, location.pathname])

  // 当路由变化到聊天页面时，重新获取模型和会话信息，确保历史会话列表同步
  useEffect(() => {
    if (activeSession) {
      return
    }
    if (!location.pathname.includes('/chat')) return
    fetchActiveModel()
  }, [location.pathname, activeSession])

  useEffect(() => {
    scrollToBottom()
  }, [messages, isStreaming])

  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto'
      textareaRef.current.style.height = Math.min(textareaRef.current.scrollHeight, 200) + 'px'
    }
  }, [inputMessage])

  // 兜底：只要最后一条助手消息已经“稳定”（非流式中），就清除等待状态
  useEffect(() => {
    if (!messages || messages.length === 0) return
    const last = messages[messages.length - 1]
    if (last.role === 'assistant' && !last.isStreaming) {
      setWaitingForResponse(false)
      setWaitingForAiAfterTool(false)
      if (last.content?.trim() || last.parts?.length) setWaitingForContent(false)
    }
  }, [messages])

  // 兜底：清除已有内容消息的 loading 状态，避免工具消息等因事件乱序导致 loading 一直显示
  useEffect(() => {
    const needsFix = messages.some(msg =>
      msg.role === 'assistant' && msg.loading && !!(msg.content?.trim() || (msg.parts?.length > 0))
    )
    if (!needsFix) return
    setMessages(prev => prev.map(msg => {
      if (msg.role !== 'assistant' || !msg.loading) return msg
      const hasContent = !!(msg.content?.trim() || (msg.parts?.length > 0))
      return hasContent ? { ...msg, loading: false } : msg
    }))
  }, [messages])

  // 兜底：移除空助手消息并解除输入框禁用（工具+续写分两条消息时，可能产生空消息且状态卡住）
  // 注意：loading-placeholder 是发送后等待首包时的占位，不能当作“空消息”清理，否则会导致 loading 提前消失
  const emptyMsgCleanupRef = useRef(null)
  useEffect(() => {
    const emptyAssistant = messages.find(msg =>
      msg.role === 'assistant' &&
      msg.id !== 'loading-placeholder' &&
      !msg.content?.trim() &&
      (!msg.parts?.length || msg.parts.every(p => !p.c?.trim()))
    )
    if (!emptyAssistant) {
      if (emptyMsgCleanupRef.current) clearTimeout(emptyMsgCleanupRef.current)
      return
    }
    const inputDisabled = sending || waitingForAiAfterTool || isStreaming || waitingForResponse || waitingForContent
    if (!inputDisabled) return
    const emptyId = emptyAssistant.id
    // 延迟 1.5 秒再清理，给流式内容到达的时间，避免误删
    emptyMsgCleanupRef.current = setTimeout(() => {
      emptyMsgCleanupRef.current = null
      const removalRef = { current: false }
      setMessages(prev => {
        const target = prev.find(m => m.id === emptyId)
        if (!target) return prev
        const stillEmpty = !target.content?.trim() && (!target.parts?.length || target.parts.every(p => !p.c?.trim()))
        if (!stillEmpty) return prev
        removalRef.current = true
        return prev.filter(m => m.id !== emptyId)
      })
      queueMicrotask(() => {
        if (removalRef.current) {
          setSending(false)
          setIsStreaming(false)
          setWaitingForAiAfterTool(false)
          setWaitingForResponse(false)
          setWaitingForContent(false)
        }
      })
    }, 1500)
    return () => { if (emptyMsgCleanupRef.current) clearTimeout(emptyMsgCleanupRef.current) }
  }, [messages, sending, waitingForAiAfterTool, isStreaming, waitingForResponse, waitingForContent])

  const isChatToolSession = activeSession?.source === 'chat_tool'

  const handleSendMessage = () => {
    if (isChatToolSession) return
    if (!inputMessage.trim() || !activeModel || sending || isStreaming || waitingForResponse || waitingForAiAfterTool || waitingForContent) return

    const userMsg = inputMessage.trim()

    setInputMessage('')
    setSending(false)

    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto'
    }

    const userMsgObj = {
      id: Date.now(),
      role: 'user',
      content: userMsg,
      created_at: new Date().toISOString()
    }
    const loadingPlaceholder = {
      id: 'loading-placeholder',
      role: 'assistant',
      content: '',
      loading: true,
      created_at: new Date().toISOString()
    }
    setMessages(prev => [...prev, userMsgObj, loadingPlaceholder])
    setWaitingForResponse(true)
    setWaitingForContent(true)

    // 使用 WebSocket 发送（优先用 ref 避免闭包拿到旧 session_id/model_id 导致会话或模型错乱）
    const sessionIdToSend = activeSessionRef.current?.id ?? activeSession?.id
    const modelIdToSend = activeModelRef.current?.id ?? activeModel?.id
    if (!modelIdToSend) {
      message.error('请先选择模型')
      return
    }
    try {
      wsService.sendMessage(modelIdToSend, userMsg, sessionIdToSend)
    } catch (err) {
      console.error('WebSocket 发送失败:', err)
      setWaitingForResponse(false)
      setSending(false)
      setMessages(prev => prev.filter(m => m.id !== userMsgObj.id && m.id !== 'loading-placeholder'))
      setInputMessage(userMsg)
      message.error('发送失败，请检查网络连接')
    }
  }

  const handleNewChat = async (session) => {
    setActiveSession(session || null)
    setMessages([])
    setIsStreaming(false)
    setWaitingForResponse(false)
    setWaitingForContent(false)
    streamingMessageRef.current = null
    toolCallsRef.current = {}
    // 清空会话时，从 API 拉取当前激活模型，避免显示历史会话的模型
    if (!session) {
      try {
        const { model: active } = await modelsAPI.getActive()
        if (active) setActiveModel(active)
      } catch {}
    }
  }

  // 处理点击"新对话"按钮，检查当前会话是否有内容
  const handleNewChatButtonClick = () => {
    // 如果当前会话没有内容，不执行任何操作，避免创建多余的空会话
    // 判断条件：已经有活跃会话 且 消息列表为空，说明刚创建的新会话还没有内容
    if (activeSession && messages.length === 0) {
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
            <p className="welcome-text">
              当前模型：<strong>{activeModel.name}</strong>
              {isChatToolSession && (
                <span className="chat-tool-badge"> · 聊天工具会话（仅查看）</span>
              )}
            </p>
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
            {messages.map((msg, msgIndex) => (
              <div key={msg.id} className={`message ${msg.role}`}>
                <div className="message-avatar">
                  {msg.role === 'user' ? (
                    <img
                      src={userAvatar || '/default-user-avatar.png'}
                      alt="User"
                      className="user-avatar-img"
                    />
                  ) : (
                    <img
                      src={activeModel?.avatar_url || '/default-model-avatar.png'}
                      alt=""
                      className="model-avatar-img"
                    />
                  )}
                </div>
                <div className="message-content">
                  <div className="message-role">
                    {msg.role === 'user' ? (
                      <>
                        {isChatToolSession && activeSession?.chat_tool_name && (
                          <span className="message-chat-tool-tag">{activeSession.chat_tool_name}</span>
                        )}
                        {msg.platform_user_name || '你'}
                      </>
                    ) : (
                      activeModel?.name
                    )}
                  </div>
                  <div className="message-text">
                    {msg.role === 'user' ? (
                      msg.content
                    ) : msg.role === 'assistant' ? (
                      <>
                        <AssistantMessageContent
                          content={msg.parts ? JSON.stringify({ t: 'a', p: msg.parts }) : (msg.content ?? '')}
                          isStreaming={msg.isStreaming}
                        />
                        {(() => {
                          const isLastMessage = msgIndex === messages.length - 1
                          const showLoading = isLastMessage && (waitingForContent || waitingForAiAfterTool)
                          return showLoading ? (
                            <div className="typing-indicator">
                              <span></span>
                              <span></span>
                              <span></span>
                            </div>
                          ) : null
                        })()}
                      </>
                    ) : null}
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
          {!isChatToolSession && (
            <Button
              className="new-chat-btn"
              icon={<EditOutlined />}
              onClick={handleNewChatButtonClick}
            >
              新对话
            </Button>
          )}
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
            placeholder={isChatToolSession ? '此会话来自聊天工具，仅可查看' : '给 NAS AI 发送消息...'}
            disabled={isChatToolSession || sending || isStreaming || waitingForResponse || waitingForAiAfterTool || waitingForContent}
            rows={1}
          />
          <Button
            type="primary"
            className="send-btn"
            icon={<SendOutlined />}
            onClick={handleSendMessage}
            disabled={isChatToolSession || sending || isStreaming || waitingForResponse || waitingForAiAfterTool || waitingForContent || !inputMessage.trim()}
          />
        </div>
        <p className="input-hint">按 Enter 发送，Shift + Enter 换行</p>
      </div>
    </div>
  )
}

export default Chat
