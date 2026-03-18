// 使用相对路径，通过 Vite 代理访问后端
const API_BASE = '/api'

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

  /**
   * 上传用户头像
   * @param {File} file - 头像文件
   */
  uploadAvatar: async (file) => {
    const formData = new FormData()
    formData.append('avatar', file)
    const res = await fetch(`${API_BASE}/auth/avatar`, {
      method: 'POST',
      credentials: 'include',
      body: formData,
    })
    const data = await res.json()
    if (!res.ok) throw new Error(data.error || '上传失败')
    return data
  },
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
   * 获取当前激活的模型（POST/GET 接口，作为模型状态唯一来源）
   */
  getActive: () => request(`${API_BASE}/models/active`),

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

  /**
   * 上传模型头像
   * @param {number} id - 模型 ID
   * @param {File} file - 头像文件
   */
  uploadAvatar: async (id, file) => {
    const formData = new FormData()
    formData.append('avatar', file)
    const res = await fetch(`${API_BASE}/models/${id}/avatar`, {
      method: 'POST',
      credentials: 'include',
      body: formData,
    })
    const data = await res.json()
    if (!res.ok) throw new Error(data.error || '上传失败')
    return data
  },
}

/**
 * 聊天相关 API (HTTP 备用接口)
 */
export const chatAPI = {
  /**
   * 获取会话列表（分页）
   * @param {number} [limit=20] - 每页数量
   * @param {number} [offset=0] - 偏移量
   */
  getSessions: (limit = 20, offset = 0) =>
    request(`${API_BASE}/chat/sessions?limit=${limit}&offset=${offset}`),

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
   * 删除会话
   * @param {number} sessionId - 会话 ID
   */
  deleteSession: (sessionId) =>
    request(`${API_BASE}/chat/session/${sessionId}`, { method: 'DELETE' }),

  /**
   * 清空所有历史会话
   */
  clearAllSessions: () =>
    request(`${API_BASE}/chat/sessions`, { method: 'DELETE' }),
}

/**
 * 技能管理相关 API
 */
export const skillsAPI = {
  /**
   * 获取技能列表（含下属工具、配置 schema 和当前配置）
   */
  getAll: () => request(`${API_BASE}/skills`),

  /**
   * 更新技能（含 config 配置）
   * @param {number} id - 技能 ID
   * @param {object} data - 更新数据，如 { config: { server_url: '...', api_key: '...' } }
   */
  update: (id, data) =>
    request(`${API_BASE}/skills/${id}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),
}

/**
 * 工具管理相关 API（兼容）
 */
export const toolsAPI = {
  getAll: () => request(`${API_BASE}/tools`),
  update: (id, data) =>
    request(`${API_BASE}/tools/${id}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),
}

/**
 * 聊天工具配置 API（企业微信等）
 */
export const chatToolsAPI = {
  getAll: () => request(`${API_BASE}/chat-tools`),
  create: (data) =>
    request(`${API_BASE}/chat-tools`, {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  update: (id, data) =>
    request(`${API_BASE}/chat-tools/${id}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),
  delete: (id) => request(`${API_BASE}/chat-tools/${id}`, { method: 'DELETE' }),

  /**
   * 测试接收能力（凭证验证）
   * @param {object} params - { tool_id?, platform?, config? }
   */
  testReceive: (params) =>
    request(`${API_BASE}/chat-tools/test-receive`, {
      method: 'POST',
      body: JSON.stringify(params),
    }),

  /**
   * 测试发送能力
   * @param {object} params - { tool_id?, platform?, config?, receive_id, receive_id_type? }
   */
  testSend: (params) =>
    request(`${API_BASE}/chat-tools/test-send`, {
      method: 'POST',
      body: JSON.stringify(params),
    }),

  /**
   * 开始飞书测试：等待用户发消息，收到后自动回复
   * @param {object} params - { tool_id?, platform?, config? }
   */
  testFeishuStart: (params) =>
    request(`${API_BASE}/chat-tools/test-feishu-start`, {
      method: 'POST',
      body: JSON.stringify(params),
    }),

  /**
   * 获取飞书测试状态
   * @param {string} sessionId - 会话 ID
   */
  testFeishuStatus: (sessionId) =>
    request(`${API_BASE}/chat-tools/test-feishu-status/${sessionId}`),

  /**
   * 获取飞书连接就绪状态，用于区分「启用中」/「已启用」
   * @returns {Promise<{success: boolean, data: Record<number, boolean>}>}
   */
  getFeishuConnectionStatus: () =>
    request(`${API_BASE}/chat-tools/feishu-connection-status`),

  /**
   * 停止飞书测试（终止 WebSocket 子进程）
   * @param {string} sessionId - 会话 ID
   */
  testFeishuStop: (sessionId) =>
    request(`${API_BASE}/chat-tools/test-feishu-stop`, {
      method: 'POST',
      body: JSON.stringify({ session_id: sessionId }),
    }),

  /**
   * 获取聊天工具会话列表
   */
  getSessions: () => request(`${API_BASE}/chat-tools/sessions`),

  /**
   * 获取聊天工具会话的消息
   * @param {number} sessionId - 聊天工具会话 ID
   */
  getSessionMessages: (sessionId) =>
    request(`${API_BASE}/chat-tools/session/${sessionId}`),

  /**
   * 删除聊天工具会话
   * @param {number} sessionId - 聊天工具会话 ID
   */
  deleteSession: (sessionId) =>
    request(`${API_BASE}/chat-tools/session/${sessionId}`, {
      method: 'DELETE',
    }),

  /**
   * 清空所有聊天工具会话
   */
  clearAllSessions: () =>
    request(`${API_BASE}/chat-tools/sessions`, { method: 'DELETE' }),

  /**
   * 获取聊天工具用户列表
   * @param {number} toolId - 聊天工具 ID
   */
  getUsers: (toolId) => request(`${API_BASE}/chat-tools/${toolId}/users`),

  /**
   * 添加聊天工具用户（收到消息时记录）
   * @param {number} toolId - 聊天工具 ID
   * @param {object} user - { platform_user_id, platform_user_name?, platform? }
   */
  addUser: (toolId, user) =>
    request(`${API_BASE}/chat-tools/${toolId}/users`, {
      method: 'POST',
      body: JSON.stringify(user),
    }),

  /**
   * 更新聊天工具用户（如 can_notify）
   * @param {number} toolId - 聊天工具 ID
   * @param {number} userId - 用户 ID
   * @param {object} data - { can_notify? }
   */
  updateUser: (toolId, userId, data) =>
    request(`${API_BASE}/chat-tools/${toolId}/users/${userId}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),

  /**
   * 删除聊天工具用户
   * @param {number} toolId - 聊天工具 ID
   * @param {number} userId - 用户 ID
   */
  deleteUser: (toolId, userId) =>
    request(`${API_BASE}/chat-tools/${toolId}/users/${userId}`, {
      method: 'DELETE',
    }),
}

/**
 * 计划任务 API
 */
export const planTasksAPI = {
  getAll: () => request(`${API_BASE}/plan-tasks`),
  /** 解析 cron 表达式，返回可读的执行时间展示 */
  parseSchedule: (cronExpression, runOnce) =>
    request(
      `${API_BASE}/plan-tasks/parse-schedule?cron_expression=${encodeURIComponent(cronExpression || '')}&run_once=${runOnce ? 'true' : 'false'}`
    ),
  create: (data) =>
    request(`${API_BASE}/plan-tasks`, {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  update: (id, data) =>
    request(`${API_BASE}/plan-tasks/${id}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),
  delete: (id) =>
    request(`${API_BASE}/plan-tasks/${id}`, { method: 'DELETE' }),
  run: (id) =>
    request(`${API_BASE}/plan-tasks/${id}/run`, { method: 'POST' }),
}

export const getSkills = skillsAPI.getAll

/**
 * 知识库相关 API（soul、rules、短期记忆、长期记忆、系统上下文）
 */
export const knowledgeAPI = {
  /** 获取 workspace 文件列表 */
  getWorkspaceFiles: () => request(`${API_BASE}/knowledge/workspace_files`),

  /** 获取 AI 身份配置 (soul.md)，含 ai_name */
  getSoul: () => request(`${API_BASE}/knowledge/soul`),

  /** 获取 workspace 文件内容 */
  getWorkspaceFile: (path) =>
    request(`${API_BASE}/knowledge/workspace_file?path=${encodeURIComponent(path)}`),

  /** 更新 workspace 文件内容 */
  updateWorkspaceFile: (path, content) =>
    request(`${API_BASE}/knowledge/workspace_file`, {
      method: 'PUT',
      body: JSON.stringify({ path, content: content ?? '' }),
    }),

  /** 获取最近几条长期记忆，返回 markdown 文档 */
  getLongTermMemories: (limit = 10) =>
    request(`${API_BASE}/knowledge/long_term_memories?limit=${limit}`),

  /** 搜索长期记忆（关键字、时间范围），返回 markdown 文档 */
  searchLongTermMemories: (params) => {
    const searchParams = new URLSearchParams()
    if (params?.keyword) searchParams.set('keyword', params.keyword)
    if (params?.start_date) searchParams.set('start_date', params.start_date)
    if (params?.end_date) searchParams.set('end_date', params.end_date)
    searchParams.set('limit', params?.limit ?? 50)
    return request(`${API_BASE}/knowledge/long_term_memories/search?${searchParams}`)
  },

  /** 获取长期记忆列表（含搜索），返回结构化数据 */
  getLongTermMemoriesList: (params) => {
    const searchParams = new URLSearchParams()
    if (params?.keyword) searchParams.set('keyword', params.keyword)
    if (params?.start_date) searchParams.set('start_date', params.start_date)
    if (params?.end_date) searchParams.set('end_date', params.end_date)
    searchParams.set('limit', params?.limit ?? 50)
    return request(`${API_BASE}/knowledge/long_term_memories/list?${searchParams}`)
  },

  /** 获取单条长期记忆 */
  getLongTermMemory: (id) =>
    request(`${API_BASE}/knowledge/long_term_memories/${id}`),

  /** 更新长期记忆 */
  updateLongTermMemory: (id, data) =>
    request(`${API_BASE}/knowledge/long_term_memories/${id}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),

  /** 新增长期记忆（含 title 分类） */
  createLongTermMemory: (data) =>
    request(`${API_BASE}/knowledge/long_term_memories`, {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  /** 删除长期记忆 */
  deleteLongTermMemory: (id) =>
    request(`${API_BASE}/knowledge/long_term_memories/${id}`, { method: 'DELETE' }),

  /** 获取系统上下文列表 */
  getContexts: () => request(`${API_BASE}/knowledge/contexts`),

  /** 创建系统上下文 */
  createContext: (data) =>
    request(`${API_BASE}/knowledge/contexts`, {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  /** 更新系统上下文 */
  updateContext: (id, data) =>
    request(`${API_BASE}/knowledge/contexts/${id}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),

  /** 删除系统上下文 */
  deleteContext: (id) =>
    request(`${API_BASE}/knowledge/contexts/${id}`, { method: 'DELETE' }),

  /** 切换系统上下文启用状态 */
  toggleContext: (id) =>
    request(`${API_BASE}/knowledge/contexts/${id}/toggle`, { method: 'POST' }),
}

/**
 * 系统资源监控 API
 */
export const systemAPI = {
  /** 获取系统资源占用（内存、CPU） */
  getStats: () => request(`${API_BASE}/system/stats`),
}
