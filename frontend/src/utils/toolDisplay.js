/**
 * 工具调用展示工具
 * 统一渲染：返回数组类显示「搜索到了 N 个」，执行类显示「调用了 xxx 工具」
 * 禁止直接展示 JSON
 */

const TOOL_DISPLAY_NAMES = {
  chat_tool_list: '聊天工具列表',
  send_chat_tool_message: '发送消息',
  plan_task_list: '计划任务列表',
  plan_task_add: '新增计划任务',
  plan_task_update: '更新计划任务',
  plan_task_delete: '删除计划任务',
  list_directory: '列举目录',
  read_file: '读取文件',
  write_file: '写入文件',
  move_file: '移动文件',
  create_file: '创建文件',
  create_directory: '创建目录',
  delete_file: '删除文件',
  delete_directory: '删除目录',
  moviepilot_subscribe_list: '订阅列表',
  moviepilot_subscribe_detail: '订阅详情',
  moviepilot_subscribe_add: '新增订阅',
  moviepilot_site_list: '站点列表',
  moviepilot_media_detail: '媒体详情',
  moviepilot_search_title: '资源搜索',
  moviepilot_download_add: '添加下载',
  moviepilot_douban_showing: '豆瓣热映',
  docker_container_list: '容器列表',
  docker_container_start: '启动容器',
  docker_container_stop: '停止容器',
  docker_container_restart: '重启容器',
  docker_container_delete: '删除容器',
  docker_container_inspect: '查询容器配置',
  docker_container_logs: '查看日志',
  docker_container_create: '创建容器',
  docker_container_create_from_compose: 'Compose 启动',
  docker_container_update: '更新容器',
  docker_container_update_from_compose: 'Compose 更新',
  docker_image_list: '镜像列表',
  docker_image_delete: '删除镜像',
  docker_config_mirror: '配置镜像源',
}

/** 从 result 中提取数组长度 */
function getArrayCount(result) {
  if (Array.isArray(result)) return result.length
  if (result && typeof result === 'object') {
    const arr = result.data ?? result.results ?? result.list ?? result.items ?? result.tools ?? result.tasks
    if (Array.isArray(arr)) return arr.length
    const total = result.total ?? result.TotalRecordCount
    if (typeof total === 'number') return total
  }
  return null
}

/** 判断文本是否像 JSON（禁止直接展示） */
function looksLikeJson(text) {
  if (typeof text !== 'string' || text.length < 20) return false
  const t = text.trim()
  if (!t.startsWith('[') && !t.startsWith('{')) return false
  return t.includes('"') || t.includes("'") || t.includes(':')
}

/**
 * 根据工具名和结果生成人类可读的简略展示文本
 * 统一格式：查询类「使用 xxx，搜索到了 N 个」；执行类「调用了 xxx」
 * 绝不输出 JSON
 */
export function formatToolResultForDisplay(toolName, result, success) {
  const displayName = TOOL_DISPLAY_NAMES[toolName] || toolName

  if (!success) {
    const err = result?.error ?? result
    return typeof err === 'string' ? err : '执行失败'
  }
  if (result == null) return `调用了${displayName}`
  if (typeof result === 'string') return result.slice(0, 200)
  if (typeof result !== 'object') return String(result)

  // 查询/搜索类：有数组或列表
  const count = getArrayCount(result)
  if (count !== null) {
    return `使用${displayName}，搜索到了 ${count} 个`
  }

  // 执行类：有明确成功标识
  if (result.success || result.path || result.deleted !== undefined || result.updated !== undefined) {
    return `调用了${displayName}`
  }

  // 有 content/path/error 等简短字段
  if (result.error) return String(result.error)
  if (result.content) return String(result.content).slice(0, 150)
  if (result.path) return String(result.path)

  // 查询容器配置：只展示简略信息
  if (toolName === 'docker_container_inspect' && result?.container) {
    return `已获取 ${result.container} 容器配置`
  }

  // 兜底：绝不输出 JSON
  return `调用了${displayName}`
}

/** 若文本像 JSON 则替换为通用描述，避免渲染原始数据 */
export function sanitizeToolDisplayText(text, toolName) {
  if (text == null || typeof text !== 'string') return text
  if (!looksLikeJson(text)) return text
  const name = TOOL_DISPLAY_NAMES[toolName] || toolName
  return `已执行${name}`
}

export function getToolDisplayName(toolName) {
  return TOOL_DISPLAY_NAMES[toolName] || toolName
}
