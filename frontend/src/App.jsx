import { useState, useEffect } from 'react'
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { ConfigProvider, theme } from 'antd'
import Login from './pages/login'
import ModelManager from './pages/modelManager'
import Chat from './pages/chat'
import KnowledgeBaseManager from './pages/knowledgeBaseManager'
import TaskConfig from './pages/taskConfig'
import SkillManager from './pages/skillManager'
import ChatToolConfig from './pages/chatToolConfig'
import Dashboard from './components/Dashboard'
import { authAPI } from './api'
import { useTheme } from './context/ThemeContext'
import './styles/App.css'

function AppContent() {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)
  const { theme: themeMode } = useTheme()

  useEffect(() => {
    checkAuth()
  }, [])

  const checkAuth = async () => {
    try {
      const data = await authAPI.check()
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

  const handleLogout = () => {
    setUser(null)
  }

  if (loading) {
    return (
      <div className="loading-container">
        <div className="loading-spinner"></div>
      </div>
    )
  }

  return (
    <div className="app-container">
      <Routes>
        <Route 
          path="/login" 
          element={
            user ? 
              <Navigate to="/chat" replace /> : 
              <Login onLogin={handleLogin} />
          } 
        />
        <Route
          path="/"
          element={
            user ?
              <Dashboard user={user} onLogout={handleLogout} onUserUpdate={setUser} /> :
              <Navigate to="/login" replace />
          }
        >
          <Route index element={<Navigate to="/chat" replace />} />
          <Route path="chat" element={<Chat />} />
          <Route path="models" element={<ModelManager />} />
          <Route path="knowledge-base" element={<KnowledgeBaseManager />} />
          <Route path="tasks" element={<TaskConfig />} />
          <Route path="skills" element={<SkillManager />} />
          <Route path="chat-tools" element={<ChatToolConfig />} />
        </Route>
      </Routes>
    </div>
  )
}

function App() {
  const { theme: themeMode } = useTheme()

  const isDark = themeMode === 'dark' ||
    (themeMode === 'system' && window.matchMedia('(prefers-color-scheme: dark)').matches)

  return (
    <BrowserRouter>
      <ConfigProvider
        theme={{
          algorithm: isDark ? theme.darkAlgorithm : theme.defaultAlgorithm,
          token: {
            colorPrimary: '#10a37f',
            borderRadius: 8,
          },
        }}
      >
        <AppContent />
      </ConfigProvider>
    </BrowserRouter>
  )
}

export default App
