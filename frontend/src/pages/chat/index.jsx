import { useState, useEffect, useRef, useCallback } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { message } from 'antd'
import './Chat.css'
import ChatWelcome from './ChatWelcome'
import ChatMessageList from './ChatMessageList'
import ChatInputArea from './ChatInputArea'
import { authAPI, modelsAPI, chatAPI, chatToolsAPI, knowledgeAPI } from '../../api'
import { wsService } from '../../utils/websocket'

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
  const [userAvatar, setUserAvatar] = useState(null)
  const [refreshing, setRefreshing] = useState(false)
  const [aiName, setAiName] = useState('')  // 来自 soul.md 的 AI 名称，如「小助理」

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
  const toolCallsRef = useRef({})  // 存储工具调用信息
  const activeModelRef = useRef(null)  // 保存 activeModel 的最新值，避免闭包问题
  const sessionReceivedRef = useRef(false)  // 是否已从 Dashboard 收到会话，避免 fetchActiveModel 覆盖用户选择的模型
  const newSessionFromStateRef = useRef(false)  // 是否刚从路由 state 收到新会话，避免 chatNeedSession 用旧会话覆盖
  const scrollInstantRef = useRef(false)  // 批量加载/切换会话时直接跳到底部，不使用 smooth 动画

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
      } catch (err) {
        console.error('WebSocket 连接失败:', err)
        message.warning('实时连接失败，请刷新页面重试')
      }
    }

    initWebSocket()

    // 注册事件监听
    const handleWsMessageSaved = (data) => {
      if (data.session_id) {
        const currentSessionId = activeSessionRef.current?.id
        if (!currentSessionId) {
          const newSession = { id: data.session_id, model_id: activeModelRef.current?.id }
          setActiveSession(newSession)
          window.dispatchEvent(new CustomEvent('refreshSessions'))
          window.dispatchEvent(new CustomEvent('switchChatModel', {
            detail: {
              model: activeModelRef.current,
              session: newSession,
              messages: messagesRef.current
            }
          }))
        } else if (currentSessionId !== data.session_id) {
          const newSession = { id: data.session_id, model_id: activeModelRef.current?.id }
          setActiveSession(newSession)
          window.dispatchEvent(new CustomEvent('refreshSessions'))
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

      // 如果是二次响应（工具调用后的继续响应），不创建新消息
      if (data.is_continuation) {
        return
      }

      // 创建流式消息（含 model_name 便于展示）
      streamingMessageRef.current = {
        id: Date.now(),
        role: 'assistant',
        content: '',
        created_at: new Date().toISOString(),
        isStreaming: true,
        model_name: data.model_name || data.model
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
      const contentFromComplete = (data.content?.trim() || '') + (data.aborted ? '\n\n*（已终止）*' : '')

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
                if (data.aborted) {
                  parts.push({ k: 'text', c: '\n\n*（已终止）*' })
                }
                finalContent = JSON.stringify({ t: 'a', p: parts })
              } else {
                finalContent = (data.content || msg.content || '') + (data.aborted ? '\n\n*（已终止）*' : '')
              }
              const hasContent = !!(finalContent?.trim())
              if (!hasContent) return null // 空内容流式消息完成时移除，避免渲染空消息
              return {
                ...msg,
                content: finalContent,
                parts: undefined,
                isStreaming: false,
                message_id: data.message_id,
                model_name: data.model_name || data.model || msg.model_name
              }
            }
            if (hasPlaceholder && !hasStreamingMsg && msg.id === 'loading-placeholder') {
              const placeholderContent = contentFromMsg + (data.aborted ? '\n\n*（已终止）*' : '')
              const hasContent = !!(placeholderContent?.trim())
              if (!hasContent) return null // 标记移除，避免渲染空消息
              return {
                ...msg,
                content: placeholderContent,
                loading: false,
                isStreaming: false,
                message_id: data.message_id,
                model_name: data.model_name || data.model || msg.model_name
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
        k: 'tool',
        tool_name: tool_name,
        arguments: args || {},
        status: 'calling',
        result: null,
        error: null,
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
      const { call_id, tool_name, result, success, session_id, summary } = data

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

      const streamingRef = streamingMessageRef.current
      const tc = toolCallsRef.current[call_id] || Object.values(toolCallsRef.current).find(
        t => t.tool_name === tool_name && t.session_id === session_id && t.status === 'calling'
      )
      const existingArgs = tc?.arguments || {}

      const toolPartUpdate = {
        k: 'tool',
        tool_name,
        arguments: existingArgs,
        status: success ? 'completed' : 'failed',
        result: success ? result : null,
        error: success ? null : (result?.error || '执行失败'),
        summary: summary || null,
        call_id
      }

      const resolvePartIdx = (parts) => {
        let idx = parts.findIndex(p => p.call_id === call_id)
        if (idx >= 0) return idx
        const fallbackId = Object.keys(toolCallsRef.current).find(
          id => toolCallsRef.current[id].tool_name === tool_name &&
                toolCallsRef.current[id].session_id === session_id &&
                toolCallsRef.current[id].status === 'calling'
        )
        if (fallbackId) {
          idx = parts.findIndex(p => p.call_id === fallbackId)
        }
        return idx
      }

      if (streamingRef?.parts) {
        const partIdx = resolvePartIdx(streamingRef.parts)
        if (partIdx >= 0) {
          const old = streamingRef.parts[partIdx]
          streamingRef.parts[partIdx] = {
            ...toolPartUpdate,
            arguments: old?.arguments || toolPartUpdate.arguments
          }
        }
      }

      setMessages(prev => prev.map(msg => {
        const partIdx = resolvePartIdx(msg.parts || [])
        if (partIdx < 0) return msg
        const newParts = [...(msg.parts || [])]
        const old = newParts[partIdx]
        newParts[partIdx] = {
          ...toolPartUpdate,
          arguments: old?.arguments || toolPartUpdate.arguments
        }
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

    wsService.on('message:saved', handleWsMessageSaved)
    wsService.on('response:start', handleWsResponseStart)
    wsService.on('response:chunk', handleWsResponseChunk)
    wsService.on('response:complete', handleWsResponseComplete)
    wsService.on('tool:call', handleWsToolCall)
    wsService.on('tool:executed', handleWsToolExecuted)
    wsService.on('error', handleWsError)

    return () => {
      wsService.off('message:saved', handleWsMessageSaved)
      wsService.off('response:start', handleWsResponseStart)
      wsService.off('response:chunk', handleWsResponseChunk)
      wsService.off('response:complete', handleWsResponseComplete)
      wsService.off('tool:call', handleWsToolCall)
      wsService.off('tool:executed', handleWsToolExecuted)
      wsService.off('error', handleWsError)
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

  const LAST_SESSION_KEY = 'nas_ai_last_session_id'

  const fetchActiveModel = useCallback(async () => {
    try {
      if (sessionReceivedRef.current) {
        sessionReceivedRef.current = false
        return
      }
      const { model: active } = await modelsAPI.getActive()
      if (!active) return
      setActiveModel(active)

      // 优先恢复上次选择的会话（刷新后保持用户选择），会话与模型独立
      const lastSessionId = parseInt(localStorage.getItem(LAST_SESSION_KEY), 10)
      if (lastSessionId && !Number.isNaN(lastSessionId)) {
        try {
          const data = await chatAPI.getSessionMessages(lastSessionId)
          const sess = data.session
          const msgs = data.messages || []
          if (sess) {
            if (msgs.length > 0) scrollInstantRef.current = true
            setMessages(msgs)
            setActiveSession({ ...sess, source: sess.source })
            window.dispatchEvent(new CustomEvent('switchChatModel', {
              detail: { model: active, session: { ...sess, source: sess.source }, messages: msgs }
            }))
            return
          }
        } catch {
          localStorage.removeItem(LAST_SESSION_KEY)
        }
      }

      // 无上次会话时，加载最新会话（不按模型过滤，会话与模型独立）
      try {
        const { sessions } = await chatAPI.getSessions(1, 0)
        const latest = sessions?.[0]
        if (latest) {
          const data = await chatAPI.getSessionMessages(latest.id)
          const sess = data.session || latest
          const messages = data.messages || []
          if (messages.length > 0) scrollInstantRef.current = true
          setMessages(messages)
          setActiveSession({ ...sess, source: sess.source })
          window.dispatchEvent(new CustomEvent('switchChatModel', {
            detail: { model: active, session: { ...sess, source: sess.source }, messages }
          }))
        }
      } catch {
        // 无会话时保持空状态
      }
    } catch (err) {
      console.error('获取模型失败:', err)
    }
  }, [])

  const scrollToBottom = () => {
    const useInstant = scrollInstantRef.current
    if (useInstant) scrollInstantRef.current = false
    messagesEndRef.current?.scrollIntoView({ behavior: useInstant ? 'instant' : 'smooth' })
  }

  // 从路由 state 恢复新对话状态（Dashboard 点击新对话后 navigate 传入）
  useEffect(() => {
    const state = location.state
    if (state?.newChat && state?.newSessionModel) {
      newSessionFromStateRef.current = true
      sessionReceivedRef.current = true
      setActiveModel(state.newSessionModel)
      setActiveSession(null)
      setMessages([])
      toolCallsRef.current = {}
      try { localStorage.removeItem(LAST_SESSION_KEY) } catch {}
      navigate(location.pathname, { replace: true, state: {} })
    }
  }, [location.pathname, location.state, navigate])

  useEffect(() => {
    fetchActiveModel()

    // 获取用户头像
    const fetchUserAvatar = async () => {
      try {
        const data = await authAPI.check()
        if (data.authenticated && data.user) {
          setUserAvatar(data.user.avatar_url)
        }
      } catch (err) {
        console.error('获取用户头像失败:', err)
      }
    }
    fetchUserAvatar()

    // 获取 AI 名称（来自 soul.md）
    const fetchAiName = async () => {
      try {
        const data = await knowledgeAPI.getSoul()
        if (data?.ai_name) setAiName(data.ai_name)
      } catch (err) {
        console.error('获取 AI 名称失败:', err)
      }
    }
    fetchAiName()

    const handleSoulUpdated = () => {
      fetchAiName()
    }
    window.addEventListener('soulUpdated', handleSoulUpdated)

    const handleUserAvatarUpdated = (event) => {
      const { avatar_url } = event.detail || {}
      if (avatar_url) setUserAvatar(avatar_url)
    }
    window.addEventListener('userAvatarUpdated', handleUserAvatarUpdated)

    // 模型配置页激活模型后，直接更新当前模型显示（避免依赖 Dashboard 中转，解决切换后不刷新的问题）
    const handleModelActivated = (event) => {
      const { model } = event.detail || {}
      if (model) {
        setActiveModel(model)
        activeModelRef.current = model
      }
    }
    window.addEventListener('modelActivated', handleModelActivated)

    const handleSwitchModel = (event) => {
      const { model, session, messages: newMessages } = event.detail
      if (model && session) sessionReceivedRef.current = true
      setActiveModel(model)
      setActiveSession(session ? { ...session, source: session.source } : null)
      if (session?.id) {
        try { localStorage.setItem(LAST_SESSION_KEY, String(session.id)) } catch {}
      }
      // 仅切换模型时（同一会话、未传 messages）保留当前消息，实现无缝切换
      const sameSession = session?.id && activeSessionRef.current?.id === session.id
      if (sameSession && newMessages === undefined) {
        // 不更新 messages，保留当前对话
      } else {
        if ((newMessages ?? []).length > 0) scrollInstantRef.current = true
        setMessages(newMessages ?? [])
      }
      if (Object.keys(toolCallsRef.current).length > 0) {
        toolCallsRef.current = {}
      }
    }

    const handleNewChatEvent = async (event) => {
      const { session, model } = event.detail || {}
      if (model && session) sessionReceivedRef.current = true
      setActiveSession(session || null)
      try {
        if (session?.id) localStorage.setItem(LAST_SESSION_KEY, String(session.id))
        else localStorage.removeItem(LAST_SESSION_KEY)
      } catch {}
      if (model) {
        setActiveModel(model)
      } else {
        // 无 model 时从 API 拉取当前激活模型（会话与模型独立）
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
    // 若刚从路由 state 收到新会话，不触发 chatNeedSession，避免 Dashboard 用旧会话覆盖
    if (location.pathname.includes('/chat') && !newSessionFromStateRef.current) {
      window.dispatchEvent(new CustomEvent('chatNeedSession'))
    }
    if (newSessionFromStateRef.current) {
      newSessionFromStateRef.current = false
    }

    window.addEventListener('switchChatModel', handleSwitchModel)
    window.addEventListener('newChat', handleNewChatEvent)
    window.addEventListener('userAvatarUpdated', handleUserAvatarUpdated)

    return () => {
      window.removeEventListener('switchChatModel', handleSwitchModel)
      window.removeEventListener('newChat', handleNewChatEvent)
      window.removeEventListener('userAvatarUpdated', handleUserAvatarUpdated)
      window.removeEventListener('modelActivated', handleModelActivated)
      window.removeEventListener('soulUpdated', handleSoulUpdated)
    }
  }, [fetchActiveModel, location.pathname])

  // 当路由变化到聊天页面时，重新获取激活模型（解决从模型配置页返回后显示不刷新的问题）
  useEffect(() => {
    if (!location.pathname.includes('/chat')) return
    modelsAPI.getActive().then(({ model }) => {
      if (model) {
        setActiveModel(model)
        activeModelRef.current = model
      }
    }).catch(() => {})
  }, [location.pathname])

  // 页面从其他标签页切回时，重新拉取激活模型（解决多标签页切换模型后本页不刷新的问题）
  useEffect(() => {
    if (!location.pathname.includes('/chat')) return
    const handleVisibilityChange = () => {
      if (document.visibilityState === 'visible') {
        modelsAPI.getActive().then(({ model }) => {
          if (model) {
            setActiveModel(model)
            activeModelRef.current = model
          }
        }).catch(() => {})
      }
    }
    document.addEventListener('visibilitychange', handleVisibilityChange)
    return () => document.removeEventListener('visibilitychange', handleVisibilityChange)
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
  // 含 tool 类型 part 的消息有内容，不能视为空，否则会导致工具调用渲染被误删后消失
  useEffect(() => {
    const emptyAssistant = messages.find(msg =>
      msg.role === 'assistant' &&
      msg.id !== 'loading-placeholder' &&
      !msg.content?.trim() &&
      (!msg.parts?.length || msg.parts.every(p => !p.c?.trim())) &&
      !msg.parts?.some(p => p.k === 'tool')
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
        const stillEmpty = !target.content?.trim() && (!target.parts?.length || target.parts.every(p => !p.c?.trim())) && !target.parts?.some(p => p.k === 'tool')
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

    const sessionIdToSend = activeSessionRef.current?.id ?? activeSession?.id
    const modelIdToSend = activeModelRef.current?.id ?? activeModel?.id
    const forceNewSession = !sessionIdToSend  // 无 session 时强制新建（用户点击新对话后发送）
    if (!modelIdToSend) {
      message.error('请先选择模型')
      return
    }
    try {
      wsService.sendMessage(modelIdToSend, userMsg, sessionIdToSend, forceNewSession)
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

  // 刷新会话列表和当前会话消息
  const handleRefresh = async () => {
    if (refreshing) return
    setRefreshing(true)
    try {
      // 刷新 Dashboard 的会话列表
      window.dispatchEvent(new CustomEvent('refreshSessions'))
      // 刷新当前会话的消息列表
      if (activeSession?.source === 'chat_tool' && activeSession?.id) {
        const data = await chatToolsAPI.getSessionMessages(activeSession.id)
        setMessages(data.messages || [])
      } else if (activeSession?.id) {
        const data = await chatAPI.getSessionMessages(activeSession.id)
        setMessages(data.messages || [])
      } else {
        // 无会话时加载最新会话（不按模型过滤）
        const { sessions } = await chatAPI.getSessions(1, 0)
        const latest = sessions?.[0]
        if (latest) {
          const data = await chatAPI.getSessionMessages(latest.id)
          const sess = data.session || latest
          const merged = { ...sess, source: sess.source }
          setMessages(data.messages || [])
          setActiveSession(merged)
          window.dispatchEvent(new CustomEvent('switchChatModel', {
            detail: { model: activeModel, session: merged, messages: data.messages || [] }
          }))
        }
      }
      message.success('已刷新')
    } catch (err) {
      console.error('刷新失败:', err)
      message.error('刷新失败')
    } finally {
      setRefreshing(false)
    }
  }

  // 中止 AI 生成
  const handleStopGeneration = () => {
    if (!activeModel) return
    if (!sending && !isStreaming && !waitingForResponse && !waitingForAiAfterTool && !waitingForContent) return
    try {
      wsService.abort()
      message.info('已终止生成')
    } catch (err) {
      console.error('终止失败:', err)
    }
  }

  // 处理点击"新对话"按钮：仅清空当前会话，不创建新会话；用户发送首条消息后由后端创建
  const handleNewChatButtonClick = async () => {
    if (activeSession && messages.length === 0) {
      message.info('当前会话暂无内容，请先发送消息或选择其他会话')
      return
    }
    let model = activeModelRef.current || activeModel
    if (!model?.id) {
      try {
        const { model: active } = await modelsAPI.getActive()
        if (!active) {
          message.warning('请先在模型配置中激活一个模型')
          return
        }
        model = active
        setActiveModel(active)
      } catch {
        return
      }
    }
    setActiveSession(null)
    setMessages([])
    setIsStreaming(false)
    setWaitingForResponse(false)
    setWaitingForContent(false)
    streamingMessageRef.current = null
    toolCallsRef.current = {}
    window.dispatchEvent(new CustomEvent('switchChatModel', {
      detail: { model, session: null, messages: [] }
    }))
    window.dispatchEvent(new CustomEvent('newChat', { detail: { session: null, model } }))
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
          <ChatWelcome
            activeModel={activeModel}
            isChatToolSession={isChatToolSession}
            onSuggestionClick={setInputMessage}
          />
        ) : (
          <ChatMessageList
            messages={messages}
            activeModel={activeModel}
            aiName={aiName}
            userAvatar={userAvatar}
            isChatToolSession={isChatToolSession}
            activeSession={activeSession}
            waitingForContent={waitingForContent}
            waitingForAiAfterTool={waitingForAiAfterTool}
            messagesEndRef={messagesEndRef}
          />
        )}
      </div>

      <ChatInputArea
        inputMessage={inputMessage}
        setInputMessage={setInputMessage}
        sending={sending}
        isStreaming={isStreaming}
        waitingForResponse={waitingForResponse}
        waitingForAiAfterTool={waitingForAiAfterTool}
        waitingForContent={waitingForContent}
        refreshing={refreshing}
        textareaRef={textareaRef}
        onSendMessage={handleSendMessage}
        onStopGeneration={handleStopGeneration}
        onNewChatClick={handleNewChatButtonClick}
        onRefresh={handleRefresh}
        onKeyDown={handleKeyDown}
        onCompositionStart={handleCompositionStart}
        onCompositionEnd={handleCompositionEnd}
      />
    </div>
  )
}

export default Chat
