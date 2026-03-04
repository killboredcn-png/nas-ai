const API_BASE = 'http://localhost:18123/api'

/**
 * 通用请求处理函数
 * @param {string} url - 请求 URL
 * @param {object} options - fetch 选项
 * @returns {Promise<any>} 响应数据
 */
async function request(url, options = {}) {
  const defaultOptions = {
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
    },
  }

  const response = await fetch(url, { ...defaultOptions, ...options })
  const data = await response.json()

  if (!response.ok) {
    throw new Error(data.error || '请求失败')
  }

  return data
}

/**
 * 认证相关 API
 */
export const authAPI = {
  /**
   * 登录
   * @param {string} username - 用户名
   * @param {string} password - 密码
   */
  login: (username, password) =>
    request(`${API_BASE}/auth/login`, {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    }),

  /**
   * 检查登录状态
   */
  check: () => request(`${API_BASE}/auth/check`),

  /**
   * 登出
   */
  logout: () => request(`${API_BASE}/auth/logout`, { method: 'POST' }),
}

/**
 * 模型管理相关 API
 */
export const modelsAPI = {
  /**
   * 获取模型列表
   */
  getAll: () => request(`${API_BASE}/models`),

  /**
   * 创建模型
   * @param {object} data - 模型数据
   */
  create: (data) =>
    request(`${API_BASE}/models`, {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  /**
   * 更新模型
   * @param {number} id - 模型 ID
   * @param {object} data - 模型数据
   */
  update: (id, data) =>
    request(`${API_BASE}/models/${id}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),

  /**
   * 删除模型
   * @param {number} id - 模型 ID
   */
  delete: (id) => request(`${API_BASE}/models/${id}`, { method: 'DELETE' }),

  /**
   * 激活模型
   * @param {number} id - 模型 ID
   */
  activate: (id) => request(`${API_BASE}/models/${id}/activate`, { method: 'POST' }),

  /**
   * 测试模型连接
   * @param {number} id - 模型 ID
   */
  test: (id) => request(`${API_BASE}/models/${id}/test`, { method: 'POST' }),
}

/**
 * 聊天相关 API
 */
export const chatAPI = {
  /**
   * 获取聊天历史
   * @param {number} modelId - 模型 ID
   */
  getMessages: (modelId) => request(`${API_BASE}/chat/${modelId}`),

  /**
   * 发送消息
   * @param {number} modelId - 模型 ID
   * @param {string} message - 消息内容
   */
  send: (modelId, message) =>
    request(`${API_BASE}/chat/${modelId}`, {
      method: 'POST',
      body: JSON.stringify({ message }),
    }),

  /**
   * 清空聊天历史
   * @param {number} modelId - 模型 ID
   */
  clear: (modelId) => request(`${API_BASE}/chat/${modelId}/clear`, { method: 'POST' }),
}
