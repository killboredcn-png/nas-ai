import { useState, useEffect, useRef, useCallback } from 'react'
import { useNavigate, useLocation, Outlet } from 'react-router-dom'
import {
  MessageOutlined,
  SettingOutlined,
  MenuFoldOutlined,
  MenuUnfoldOutlined,
  LogoutOutlined,
  EditOutlined,
  AppstoreOutlined,
  BulbOutlined,
  CheckSquareOutlined,
  DeleteOutlined,
  ClearOutlined,
  UserOutlined,
  WechatOutlined,
  MonitorOutlined
} from '@ant-design/icons'
import { Button, Dropdown, message, Popconfirm, Modal, Progress, Spin } from 'antd'
import ThemeToggle from './ThemeToggle'
import './Dashboard.css'
import { authAPI, chatAPI, chatToolsAPI, modelsAPI, systemAPI } from '../api'
import logo from '../assets/logo.png'

const MENU_ITEMS = [
  {
    key: 'chat',
    icon: <MessageOutlined />,
    label: '聊天',
    path: '/chat'
  },
  {
    key: 'models',
    icon: <SettingOutlined />,
    label: '模型配置',
    path: '/models'
  },
  {
    key: 'knowledge-base',
    icon: <BulbOutlined />,
    label: '知识库管理',
    path: '/knowledge-base'
  },
  {
    key: 'skills',
    icon: <AppstoreOutlined />,
    label: '技能管理',
    path: '/skills',
    disabled: false
  },
  {
    key: 'tasks',
    icon: <CheckSquareOutlined />,
    label: '任务配置',
    path: '/tasks'
  },
  {
    key: 'chat-tools',
    icon: <WechatOutlined />,
    label: '聊天工具配置',
    path: '/chat-tools'
  },
]

const MOBILE_BREAKPOINT = 768

function Dashboard({ user, onLogout, onUserUpdate }) {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false)
  const [isMobile, setIsMobile] = useState(() => typeof window !== 'undefined' && window.innerWidth < MOBILE_BREAKPOINT)
  const [sessions, setSessions] = useState([])
  const [sessionsTotal, setSessionsTotal] = useState(0)
  const [sessionsHasMore, setSessionsHasMore] = useState(false)
  const [sessionsLoading, setSessionsLoading] = useState(false)
  const sessionsOffsetRef = useRef(0)
  const loadMoreSentinelRef = useRef(null)
  const [activeModel, setActiveModel] = useState(null)
  const [activeSession, setActiveSession] = useState(null)
  const [models, setModels] = useState([])
  const [resourceModalVisible, setResourceModalVisible] = useState(false)
  const [resourceStats, setResourceStats] = useState(null)
  const [resourceLoading, setResourceLoading] = useState(false)
  const location = useLocation()
  const navigate = useNavigate()

  const getCurrentPageKey = () => {
    const pathname = location.pathname
    if (pathname === '/' || pathname === '/chat' || pathname.includes('/chat')) return 'chat'
    if (pathname.includes('models')) return 'models'
    if (pathname.includes('skills')) return 'skills'
    if (pathname.includes('knowledge-base')) return 'knowledge-base'
    if (pathname.includes('tasks')) return 'tasks'
    if (pathname.includes('chat-tools')) return 'chat-tools'
    return 'chat'
  }

  const isChatPage = getCurrentPageKey() === 'chat'

  useEffect(() => {
    const checkMobile = () => {
      const mobile = window.innerWidth < MOBILE_BREAKPOINT
      setIsMobile(mobile)
      if (!mobile) setMobileSidebarOpen(false)
    }
    checkMobile()
    window.addEventListener('resize', checkMobile)
    return () => window.removeEventListener('resize', checkMobile)
  }, [])

  const handleMenuClick = (item) => {
    if (!item.disabled) {
      navigate(item.path)
      if (isMobile) setMobileSidebarOpen(false)
    }
  }

  const toggleMobileSidebar = () => {
    setMobileSidebarOpen(prev => !prev)
  }

  const closeMobileSidebar = () => {
    setMobileSidebarOpen(false)
  }

  const handleLogout = async () => {
    try {
      await authAPI.logout()
      onLogout()
    } catch (err) {
      console.error('登出失败:', err)
      onLogout()
    }
  }

  const avatarInputRef = useRef(null)
  const handleAvatarClick = () => avatarInputRef.current?.click()
  const openResourceModal = async () => {
    setResourceModalVisible(true)
    setResourceLoading(true)
    setResourceStats(null)
    try {
      const data = await systemAPI.getStats()
      setResourceStats(data)
    } catch (err) {
      message.error(err.message || '获取资源信息失败')
      setResourceModalVisible(false)
    } finally {
      setResourceLoading(false)
    }
  }

  const formatBytes = (bytes) => {
    if (bytes == null || bytes === 0) return '0 B'
    const k = 1024
    const sizes = ['B', 'KB', 'MB', 'GB']
    const i = Math.floor(Math.log(bytes) / Math.log(k))
    return `${(bytes / Math.pow(k, i)).toFixed(2)} ${sizes[i]}`
  }

  const handleAvatarChange = async (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    if (!file.type.startsWith('image/')) {
      message.error('请选择图片文件')
      return
    }
    if (file.size > 2 * 1024 * 1024) {
      message.error('头像大小不能超过 2MB')
      return
    }
    e.target.value = ''
    try {
      const data = await authAPI.uploadAvatar(file)
      onUserUpdate?.(data.user)
      message.success('头像已更新')
      window.dispatchEvent(new CustomEvent('userAvatarUpdated', { detail: { avatar_url: data.avatar_url } }))
    } catch (err) {
      message.error(err.message || '上传失败')
    }
  }

  const fetchModels = async () => {
    try {
      const data = await modelsAPI.getAll()
      setModels(data.models || [])
      const active = data.models?.find(m => m.is_active)
      if (active) {
        setActiveModel(active)
      } else {
        // 如果没有激活的模型，使用第一个可用的模型
        setActiveModel(data.models?.[0] || null)
      }
    } catch (err) {
      console.error('获取模型列表失败:', err)
    }
  }

  const SESSIONS_PAGE_SIZE = 20

  const fetchSessions = useCallback(async (append = false) => {
    if (sessionsLoading) return
    setSessionsLoading(true)
    try {
      const offset = append ? sessionsOffsetRef.current : 0
      const chatData = await chatAPI.getSessions(SESSIONS_PAGE_SIZE, offset)
      const list = (chatData.sessions || []).map(s => ({ ...s, source: s.source || 'chat' }))
      setSessionsTotal(chatData.total ?? list.length)
      setSessionsHasMore(chatData.has_more ?? false)
      sessionsOffsetRef.current = offset + list.length
      if (append) {
        setSessions(prev => [...prev, ...list])
      } else {
        setSessions(list)
      }
    } catch (err) {
      console.error('获取会话列表失败:', err)
    } finally {
      setSessionsLoading(false)
    }
  }, [])

  const loadMoreSessions = useCallback(() => {
    if (sessionsHasMore && !sessionsLoading) {
      fetchSessions(true)
    }
  }, [sessionsHasMore, sessionsLoading, fetchSessions])

  useEffect(() => {
    fetchModels()
    fetchSessions()
  }, [fetchSessions])

  useEffect(() => {
    const handleRefreshSessions = () => {
      fetchSessions(false)
    }
    const handleModelActivated = (event) => {
      const { model } = event.detail || {}
      if (model) {
        setActiveModel(model)
        // 模型与会话独立，切换模型时保留当前会话，实现无缝切换
        setActiveSession(prev => {
          const kept = prev
          window.dispatchEvent(new CustomEvent('switchChatModel', {
            detail: { model, session: kept, messages: undefined }
          }))
          return kept
        })
      }
    }

    window.addEventListener('refreshSessions', handleRefreshSessions)
    window.addEventListener('modelActivated', handleModelActivated)

    return () => {
      window.removeEventListener('refreshSessions', handleRefreshSessions)
      window.removeEventListener('modelActivated', handleModelActivated)
    }
  }, [fetchSessions])

  // 滚动到底部时加载更多会话
  useEffect(() => {
    const sentinel = loadMoreSentinelRef.current
    if (!sentinel || !sessionsHasMore || sessionsLoading) return
    const listEl = sentinel.closest('.chat-history-list')
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries[0]?.isIntersecting) loadMoreSessions()
      },
      { root: listEl || null, rootMargin: '100px', threshold: 0.1 }
    )
    observer.observe(sentinel)
    return () => observer.disconnect()
  }, [sessionsHasMore, sessionsLoading, loadMoreSessions])

  // 监听切换会话事件，同步更新 Dashboard 的 activeSession 状态
  useEffect(() => {
    const handleSwitchSession = (event) => {
      const { session } = event.detail || {}
      setActiveSession(session ?? null)
    }

    window.addEventListener('switchChatModel', handleSwitchSession)

    return () => {
      window.removeEventListener('switchChatModel', handleSwitchSession)
    }
  }, [])

  // Chat 挂载时请求恢复当前会话，避免从其他页面返回时模型被 is_active 覆盖
  useEffect(() => {
    const handleChatNeedSession = async () => {
      if (!activeSession || !activeModel) return
      try {
        const isChatTool = activeSession.source === 'chat_tool'
        const data = isChatTool
          ? await chatToolsAPI.getSessionMessages(activeSession.id)
          : await chatAPI.getSessionMessages(activeSession.id)
        const messages = data.messages || []
        // 使用 API 返回的 session 补充 chat_tool_name，避免丢失
        const sess = data.session || activeSession
        const restoredSession = {
          ...activeSession,
          ...sess,
          source: activeSession.source || sess.source,
          chat_tool_name: sess.chat_tool_name ?? activeSession.chat_tool_name,
        }
        window.dispatchEvent(new CustomEvent('switchChatModel', {
          detail: {
            model: activeModel,
            session: restoredSession,
            messages
          }
        }))
      } catch (err) {
        console.error('恢复会话失败:', err)
      }
    }

    window.addEventListener('chatNeedSession', handleChatNeedSession)

    return () => {
      window.removeEventListener('chatNeedSession', handleChatNeedSession)
    }
  }, [activeSession, activeModel])

  const handleSelectSession = async (session) => {
    const sessionId = session.id
    const isChatTool = session.source === 'chat_tool'
    try {
      const data = isChatTool
        ? await chatToolsAPI.getSessionMessages(sessionId)
        : await chatAPI.getSessionMessages(sessionId)
      const sess = data.session || session
      const messages = data.messages || []
      let model = models.find(m => m.id === sess.model_id)
      if (!model && sess.model_id && sess.model_name) {
        model = { id: sess.model_id, name: sess.model_name }
      }

      // 合并会话数据，确保聊天工具会话保留 chat_tool_name 和 source
      const mergedSession = {
        ...sess,
        source: session.source || sess.source,
        chat_tool_name: sess.chat_tool_name ?? session.chat_tool_name,
      }
      setActiveSession(mergedSession)
      setActiveModel(model)

      navigate('/chat')

      window.dispatchEvent(new CustomEvent('switchChatModel', {
        detail: {
          model: model,
          session: mergedSession,
          messages: messages
        }
      }))
      message.success(`已加载会话：${sess.title || '会话 ' + sess.id}`)
    } catch (err) {
      console.error('加载会话失败:', err)
      message.error('加载失败，请重试')
    }
  }

  const handleNewChat = async () => {
    try {
      const { model: activatedModel } = await modelsAPI.getActive()
      if (!activatedModel) {
        message.warning('请先在模型配置中激活一个模型')
        return
      }
      setActiveModel(activatedModel)
      setActiveSession(null)
      navigate('/chat', { state: { newChat: true, newSessionModel: activatedModel } })
      window.dispatchEvent(new CustomEvent('switchChatModel', {
        detail: { model: activatedModel, session: null, messages: [] }
      }))
      window.dispatchEvent(new CustomEvent('newChat', {
        detail: { session: null, model: activatedModel }
      }))
    } catch (err) {
      console.error('新对话失败:', err)
      message.error('请重试')
    }
  }

  const handleDeleteSession = async (session, e) => {
    e.stopPropagation()
    const sessionId = session.id
    const isChatTool = session.source === 'chat_tool'
    try {
      if (isChatTool) {
        await chatToolsAPI.deleteSession(sessionId)
      } else {
        await chatAPI.deleteSession(sessionId)
      }
      message.success('会话已删除')
      fetchSessions()
      if (activeSession?.id === sessionId && (activeSession?.source || 'chat') === (session.source || 'chat')) {
        setActiveSession(null)
        window.dispatchEvent(new CustomEvent('newChat', {
          detail: { session: null }
        }))
      }
    } catch (err) {
      console.error('删除会话失败:', err)
      message.error('删除失败，请重试')
    }
  }

  const handleClearAllSessions = async () => {
    if (sessions.length === 0) {
      message.info('暂无历史会话')
      return
    }
    
    try {
      await Promise.all([
        chatAPI.clearAllSessions(),
        chatToolsAPI.clearAllSessions()
      ])
      message.success('已清空所有历史会话')
      setSessions([])
      setSessionsTotal(0)
      setSessionsHasMore(false)
      sessionsOffsetRef.current = 0
      setActiveSession(null)
      window.dispatchEvent(new CustomEvent('newChat', {
        detail: { session: null }
      }))
    } catch (err) {
      console.error('清空会话失败:', err)
      message.error('清空失败，请重试')
    }
  }

  const formatTime = (dateString) => {
    if (!dateString) return ''
    const date = new Date(dateString)
    const now = new Date()
    const diff = now - date
    
    if (diff < 24 * 60 * 60 * 1000) {
      return date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
    } else if (diff < 7 * 24 * 60 * 60 * 1000) {
      return date.toLocaleDateString('zh-CN', { weekday: 'short' })
    } else {
      return date.toLocaleDateString('zh-CN', { month: 'short', day: 'numeric' })
    }
  }

  return (
    <div className="dashboard-layout">
      {/* Mobile overlay */}
      {isMobile && mobileSidebarOpen && (
        <div
          className="sidebar-overlay"
          onClick={closeMobileSidebar}
          aria-hidden="true"
        />
      )}
      {/* Sidebar */}
      <aside className={`sidebar ${(isMobile && mobileSidebarOpen) ? 'expanded mobile-open' : sidebarCollapsed ? 'collapsed' : 'expanded'}`}>
        <div className="sidebar-header">
          {!isMobile && (
            <Button
              type="text"
              className="collapse-btn"
              icon={sidebarCollapsed ? <MenuUnfoldOutlined /> : <MenuFoldOutlined />}
              onClick={() => setSidebarCollapsed(!sidebarCollapsed)}
            />
          )}
          {isMobile && (
            <Button
              type="text"
              className="collapse-btn mobile-close-btn"
              icon={<MenuFoldOutlined />}
              onClick={closeMobileSidebar}
            />
          )}
        </div>

        <nav className="sidebar-nav">
          {MENU_ITEMS.map((item) => (
            <div
              key={item.key}
              className={`nav-item ${getCurrentPageKey() === item.key ? 'active' : ''} ${item.disabled ? 'disabled' : ''}`}
              onClick={() => handleMenuClick(item)}
              title={item.tooltip || item.label}
            >
              <span className="nav-icon">{item.icon}</span>
              {!sidebarCollapsed && (
                <>
                  <span className="nav-label">{item.label}</span>
                  {item.disabled && <span className="nav-badge">Soon</span>}
                </>
              )}
            </div>
          ))}
        </nav>

        {/* Chat History Section */}
        {!sidebarCollapsed && (
          <div className="chat-history-section">
            <div className="chat-history-header">
              <span>历史会话</span>
              <Popconfirm
                title="清空历史会话"
                description={`确定要清空所有历史会话吗？共有 ${sessionsTotal} 个会话，此操作不可恢复。`}
                onConfirm={handleClearAllSessions}
                okText="确定"
                cancelText="取消"
                okButtonProps={{ danger: true }}
              >
                <Button
                  type="text"
                  icon={<ClearOutlined />}
                  size="small"
                  title="清空历史会话"
                />
              </Popconfirm>
            </div>
            <div className="chat-history-list">
              {sessions.length === 0 && !sessionsLoading && (
                <div className="empty-history">
                  <MessageOutlined />
                  <span>暂无会话</span>
                </div>
              )}
              {sessions.length === 0 && sessionsLoading && (
                <div className="empty-history">
                  <Spin size="small" />
                  <span>加载中...</span>
                </div>
              )}
              {sessions.length > 0 && (
                <>
                  {sessions.map((session) => (
                    <div
                      key={`${session.source || 'chat'}-${session.id}`}
                      className={`history-item ${activeSession?.id === session.id && (activeSession?.source || 'chat') === (session.source || 'chat') ? 'active' : ''}`}
                      onClick={() => handleSelectSession(session)}
                    >
                      <div className="history-content">
                        <div className="history-name">
                          {session.title || `会话 ${session.id}`}
                        </div>
                      </div>
                      <Button
                        type="text"
                        className="delete-session-btn"
                        icon={<DeleteOutlined />}
                        onClick={(e) => handleDeleteSession(session, e)}
                      />
                    </div>
                  ))}
                  {sessionsHasMore && (
                    <div ref={loadMoreSentinelRef} className="load-more-sentinel" style={{ height: 1, visibility: 'hidden' }} />
                  )}
                  {sessionsLoading && (
                    <div className="load-more-loading">
                      <Spin size="small" />
                    </div>
                  )}
                </>
              )}
            </div>
          </div>
        )}
      </aside>

      {/* Main Content */}
      <main className="main-content">
        {/* Header Bar */}
        <header className="header-bar">
          <div className="header-left">
            {isMobile && (
              <Button
                type="text"
                className="mobile-menu-btn"
                icon={<MenuUnfoldOutlined />}
                onClick={toggleMobileSidebar}
                aria-label="打开菜单"
              />
            )}
            <div className="header-logo">
              <img src={logo} alt="NAS AI Logo" className="header-logo-img" />
              <span className="header-logo-text">NAS AI</span>
            </div>
          </div>
          <div className="header-right">
            <span className="header-version">v{typeof __APP_VERSION__ !== 'undefined' ? __APP_VERSION__ : '1.0.0'}</span>
            <Dropdown
              menu={{
                items: [
                  {
                    key: 'resource',
                    icon: <MonitorOutlined />,
                    label: '资源监控',
                    onClick: openResourceModal,
                  },
                  {
                    key: 'avatar',
                    icon: <UserOutlined />,
                    label: '修改头像',
                    onClick: handleAvatarClick,
                  },
                  {
                    key: 'logout',
                    icon: <LogoutOutlined />,
                    label: '退出登录',
                    onClick: handleLogout,
                  },
                ],
              }}
              trigger={['hover']}
            >
              <div className="user-info">
                <input
                  ref={avatarInputRef}
                  type="file"
                  accept="image/png,image/jpeg,image/jpg,image/gif,image/webp"
                  onChange={handleAvatarChange}
                  style={{ display: 'none' }}
                />
                <div className="user-avatar">
                  <img
                    src={user?.avatar_url || '/default-user-avatar.png'}
                    alt=""
                    className="user-avatar-img"
                  />
                </div>
                <span className="user-name">{user?.username || 'User'}</span>
              </div>
            </Dropdown>
            <ThemeToggle />
          </div>
        </header>

        <Modal
          title="资源监控"
          open={resourceModalVisible}
          onCancel={() => setResourceModalVisible(false)}
          footer={null}
          width={420}
        >
          {resourceLoading ? (
            <div style={{ textAlign: 'center', padding: '32px 0' }}>
              <Spin size="large" />
            </div>
          ) : resourceStats ? (
            <div style={{ padding: '8px 0' }}>
              <div style={{ marginBottom: 20 }}>
                <div style={{ marginBottom: 8, fontWeight: 500 }}>系统内存</div>
                <Progress percent={resourceStats.memory?.percent ?? 0} status="active" />
                <div style={{ marginTop: 6, fontSize: 12, color: 'var(--text-secondary)' }}>
                  {formatBytes(resourceStats.memory?.used)} / {formatBytes(resourceStats.memory?.total)}
                  {' · 可用 '}{formatBytes(resourceStats.memory?.available)}
                </div>
              </div>
              <div style={{ marginBottom: 20 }}>
                <div style={{ marginBottom: 8, fontWeight: 500 }}>系统 CPU</div>
                <Progress percent={resourceStats.cpu?.system_percent ?? 0} status="active" />
              </div>
              <div style={{ marginBottom: 8 }}>
                <div style={{ marginBottom: 8, fontWeight: 500 }}>当前项目占用</div>
                <div style={{ display: 'flex', gap: 24, flexWrap: 'wrap' }}>
                  <div>
                    <span style={{ fontSize: 12, color: 'var(--text-secondary)' }}>内存：</span>
                    <span>{formatBytes(resourceStats.process?.memory_rss)}</span>
                  </div>
                  <div>
                    <span style={{ fontSize: 12, color: 'var(--text-secondary)' }}>CPU：</span>
                    <span>{resourceStats.process?.cpu_percent ?? 0}%</span>
                  </div>
                </div>
              </div>
            </div>
          ) : null}
        </Modal>

        <div className="content-wrapper">
          <div className="content-inner">
            <Outlet />
          </div>
        </div>
      </main>
    </div>
  )
}

export default Dashboard
