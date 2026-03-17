/**
 * 工具调用展示工具
 * 统一渲染：工具名称、工具描述、工具结果（简略）
 * 禁止直接展示 JSON
 */

const TOOL_DISPLAY_NAMES = {
  skill_file: '文件操作技能',
  chat_tool_list: '聊天工具列表',
  send_chat_tool_message: '发送消息',
  get_current_time: '获取当前时间',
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
  emby_search_media: 'Emby 搜索媒体',
  emby_list_libraries: 'Emby 媒体库列表',
  emby_get_recently_added: 'Emby 最近添加',
  emby_get_item_detail: 'Emby 媒体详情',
  tmdb_search: 'TMDB 搜索',
  tmdb_movie_recommendations: 'TMDB 电影推荐',
  tmdb_trending: 'TMDB 热门',
  tmdb_movie_detail: 'TMDB 电影详情',
  tmdb_tv_detail: 'TMDB 剧集详情',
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
  docker_container_create_from_compose: 'Compose 创建',
  docker_container_update_from_compose: 'Compose 更新',
  docker_image_list: '镜像列表',
  docker_image_pull: '拉取镜像',
  docker_image_delete: '删除镜像',
  docker_image_prune: '清理悬空镜像',
  docker_image_update_from_compose: 'Compose 更新镜像',
  memory_add: '新增记忆',
  memory_update: '更新记忆',
  memory_list_titles: '记忆标题列表',
  memory_query: '查询记忆',
  memory_delete: '删除记忆',
}

const TOOL_DESCRIPTIONS = {
  skill_file: '文件操作技能，可查询或执行列举目录、读取/写入文件等操作',
  chat_tool_list: '查询所有聊天工具列表，返回工具名称、平台、是否启用等信息',
  send_chat_tool_message: '向用户发送消息',
  get_current_time: '获取当前北京时间，优先从网络 API 获取确保准确',
  plan_task_list: '查询所有计划任务（含任务类型、cron、消息内容、是否启用）',
  plan_task_add: '新增计划任务。task_type: message=向AI发送，notify_user=向用户发送。cron_expression 为 5 段 cron',
  plan_task_update: '更新计划任务，可修改 title、task_type、message_content、cron_expression、run_once、is_active',
  plan_task_delete: '删除计划任务',
  list_directory: '列举指定目录下的文件和子目录，返回名称、类型（文件/目录）、大小等信息',
  read_file: '读取指定文件的文本内容',
  write_file: '向指定文件写入内容。mode: overwrite=覆盖（默认），append=追加',
  move_file: '移动或重命名文件（仅支持文件，不支持目录）。支持批量或单次操作',
  create_file: '创建新文件（仅创建文件，不创建目录）。可选 content 参数，创建时直接写入内容',
  create_directory: '创建目录（含多级父目录）',
  delete_file: '删除指定文件（仅支持删除文件，不支持删除目录）',
  delete_directory: '删除空目录。仅当目录为空时可删除',
  emby_search_media: '在 Emby 媒体库中搜索电影、剧集、音乐等，支持按关键词搜索',
  emby_list_libraries: '列出 Emby 所有媒体库（电影、剧集、音乐等）',
  emby_get_recently_added: '获取 Emby 最近添加的媒体',
  emby_get_item_detail: '获取 Emby 中指定媒体项的详细信息。剧集(Series)会返回：总季数、每季集数、最新一集（集数、名称、播出日期）',
  tmdb_search: '在 TMDB 中搜索电影、剧集或综合搜索',
  tmdb_movie_recommendations: '根据电影 ID 获取 TMDB 推荐的相关电影',
  tmdb_trending: '获取 TMDB 热门电影、剧集或综合热门内容',
  tmdb_movie_detail: '获取 TMDB 中指定电影的详细信息',
  tmdb_tv_detail: '获取 TMDB 中指定剧集的详细信息',
  moviepilot_subscribe_list: '查询 MoviePilot 所有订阅列表，支持分页和类型过滤',
  moviepilot_subscribe_detail: '获取 MoviePilot 中指定订阅的详细信息',
  moviepilot_subscribe_add: '在 MoviePilot 中新增订阅，需提供 TMDB ID、媒体类型和保存路径',
  moviepilot_site_list: '获取 MoviePilot 所有站点列表',
  moviepilot_media_detail: '获取 MoviePilot 中指定媒体的详细信息',
  moviepilot_search_title: '资源标题搜索，根据标题搜索可下载的资源',
  moviepilot_download_add: '添加下载任务',
  moviepilot_douban_showing: '获取豆瓣热映（正在热映的电影）',
  docker_container_list: '查询所有 Docker 容器（含运行中和已停止的），返回容器 ID、名称、状态、镜像等信息',
  docker_container_start: '启动指定容器',
  docker_container_stop: '停止指定容器',
  docker_container_restart: '重启指定容器',
  docker_container_delete: '删除指定容器。运行中的容器需先停止，或使用 force 强制删除',
  docker_container_inspect: '查询指定容器的配置信息，返回端口映射、卷挂载、环境变量、网络等',
  docker_container_logs: '查看指定容器的日志输出',
  docker_container_create_from_compose: '通过 docker-compose.yml 或 compose.yaml 文件创建并启动容器。创建容器仅支持 compose 方式',
  docker_container_update_from_compose: '通过 docker-compose.yml 或 compose.yaml 文件更新容器。修改 yml 后执行可重建并启动服务。更新容器仅支持 compose 方式',
  docker_image_list: '查询所有 Docker 镜像，返回仓库名、标签、ID、大小等信息',
  docker_image_pull: '拉取镜像，依次尝试默认源、阿里云、腾讯云、DaoCloud、毫秒镜像、轩辕镜像',
  docker_image_delete: '删除指定镜像。多个镜像用逗号分隔。被容器使用的镜像需先删除容器或使用 force',
  docker_image_prune: '清理悬空镜像（无标签、未被任何容器引用的镜像）',
  docker_image_update_from_compose: '通过 compose 文件拉取最新镜像并重建容器。风险较高，仅支持 compose 方式',
  memory_add: '新增一条长期记忆',
  memory_update: '更新指定 ID 的长期记忆，可部分更新',
  memory_list_titles: '查询所有记忆标题，返回分类标题及数量',
  memory_query: '查询长期记忆，支持关键字和时间范围',
  memory_delete: '删除指定 ID 的长期记忆',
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
  if (result.current_time) return `当前时间：${result.current_time}`

  // 查询容器配置：只展示简略信息
  if (toolName === 'docker_container_inspect' && result?.container) {
    return `已获取 ${result.container} 容器配置`
  }

  // 兜底：绝不输出 JSON
  return `调用了${displayName}`
}

/**
 * 错误信息截取：最多显示最后 maxLines 行，避免渲染过长
 * @param {string} error - 错误文本
 * @param {number} maxLines - 最多显示行数，默认 5
 * @returns {{ text: string, truncated: boolean, omittedLines: number }}
 */
export function truncateErrorForDisplay(error, maxLines = 5) {
  if (error == null || typeof error !== 'string') {
    return { text: String(error || ''), truncated: false, omittedLines: 0 }
  }
  const lines = error.trim().split('\n').filter(Boolean)
  if (lines.length <= maxLines) {
    return { text: error.trim(), truncated: false, omittedLines: 0 }
  }
  const lastLines = lines.slice(-maxLines)
  const omitted = lines.length - maxLines
  return {
    text: lastLines.join('\n'),
    truncated: true,
    omittedLines: omitted
  }
}

/** 若文本像 JSON 则替换为通用描述，避免渲染原始数据 */
export function sanitizeToolDisplayText(text, toolName) {
  if (text == null || typeof text !== 'string') return text
  if (!looksLikeJson(text)) return text
  const name = TOOL_DISPLAY_NAMES[toolName] || toolName
  return `已执行${name}`
}

/**
 * 获取工具显示名称
 * @param {string} toolName - 工具名（可能是 skill_xxx）
 * @param {Object} args - 工具参数，skill 执行子工具时含 tool_name
 * @returns {string} 实际执行的工具显示名
 */
export function getToolDisplayName(toolName, args) {
  const effectiveName = resolveEffectiveToolName(toolName, args)
  return TOOL_DISPLAY_NAMES[effectiveName] || effectiveName
}

/**
 * 获取工具描述
 * @param {string} toolName - 工具名（可能是 skill_xxx）
 * @param {Object} args - 工具参数，skill 执行子工具时含 tool_name
 * @returns {string} 实际执行的工具描述
 */
export function getToolDescription(toolName, args) {
  const effectiveName = resolveEffectiveToolName(toolName, args)
  if (TOOL_DESCRIPTIONS[effectiveName]) return TOOL_DESCRIPTIONS[effectiveName]
  if (effectiveName && effectiveName.startsWith('skill_')) {
    const slug = effectiveName.slice(6)
    return `技能「${slug}」工具，可 action=query 查询工具列表，action=execute 执行具体工具`
  }
  return ''
}

/**
 * 解析实际执行的工具名：skill_xxx + action=execute + tool_name 时返回子工具名
 */
export function resolveEffectiveToolName(toolName, args) {
  if (!toolName || !toolName.startsWith('skill_')) return toolName
  const subTool = args?.tool_name
  if (subTool && args?.action === 'execute') return subTool
  return toolName
}
