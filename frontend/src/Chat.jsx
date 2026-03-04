import { useState, useEffect, useRef } from 'react'
import './Chat.css'

const API_BASE = 'http://localhost:18123/api'

function Chat({ onNavigate }) {
  const [models, setModels] = useState([])
  const [activeModel, setActiveModel] = useState(null)
  const [messages, setMessages] = useState([])
  const [inputMessage, setInputMessage] = useState('')
  const [loading, setLoading] = useState(true)
  const [sending, setSending] = useState(false)
  const messagesEndRef = useRef(null)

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

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  const fetchModels = async () => {
    try {
      const response = await fetch(`${API_BASE}/models`, { credentials: 'include' })
      const data = await response.json()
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
      const response = await fetch(`${API_BASE}/chat/${activeModel.id}`, { credentials: 'include' })
      const data = await response.json()
      setMessages(data.messages || [])
    } catch (err) {
      console.error('获取消息历史失败:', err)
    }
  }

  const handleSendMessage = async (e) => {
    e.preventDefault()
    if (!inputMessage.trim() || !activeModel || sending) return

    const userMsg = inputMessage.trim()
    setInputMessage('')
    setSending(true)

    // 乐观更新 UI
    const tempUserMsg = {
      id: Date.now(),
      role: 'user',
      content: userMsg,
      created_at: new Date().toISOString()
    }
    setMessages(prev => [...prev, tempUserMsg])

    try {
      const response = await fetch(`${API_BASE}/chat/${activeModel.id}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({ message: userMsg })
      })

      const data = await response.json()

      if (response.ok) {
        // 替换临时消息，添加真实消息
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
      } else {
        alert(data.error || '发送失败')
        setMessages(prev => prev.filter(m => m.id !== tempUserMsg.id))
      }
    } catch (err) {
      console.error('发送消息失败:', err)
      alert('发送失败，请检查网络')
      setMessages(prev => prev.filter(m => m.id !== tempUserMsg.id))
    } finally {
      setSending(false)
    }
  }

  const handleClearHistory = async () => {
    if (!confirm('确定要清空聊天历史吗？')) return

    try {
      const response = await fetch(`${API_BASE}/chat/${activeModel.id}/clear`, {
        method: 'POST',
        credentials: 'include'
      })

      if (response.ok) {
        setMessages([])
      }
    } catch (err) {
      console.error('清空历史失败:', err)
    }
  }

  if (loading) {
    return <div className="loading-container">加载中...</div>
  }

  if (!activeModel) {
    return (
      <div className="chat-no-model">
        <h2>暂无可用模型</h2>
        <p>请先在模型配置中添加并激活一个 AI 模型</p>
        <button className="btn-primary" onClick={() => onNavigate('models')}>
          去配置模型
        </button>
      </div>
    )
  }

  return (
    <div className="chat-container">
      <div className="chat-header">
        <div className="chat-header-left">
          <h2>AI 聊天</h2>
          <select 
            value={activeModel.id} 
            onChange={e => {
              const model = models.find(m => m.id === parseInt(e.target.value))
              setActiveModel(model)
            }}
          >
            {models.map(model => (
              <option key={model.id} value={model.id}>
                {model.name} {model.is_active ? '（当前）' : ''}
              </option>
            ))}
          </select>
        </div>
        <div className="chat-header-right">
          <button className="btn-secondary" onClick={handleClearHistory}>
            清空历史
          </button>
        </div>
      </div>

      <div className="chat-messages">
        {messages.length === 0 ? (
          <div className="chat-empty">
            <div className="empty-icon">💬</div>
            <p>开始与 {activeModel.name} 对话吧</p>
            <p className="empty-hint">输入消息并按回车发送</p>
          </div>
        ) : (
          <>
            {messages.map((msg) => (
              <div 
                key={msg.id} 
                className={`message ${msg.role}`}
              >
                <div className="message-avatar">
                  {msg.role === 'user' ? '👤' : '🤖'}
                </div>
                <div className="message-content">
                  <div className="message-text">{msg.content}</div>
                  <div className="message-time">
                    {new Date(msg.created_at).toLocaleString('zh-CN')}
                  </div>
                </div>
              </div>
            ))}
            {sending && (
              <div className="message assistant">
                <div className="message-avatar">🤖</div>
                <div className="message-content">
                  <div className="typing-indicator">
                    <span></span>
                    <span></span>
                    <span></span>
                  </div>
                </div>
              </div>
            )}
            <div ref={messagesEndRef} />
          </>
        )}
      </div>

      <form className="chat-input-form" onSubmit={handleSendMessage}>
        <div className="chat-input-wrapper">
          <input
            type="text"
            value={inputMessage}
            onChange={e => setInputMessage(e.target.value)}
            placeholder="输入消息..."
            disabled={sending}
            onKeyDown={e => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault()
                handleSendMessage(e)
              }
            }}
          />
          <button 
            type="submit" 
            className="btn-primary" 
            disabled={sending || !inputMessage.trim()}
          >
            {sending ? '发送中...' : '发送'}
          </button>
        </div>
      </form>
    </div>
  )
}

export default Chat
