/**
 * 工具调用展示工具
 * 将工具结果转为人类可读的简略信息，不直接渲染 JSON
 */

const TOOL_DISPLAY_NAMES = {
  chat_tool_list: '聊天工具列表',
  send_chat_tool_message: '发送消息',
  plan_task_list: '计划任务列表',
  plan_task_add: '新增计划任务',
  plan_task_update: '更新计划任务',
  plan_task_delete: '删除计划任务',
}

/**
 * 根据工具名和结果生成人类可读的简略展示文本
 * @param {string} toolName - 工具名
 * @param {any} result - 工具返回结果
 * @param {boolean} success - 是否成功
 * @returns {string} 简略可读文本
 */
export function formatToolResultForDisplay(toolName, result, success) {
  if (!success) {
    const err = result?.error ?? result
    return typeof err === 'string' ? err : '执行失败'
  }
  if (result == null) return '执行成功'
  if (typeof result === 'string') return result

  if (typeof result !== 'object') return String(result)

  // chat_tool_list
  if (toolName === 'chat_tool_list' && result.tools) {
    const n = result.tools.length
    if (n === 0) return '当前没有配置聊天工具'
    const platformLabels = { feishu: '飞书', wecom: '企业微信', dingtalk: '钉钉' }
    const items = result.tools.slice(0, 5).map(t =>
      `[${t.id}] ${t.name || '?'} (${platformLabels[t.platform] || t.platform}) ${t.is_active ? '启用' : '停用'}`
    )
    return `共 ${n} 个：${items.join('；')}${n > 5 ? '...' : ''}`
  }

  // send_chat_tool_message
  if (toolName === 'send_chat_tool_message') {
    const sent = result.sent_count ?? 0
    const failed = result.failed_count ?? 0
    return `成功 ${sent} 人，失败 ${failed} 人`
  }

  // plan_task_list
  if (toolName === 'plan_task_list' && result.tasks) {
    const n = result.tasks.length
    if (n === 0) return '当前没有计划任务'
    const typeLabels = { message: '向AI', notify_user: '向用户' }
    const items = result.tasks.slice(0, 5).map(t =>
      `[${t.id}] ${typeLabels[t.task_type] || t.task_type} ${t.cron_expression || ''}`
    )
    return `共 ${n} 个：${items.join('；')}${n > 5 ? '...' : ''}`
  }

  // plan_task_add
  if (toolName === 'plan_task_add' && result.task) {
    const t = result.task
    const tt = t.task_type === 'message' ? '向AI' : t.task_type === 'notify_user' ? '向用户' : t.task_type
    return `已添加 id=${t.id}，${tt}，${t.cron_expression || ''}`
  }

  // plan_task_update
  if (toolName === 'plan_task_update' && (result.updated !== undefined || result.task)) {
    const t = result.task || {}
    return `已更新 id=${result.updated ?? t.id}`
  }

  // plan_task_delete
  if (toolName === 'plan_task_delete' && result.deleted !== undefined) {
    return `已删除 id=${result.deleted}`
  }

  // 通用兜底：简短描述，避免大段 JSON
  if (result.error) return String(result.error)
  if (result.content) return String(result.content).slice(0, 100)
  if (result.path) return String(result.path)
  if (Array.isArray(result)) return `共 ${result.length} 项`
  const keys = Object.keys(result)
  if (keys.length <= 2) {
    return keys.map(k => `${k}: ${String(result[k]).slice(0, 30)}`).join('，')
  }
  return `执行成功（${keys.length} 个字段）`
}

export function getToolDisplayName(toolName) {
  return TOOL_DISPLAY_NAMES[toolName] || toolName
}
