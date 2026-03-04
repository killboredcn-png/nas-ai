import { useState } from 'react'
import { useNavigate, useLocation, Outlet } from 'react-router-dom'
import {
  MessageOutlined,
  SettingOutlined,
  DashboardOutlined,
  MenuFoldOutlined,
  MenuUnfoldOutlined,
  LogoutOutlined
} from '@ant-design/icons'
import { Button, Dropdown } from 'antd'
import ThemeToggle from './ThemeToggle'
import './Dashboard.css'
import { authAPI } from '../api'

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
    key: 'dashboard', 
    icon: <DashboardOutlined />, 
    label: '仪表盘',
    path: '/dashboard',
    disabled: true,
    tooltip: '即将推出'
  },
]

function Dashboard({ user, onLogout }) {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  const location = useLocation()
  const navigate = useNavigate()

  const getCurrentPageKey = () => {
    const pathname = location.pathname
    if (pathname.includes('chat')) return 'chat'
    if (pathname.includes('models')) return 'models'
    if (pathname.includes('dashboard')) return 'dashboard'
    return 'chat'
  }

  const handleMenuClick = (item) => {
    if (!item.disabled) {
      navigate(item.path)
    }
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

  return (
    <div className="dashboard-layout">
      {/* Sidebar */}
      <aside className={`sidebar ${sidebarCollapsed ? 'collapsed' : 'expanded'}`}>
        <div className="sidebar-header">
          <div className="logo">
            <span className="logo-icon">🤖</span>
            {!sidebarCollapsed && <span className="logo-text">NAS AI</span>}
          </div>
          <Button
            type="text"
            className="collapse-btn"
            icon={sidebarCollapsed ? <MenuUnfoldOutlined /> : <MenuFoldOutlined />}
            onClick={() => setSidebarCollapsed(!sidebarCollapsed)}
          />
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

        <div className="sidebar-footer">
          <div className="user-info">
            <div className="user-avatar">
              {user?.username?.charAt(0).toUpperCase() || 'U'}
            </div>
            {!sidebarCollapsed && (
              <div className="user-details">
                <div className="user-name">{user?.username || 'User'}</div>
              </div>
            )}
          </div>
          
          <div className="footer-actions">
            <div className="theme-toggle-wrapper">
              <ThemeToggle />
            </div>
            
            <Dropdown
              menu={{
                items: [
                  {
                    key: 'logout',
                    icon: <LogoutOutlined />,
                    label: '退出登录',
                    onClick: handleLogout,
                  },
                ],
              }}
              trigger={['click']}
            >
              <Button
                type="text"
                className="user-menu-btn"
                icon={<LogoutOutlined />}
              >
                {!sidebarCollapsed && '退出登录'}
              </Button>
            </Dropdown>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <main className="main-content">
        <div className="content-wrapper">
          <Outlet />
        </div>
      </main>
    </div>
  )
}

export default Dashboard
