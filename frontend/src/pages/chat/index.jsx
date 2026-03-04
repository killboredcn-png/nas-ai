import { useState, useEffect, useRef } from 'react'
import { Button, Dropdown, message } from 'antd'
import {
  PlusOutlined,
  SendOutlined,
  BulbOutlined,
  ReadOutlined,
  ToolOutlined,
  FileTextOutlined,
} from '@ant-design/icons'
import './Chat.css'
import { modelsAPI, chatAPI } from '../../api'

function Chat() {
  const [models, setModels] = useState([])
  const [activeModel, setActiveModel] = useState(null)
  const [messages, setMessages] = useState([])
  const [inputMessage, setInputMessage] = useState('')
  const [loading, setLoading] = useState(true)
  const [sending, setSending] = useState(false)
  const messagesEndRef = useRef(null)
  const textareaRef = useRef(null)

  useEffect(() => {
    fetchModels()
  }, [])

  useEffect(() => {
    if (activeModel) {
      fetchMessages()
    }
  }, [activeModel])

  useEffect(() => {
    scrollToBottom()
  }, [messages])

  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto'
      textareaRef.current.style.height = Math.min(textareaRef.current.scrollHeight, 200) + 'px'
    }
  }, [inputMessage])

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  const fetchModels = async () => {
    try {
      const data = await modelsAPI.getAll()
      setModels(data.models || [])

      const active = data.models?.find(m => m.is_active)
      if (active) {
        setActiveModel(active)
      }
    } catch (err) {
      console.error('获取模型列表失败:', err)
    } finally {
      setLoading(false)
    }
  }

  const fetchMessages = async () => {
    try {
      const data = await chatAPI.getMessages(activeModel.id)
      setMessages(data.messages || [])
    } catch (err) {
      console.error('获取消息历史失败:', err)
    }
  }

  const handleSendMessage = async () => {
    if (!inputMessage.trim() || !activeModel || sending) return

    const userMsg = inputMessage.trim()
    setInputMessage('')
    setSending(true)

    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto'
    }

    const tempUserMsg = {
      id: Date.now(),
      role: 'user',
      content: userMsg,
      created_at: new Date().toISOString()
    }
    setMessages(prev => [...prev, tempUserMsg])

    try {
      const data = await chatAPI.send(activeModel.id, userMsg)

      setMessages(prev => [
        ...prev.filter(m => m.id !== tempUserMsg.id),
        {
          id: Date.now() - 1,
          role: 'user',
          content: userMsg,
          created_at: new Date().toISOString()
        },
        {
          id: Date.now(),
          role: 'assistant',
          content: data.ai_response,
          created_at: new Date().toISOString()
        }
      ])
    } catch (err) {
      console.error('发送消息失败:', err)
      setMessages(prev => prev.filter(m => m.id !== tempUserMsg.id))
      setInputMessage(userMsg)
      message.error(err.message || '发送失败，请检查网络')
    } finally {
      setSending(false)
    }
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSendMessage()
    }
  }

  const suggestionCards = [
    { icon: <BulbOutlined />, text: '帮我分析一下存储使用情况' },
    { icon: <ReadOutlined />, text: '生成一份系统健康报告' },
    { icon: <ToolOutlined />, text: '如何优化系统性能？' },
    { icon: <FileTextOutlined />, text: '文件管理最佳实践' },
  ]

  if (loading) {
    return (
      <div className="chat-loading">
        <div className="loading-spinner"></div>
        <p>加载中...</p>
      </div>
    )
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
          <div className="welcome-screen">
            <div className="welcome-icon">🤖</div>
            <h1>NAS AI</h1>
            <p className="welcome-subtitle">智能存储管理系统</p>
            <p className="welcome-text">当前模型：<strong>{activeModel.name}</strong></p>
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
                    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                      <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/>
                      <circle cx="12" cy="7" r="4"/>
                    </svg>
                  ) : (
                    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                      <rect x="3" y="11" width="18" height="10" rx="2"/>
                      <circle cx="12" cy="5" r="2"/>
                      <path d="M12 7v4"/>
                      <line x1="8" y1="16" x2="8" y2="16"/>
                      <line x1="16" y1="16" x2="16" y2="16"/>
                    </svg>
                  )}
                </div>
                <div className="message-content">
                  <div className="message-role">
                    {msg.role === 'user' ? '你' : activeModel.name}
                  </div>
                  <div className="message-text">{msg.content}</div>
                  <div className="message-time">
                    {new Date(msg.created_at).toLocaleString('zh-CN')}
                  </div>
                </div>
              </div>
            ))}
            {sending && (
              <div className="message assistant">
                <div className="message-avatar">
                  <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <rect x="3" y="11" width="18" height="10" rx="2"/>
                    <circle cx="12" cy="5" r="2"/>
                    <path d="M12 7v4"/>
                    <line x1="8" y1="16" x2="8" y2="16"/>
                    <line x1="16" y1="16" x2="16" y2="16"/>
                  </svg>
                </div>
                <div className="message-content">
                  <div className="message-role">{activeModel.name}</div>
                  <div className="typing-indicator">
                    <span></span>
                    <span></span>
                    <span></span>
                  </div>
                </div>
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>
        )}
      </div>

      <div className="input-area">
        <div className="input-wrapper">
          <textarea
            ref={textareaRef}
            value={inputMessage}
            onChange={e => setInputMessage(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="给 NAS AI 发送消息..."
            disabled={sending}
            rows={1}
          />
          <Button
            type="primary"
            className="send-btn"
            icon={<SendOutlined />}
            onClick={handleSendMessage}
            disabled={sending || !inputMessage.trim()}
          />
        </div>
        <p className="input-hint">按 Enter 发送，Shift + Enter 换行</p>
      </div>
    </div>
  )
}

export default Chat
