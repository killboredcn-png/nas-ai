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
   * 切换模型（激活并获取历史）
   * @param {number} id - 模型 ID
   */
  switch: (id) => request(`${API_BASE}/models/${id}/switch`, { method: 'POST' }),

  /**
   * 测试模型连接
   * @param {number} id - 模型 ID
   */
  test: (id) => request(`${API_BASE}/models/${id}/test`, { method: 'POST' }),
}

/**
 * 聊天相关 API (HTTP 备用接口)
 */
export const chatAPI = {
  /**
   * 获取所有会话列表
   */
  getSessions: () => request(`${API_BASE}/chat/sessions`),

  /**
   * 创建新会话
   * @param {number} modelId - 模型 ID
   * @param {string} title - 会话标题（可选）
   */
  createSession: (modelId, title = '') =>
    request(`${API_BASE}/chat/session`, {
      method: 'POST',
      body: JSON.stringify({ model_id: modelId, title }),
    }),

  /**
   * 获取会话的聊天历史
   * @param {number} sessionId - 会话 ID
   */
  getSessionMessages: (sessionId) => request(`${API_BASE}/chat/session/${sessionId}`),

  /**
   * 获取聊天历史（兼容旧接口，获取最新会话）
   * @param {number} modelId - 模型 ID
   */
  getMessages: (modelId) => request(`${API_BASE}/chat/${modelId}`),

  /**
   * 发送消息 (HTTP 方式，备用)
   * @param {number} modelId - 模型 ID
   * @param {string} message - 消息内容
   * @param {number} sessionId - 会话 ID（可选）
   */
  send: (modelId, message, sessionId = null) =>
    request(`${API_BASE}/chat/${modelId}`, {
      method: 'POST',
      body: JSON.stringify({ message, session_id: sessionId }),
    }),

  /**
   * 删除会话
   * @param {number} sessionId - 会话 ID
   */
  deleteSession: (sessionId) =>
    request(`${API_BASE}/chat/session/${sessionId}`, { method: 'DELETE' }),
}

/**
 * 工具相关 API
 */
export const toolsAPI = {
  /**
   * 获取所有工具列表
   */
  getAll: () => request(`${API_BASE}/tools`),

  /**
   * 获取可用工具
   */
  getAvailable: () => request(`${API_BASE}/tools/available`),

  /**
   * 执行工具
   * @param {string} toolName - 工具名称
   * @param {object} params - 工具参数
   */
  execute: (toolName, params) =>
    request(`${API_BASE}/tools/execute`, {
      method: 'POST',
      body: JSON.stringify({ tool_name: toolName, params }),
    }),

  /**
   * 初始化工具
   */
  init: () => request(`${API_BASE}/tools/init`, { method: 'POST' }),

  /**
   * 切换工具状态
   * @param {number} toolId - 工具 ID
   */
  toggle: (toolId) => request(`${API_BASE}/tools/${toolId}/toggle`, { method: 'POST' }),

  /**
   * 设置工具为常用/不常用
   * @param {number} toolId - 工具 ID
   * @param {boolean} isFrequent - 是否常用
   */
  setFrequent: (toolId, isFrequent) =>
    request(`${API_BASE}/tools/${toolId}/frequent`, {
      method: 'POST',
      body: JSON.stringify({ is_frequent: isFrequent }),
    }),

  /**
   * 同步工具到向量数据库
   */
  sync: () => request(`${API_BASE}/tools/sync`, { method: 'POST' }),
}

/**
 * 知识库相关 API
 */
export const knowledgeAPI = {
  /**
   * 获取所有知识列表
   */
  getAll: (category = null) => {
    const url = category ?
      `${API_BASE}/knowledge?category=${encodeURIComponent(category)}` :
      `${API_BASE}/knowledge`
    return request(url)
  },

  /**
   * 获取单条知识
   * @param {number} id - 知识 ID
   */
  getOne: (id) => request(`${API_BASE}/knowledge/${id}`),

  /**
   * 搜索知识
   * @param {string} query - 搜索关键词
   * @param {number} limit - 返回数量限制
   * @param {string} category - 分类过滤
   */
  search: (query, limit = 5, category = null) => {
    let url = `${API_BASE}/knowledge/search?q=${encodeURIComponent(query)}&limit=${limit}`
    if (category) {
      url += `&category=${encodeURIComponent(category)}`
    }
    return request(url)
  },

  /**
   * 创建知识
   * @param {object} data - 知识数据
   */
  create: (data) =>
    request(`${API_BASE}/knowledge`, {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  /**
   * 更新知识
   * @param {number} id - 知识 ID
   * @param {object} data - 知识数据
   */
  update: (id, data) =>
    request(`${API_BASE}/knowledge/${id}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),

  /**
   * 删除知识
   * @param {number} id - 知识 ID
   */
  delete: (id) => request(`${API_BASE}/knowledge/${id}`, { method: 'DELETE' }),

  /**
   * 切换知识状态
   * @param {number} knowledgeId - 知识 ID
   */
  toggle: (knowledgeId) =>
    request(`${API_BASE}/knowledge/${knowledgeId}/toggle`, { method: 'POST' }),

  /**
   * 同步知识到向量数据库
   */
  sync: () => request(`${API_BASE}/knowledge/sync`, { method: 'POST' }),
}
