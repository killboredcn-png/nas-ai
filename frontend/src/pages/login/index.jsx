import { useState } from 'react'
import { Button, Input, message } from 'antd'
import { UserOutlined, LockOutlined, RightOutlined } from '@ant-design/icons'
import './Login.css'
import { authAPI } from '../../api'

function Login({ onLogin }) {
  const [username] = useState('admin')
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(false)

  const handleSubmit = async () => {
    if (!password.trim()) {
      message.error('请输入密码')
      return
    }

    setLoading(true)
    try {
      const data = await authAPI.login(username, password)
      onLogin(data.user)
      message.success('登录成功')
    } catch (err) {
      message.error(err.message || '登录失败，请检查后端服务是否运行')
    } finally {
      setLoading(false)
    }
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter') {
      handleSubmit()
    }
  }

  return (
    <div className="login-container">
      <div className="login-background">
        <div className="gradient-orb orb-1"></div>
        <div className="gradient-orb orb-2"></div>
        <div className="gradient-orb orb-3"></div>
      </div>

      <div className="login-card">
        <div className="login-header">
          <div className="logo-container">
            <svg className="logo" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
              <path d="M12 2L2 7L12 12L22 7L12 2Z" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
              <path d="M2 17L12 22L22 17" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
              <path d="M2 12L12 17L22 12" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
            </svg>
          </div>
          <h1>NAS AI</h1>
          <p className="subtitle">智能存储管理系统</p>
        </div>

        <div className="login-form">
          <div className="form-group">
            <label>用户名</label>
            <Input
              size="large"
              value={username}
              disabled
              readOnly
              prefix={<UserOutlined />}
            />
          </div>

          <div className="form-group">
            <label>密码</label>
            <Input.Password
              size="large"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="请输入密码"
              prefix={<LockOutlined />}
            />
          </div>

          <Button
            type="primary"
            size="large"
            className="login-button"
            onClick={handleSubmit}
            loading={loading}
            icon={<RightOutlined />}
          >
            登录
          </Button>
        </div>

        <div className="login-footer">
          <p>© 2026 NAS AI. All rights reserved.</p>
        </div>
      </div>
    </div>
  )
}

export default Login
