import { useState, useEffect } from 'react'
import { wsService } from '../utils/websocket'
import './ConnectionStatus.css'

/**
 * WebSocket 连接状态指示器
 */
export default function ConnectionStatus() {
  const [connected, setConnected] = useState(wsService.isConnected())
  const [reconnectCount, setReconnectCount] = useState(0)

  useEffect(() => {
    const handleConnected = () => {
      setConnected(true)
      setReconnectCount(0)
    }

    const handleDisconnected = () => {
      setConnected(false)
    }

    const handleError = (data) => {
      console.error('[ConnectionStatus] 错误:', data)
    }

    wsService.on('connected', handleConnected)
    wsService.on('disconnected', handleDisconnected)
    wsService.on('error', handleError)

    return () => {
      wsService.off('connected', handleConnected)
      wsService.off('disconnected', handleDisconnected)
      wsService.off('error', handleError)
    }
  }, [])

  // 心跳检测（每 30 秒）
  useEffect(() => {
    const interval = setInterval(() => {
      if (connected) {
        wsService.ping()
      }
    }, 30000)

    return () => clearInterval(interval)
  }, [connected])

  return (
    <div className={`connection-status ${connected ? 'connected' : 'disconnected'}`}>
      <span className="status-indicator"></span>
      <span className="status-text">
        {connected ? '已连接' : '连接中...'}
      </span>
    </div>
  )
}
