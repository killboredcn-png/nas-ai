import { useState, useEffect } from 'react'
import Login from './Login'
import ModelManager from './ModelManager'
import Chat from './Chat'
import './App.css'

function App() {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)
  const [currentPage, setCurrentPage] = useState('chat')

  useEffect(() => {
    checkAuth()
  }, [])

  const checkAuth = async () => {
    try {
      const response = await fetch('http://localhost:18123/api/auth/check', {
        credentials: 'include',
      })
      const data = await response.json()
      if (data.authenticated) {
        setUser(data.user)
      }
    } catch (err) {
      console.error('检查登录状态失败:', err)
    } finally {
      setLoading(false)
    }
  }

  const handleLogin = (loggedInUser) => {
    setUser(loggedInUser)
  }

  const handleLogout = async () => {
    try {
      await fetch('http://localhost:18123/api/auth/logout', {
        method: 'POST',
        credentials: 'include',
      })
    } catch (err) {
      console.error('登出失败:', err)
    }
    setUser(null)
  }

  const renderPage = () => {
    switch (currentPage) {
      case 'models':
        return <ModelManager onNavigate={setCurrentPage} />
      case 'chat':
        return <Chat onNavigate={setCurrentPage} />
      default:
        return <Chat onNavigate={setCurrentPage} />
    }
  }

  if (loading) {
    return (
      <div className="loading-container">
        <div className="loading-spinner"></div>
      </div>
    )
  }

  if (!user) {
    return <Login onLogin={handleLogin} />
  }

  return (
    <div className="app-container">
      <header className="app-header">
        <div className="header-left">
          <svg className="header-logo" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
            <path d="M12 2L2 7L12 12L22 7L12 2Z" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
            <path d="M2 17L12 22L22 17" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
            <path d="M2 12L12 17L22 12" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
          </svg>
          <h1>NAS AI</h1>
        </div>
        <nav className="app-nav">
          <button 
            className={`nav-btn ${currentPage === 'chat' ? 'active' : ''}`}
            onClick={() => setCurrentPage('chat')}
          >
            💬 聊天
          </button>
          <button 
            className={`nav-btn ${currentPage === 'models' ? 'active' : ''}`}
            onClick={() => setCurrentPage('models')}
          >
            ⚙️ 模型配置
          </button>
        </nav>
        <div className="header-right">
          <span className="user-name">欢迎，{user.username}</span>
          <button className="logout-button" onClick={handleLogout}>
            登出
          </button>
        </div>
      </header>
      
      <main className="app-main">
        {renderPage()}
      </main>
    </div>
  )
}

export default App
