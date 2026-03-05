import { io } from 'socket.io-client'

// 使用相对 URL，通过 Vite 代理连接到后端
const API_BASE = window.location.origin

// 直接连接后端地址
// const API_BASE = 'http://localhost:18123'

class WebSocketService {
  constructor() {
    this.socket = null
    this.connected = false
    this.reconnectAttempts = 0
    this.maxReconnectAttempts = 5
    this.listeners = {}
    this.pingInterval = null
  }

  /**
   * 连接 WebSocket 服务器
   */
  connect() {
    return new Promise((resolve, reject) => {
      if (this.socket?.connected) {
        console.log('[WebSocket] 已连接，跳过')
        resolve(this.socket)
        return
      }

      console.log('[WebSocket] 开始连接...')
      console.log('[WebSocket] 连接地址:', API_BASE)

      // 尝试使用 polling 先建立连接，再升级到 websocket
      this.socket = io(API_BASE, {
        path: '/socket.io',
        transports: ['polling', 'websocket'],
        reconnection: true,
        reconnectionDelay: 1000,
        reconnectionDelayMax: 5000,
        reconnectionAttempts: this.maxReconnectAttempts,
        timeout: 20000,
        autoConnect: true,
        withCredentials: true,
        forceNew: true,
        reconnectionDelayStep: 1000,
        auth: {}
      })

      // 连接成功
      this.socket.on('connect', () => {
        this.connected = true
        this.reconnectAttempts = 0
        console.log('[WebSocket] 连接成功，SID:', this.socket.id)
        this.emit('connected', this.socket.id)
        
        // 启动心跳
        this.startHeartbeat()
        
        resolve(this.socket)
      })

      // 连接错误
      this.socket.on('connect_error', (error) => {
        console.error('[WebSocket] 连接错误:', error)
        console.error('[WebSocket] 错误详情:', {
          message: error.message,
          type: error.type,
          description: error.description
        })
        this.connected = false
        this.emit('error', { message: '连接失败', error })
        reject(error)
      })

      // 断开连接
      this.socket.on('disconnect', (reason) => {
        console.log('[WebSocket] 断开连接，原因:', reason)
        this.connected = false
        this.stopHeartbeat()
        this.emit('disconnected', { reason })
        
        // 清理资源，避免EPIPE错误
        if (this.socket) {
          this.socket.removeAllListeners(['disconnect', 'connect_error'])
        }
      })
      
      // 连接超时
      this.socket.on('connect_timeout', (timeout) => {
        console.error('[WebSocket] 连接超时:', timeout)
        this.connected = false
        this.emit('error', { message: '连接超时' })
        reject(new Error('连接超时'))
      })
      
      // 传输错误
      this.socket.on('transport_error', (error) => {
        console.error('[WebSocket] 传输错误:', error)
        this.connected = false
        this.emit('error', { message: '传输错误', error })
      })

      // 重连中
      this.socket.on('reconnecting', (attemptNumber) => {
        console.log('[WebSocket] 重连中，尝试次数:', attemptNumber)
        this.emit('reconnecting', { attemptNumber })
      })

      // 重连成功
      this.socket.on('reconnect', () => {
        console.log('[WebSocket] 重连成功')
        this.connected = true
        this.emit('reconnected')
      })

      // 重连失败
      this.socket.on('reconnect_failed', () => {
        console.error('[WebSocket] 重连失败')
        this.connected = false
        this.emit('error', { message: '重连失败' })
      })

      // 服务器消息
      this.socket.on('chat:message', (data) => {
        console.log('[WebSocket] 收到消息:', data)
        this.emit('message', data)
      })

      // 消息已保存
      this.socket.on('message:saved', (data) => {
        console.log('[WebSocket] 消息已保存:', data)
        this.emit('message:saved', data)
      })

      // 响应开始
      this.socket.on('response:start', (data) => {
        console.log('[WebSocket] 响应开始:', data)
        this.emit('response:start', data)
      })

      // 响应片段（流式）
      this.socket.on('response:chunk', (data) => {
        this.emit('response:chunk', data)
      })

      // 响应完成
      this.socket.on('response:complete', (data) => {
        console.log('[WebSocket] 响应完成:', data)
        this.emit('response:complete', data)
      })

      // 工具调用
      this.socket.on('tool:call', (data) => {
        console.log('[WebSocket] 工具调用:', data)
        this.emit('tool:call', data)
      })
      
      // 工具执行完成
      this.socket.on('tool:executed', (data) => {
        console.log('[WebSocket] 工具执行完成:', data)
        this.emit('tool:executed', data)
      })

      // 错误
      this.socket.on('error', (data) => {
        console.error('[WebSocket] 错误:', data)
        this.emit('error', data)
      })

      // 心跳响应
      this.socket.on('pong', (data) => {
        this.emit('pong', data)
      })
    })
  }

  /**
   * 断开连接
   */
  disconnect() {
    this.stopHeartbeat()
    if (this.socket) {
      this.socket.removeAllListeners()
      this.socket.close()
      this.socket = null
      this.connected = false
      console.log('[WebSocket] 已断开')
    }
  }
  
  /**
   * 处理连接错误
   */
  handleConnectionError(error) {
    console.error('[WebSocket] 连接错误:', error)
    this.connected = false
    this.emit('error', { message: '连接失败', error })
    
    // 尝试重新连接
    this.reconnect()
  }
  
  /**
   * 重新连接
   */
  reconnect() {
    if (this.reconnectAttempts < this.maxReconnectAttempts) {
      this.reconnectAttempts++
      console.log(`[WebSocket] 尝试重新连接，第 ${this.reconnectAttempts} 次`)
      
      setTimeout(() => {
        this.connect()
      }, this.reconnectAttempts * 1000)
    } else {
      console.error('[WebSocket] 重连失败，已达到最大尝试次数')
      this.emit('error', { message: '重连失败，已达到最大尝试次数' })
    }
  }

  /**
   * 发送消息
   */
  sendMessage(modelId, message, sessionId = null) {
    if (!this.socket?.connected) {
      throw new Error('WebSocket 未连接')
    }
    console.log('[WebSocket] 发送消息:', { model_id: modelId, message: message.substring(0, 50) + '...', session_id: sessionId })
    this.socket.emit('chat:message', {
      model_id: modelId,
      message,
      session_id: sessionId
    })
  }

  /**
   * 发送工具执行结果
   */
  sendToolResult(callId, toolName, result, sessionId, success = true) {
    if (!this.socket?.connected) {
      throw new Error('WebSocket 未连接')
    }
    console.log('[WebSocket] 发送工具结果:', { call_id: callId, tool_name: toolName, success })
    this.socket.emit('tool:result', {
      call_id: callId,
      tool_name: toolName,
      result,
      success,
      session_id: sessionId
    })
  }

  /**
   * 发送用户确认结果
   */
  sendUserConfirmationResult(callId, sessionId, confirmed) {
    if (!this.socket?.connected) {
      throw new Error('WebSocket 未连接')
    }
    console.log('[WebSocket] 发送用户确认结果:', { call_id: callId, confirmed })
    this.socket.emit('tool:result', {
      call_id: callId,
      tool_name: 'user_confirmation',
      result: { confirmed, message: confirmed ? '用户已确认' : '用户已拒绝' },
      success: true,
      session_id: sessionId
    })
  }

  /**
   * 发送心跳
   */
  ping() {
    if (this.socket?.connected) {
      this.socket.emit('ping')
    }
  }

  /**
   * 启动心跳
   */
  startHeartbeat() {
    this.stopHeartbeat()
    this.pingInterval = setInterval(() => {
      this.ping()
    }, 30000)
    console.log('[WebSocket] 心跳已启动')
  }

  /**
   * 停止心跳
   */
  stopHeartbeat() {
    if (this.pingInterval) {
      clearInterval(this.pingInterval)
      this.pingInterval = null
      console.log('[WebSocket] 心跳已停止')
    }
  }

  /**
   * 注册事件监听器
   */
  on(event, callback) {
    if (!this.listeners[event]) {
      this.listeners[event] = []
    }
    this.listeners[event].push(callback)
    return () => this.off(event, callback)
  }

  /**
   * 移除事件监听器
   */
  off(event, callback) {
    if (this.listeners[event]) {
      this.listeners[event] = this.listeners[event].filter(cb => cb !== callback)
    }
  }

  /**
   * 清除所有监听器
   */
  clearListeners() {
    this.listeners = {}
  }

  /**
   * 触发事件
   */
  emit(event, data) {
    if (this.listeners[event]) {
      this.listeners[event].forEach(callback => {
        try {
          callback(data)
        } catch (err) {
          console.error(`[WebSocket] 事件回调错误 [${event}]:`, err)
        }
      })
    }
  }

  /**
   * 获取连接状态
   */
  isConnected() {
    return this.connected && this.socket?.connected
  }

  /**
   * 获取 Socket ID
   */
  getSid() {
    return this.socket?.id || null
  }
}

// 导出单例
export const wsService = new WebSocketService()
