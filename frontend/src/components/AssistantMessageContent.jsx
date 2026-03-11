import { useState } from 'react'
import { DownOutlined, UpOutlined } from '@ant-design/icons'
import { Button, Input } from 'antd'
import { CheckCircleOutlined, CloseCircleOutlined } from '@ant-design/icons'
import MarkdownRenderer from './MarkdownRenderer'

const TOOL_DISPLAY_NAMES = {
  get_current_time: '时间查询',
  list_directory: '目录列举',
  user_confirm: '用户确认',
  ask_user: '用户问答',
}

const COLLAPSE_THRESHOLD = 120

/**
 * 格式化工具结果为内联展示文本（无 summary 时的回退）
 */
function formatToolResultInline(toolName, result, error) {
  const displayName = TOOL_DISPLAY_NAMES[toolName] || toolName
  if (error) return `${displayName}：${error}`
  if (result == null) return `${displayName}：执行中...`
  if (typeof result === 'string') return `${displayName}：${result}`
  if (typeof result === 'object' && result?.current_time) return `${displayName}：${result.current_time}`
  if (typeof result === 'object' && result?.files) return `${displayName}：${result.files?.length ?? 0} 个文件`
  if (typeof result === 'object' && result?.approved !== undefined) return `${displayName}：${result.approved ? '已同意' : '已拒绝'}`
  if (typeof result === 'object' && result?.answer) return `${displayName}：${result.answer}`
  return `${displayName}：${JSON.stringify(result)}`
}

/**
 * 可折叠的工具内联展示，优先使用 summary（人类可读）
 */
function ToolInlineDisplay({ toolName, result, error, summary }) {
  const [expanded, setExpanded] = useState(false)
  const displayName = TOOL_DISPLAY_NAMES[toolName] || toolName
  const text = summary != null && summary !== ''
    ? String(summary)
    : formatToolResultInline(toolName, result, error)
  const isLong = text.length > COLLAPSE_THRESHOLD || text.includes('\n')

  if (!isLong) {
    return <span className="tool-inline">[{text}]</span>
  }

  const preview = text.slice(0, COLLAPSE_THRESHOLD) + '...'
  const content = expanded
    ? (text.includes('\n') ? <pre className="tool-inline-full">{text}</pre> : text)
    : preview
  return (
    <span className="tool-inline tool-inline-collapsible">
      [{displayName}：{content}
      <button
        type="button"
        className="tool-inline-toggle"
        onClick={(e) => { e.stopPropagation(); setExpanded(!expanded) }}
      >
        {expanded ? <><UpOutlined /> 收起</> : <><DownOutlined /> 展开</>}
      </button>
      ]
    </span>
  )
}

/**
 * 紧凑内联交互工具（user_confirm / ask_user），交互结束后由 ToolInlineDisplay 替代
 */
function ToolInteractiveInline({ toolName, arguments: args, onConfirm, onAnswer }) {
  const isUserConfirm = toolName === 'user_confirm'
  const isAskUser = toolName === 'ask_user'
  const [inputVal, setInputVal] = useState('')

  if (isUserConfirm) {
    const msg = args?.message || '请确认'
    return (
      <span className="tool-interactive-inline tool-interactive-confirm">
        <span className="tool-interactive-label">用户确认：</span>
        <span className="tool-interactive-msg">{msg}</span>
        <span className="tool-interactive-btns">
          <Button size="small" type="primary" icon={<CheckCircleOutlined />} onClick={() => onConfirm?.(true)}>同意</Button>
          <Button size="small" danger icon={<CloseCircleOutlined />} onClick={() => onConfirm?.(false)}>拒绝</Button>
        </span>
      </span>
    )
  }

  if (isAskUser) {
    const question = args?.question || '请回答'
    const options = Array.isArray(args?.options) ? args.options : []
    const handleSubmit = () => {
      const v = inputVal.trim()
      if (v) {
        onAnswer?.(v)
        setInputVal('')
      }
    }
    return (
      <span className="tool-interactive-inline tool-interactive-ask">
        <span className="tool-interactive-label">用户问答：</span>
        <span className="tool-interactive-msg">{question}</span>
        {options.length > 0 && (
          <span className="tool-interactive-options">
            {options.map((opt, i) => (
              <Button key={i} size="small" onClick={() => onAnswer?.(opt)}>{opt}</Button>
            ))}
          </span>
        )}
        <span className="tool-interactive-input-row">
          <Input
            size="small"
            placeholder="输入回答..."
            value={inputVal}
            onChange={(e) => setInputVal(e.target.value)}
            onPressEnter={(e) => { if (e.ctrlKey || e.metaKey) handleSubmit() }}
            style={{ width: 160 }}
          />
          <Button size="small" type="primary" onClick={handleSubmit}>发送</Button>
        </span>
      </span>
    )
  }

  return null
}

/**
 * 判断是否为工具调用内容（支持旧格式 type 和新格式 t）
 */
function isToolCallContent(content) {
  if (!content || typeof content !== 'string' || !content.trim().startsWith('{')) return false
  try {
    const j = JSON.parse(content)
    return j.t === 'tc' || j.type === 'tool_call'
  } catch {
    return false
  }
}

/**
 * 统一工具调用格式（兼容旧格式和新格式）
 */
function normalizeToolCall(j) {
  if (j.t === 'tc') {
    return {
      tool_name: j.n,
      result: j.r,
      error: j.e,
      prompt: j.q,
      summary: j.s,
    }
  }
  return {
    tool_name: j.tool_name,
    result: j.result,
    error: j.error,
    prompt: j.prompt,
    summary: j.summary,
  }
}

/**
 * 渲染单条 assistant 消息内容
 * 支持：纯文本、合并格式(t:'a',p:[...])、单条工具调用
 */
function AssistantMessageContent({ content, isStreaming, onConfirm, onAnswer }) {
  if (!content && !isStreaming) return null

  const str = typeof content === 'string' ? content : ''
  if (str.startsWith('{')) {
    try {
      const j = JSON.parse(str)
      // 合并格式：文本 + 工具 + 文本
      if (j.t === 'a' && Array.isArray(j.p)) {
        return (
          <span className="assistant-merged-content">
            {j.p.map((part, idx) => {
              if (part.k === 'text') {
                return <MarkdownRenderer key={idx} content={part.c || ''} />
              }
              if (part.k === 'tool') {
                const isInteractive = part.n === 'user_confirm' || part.n === 'ask_user'
                const isCalling = part.status === 'calling'
                if (isInteractive && isCalling) {
                  return (
                    <span key={idx} className="tool-part-inline">
                      <ToolInteractiveInline
                        toolName={part.n || ''}
                        arguments={part.a || {}}
                        onConfirm={part.n === 'user_confirm' ? (approved) => onConfirm?.(part.call_id, approved) : undefined}
                        onAnswer={part.n === 'ask_user' ? (answer) => onAnswer?.(part.call_id, answer) : undefined}
                      />
                    </span>
                  )
                }
                return (
                  <ToolInlineDisplay
                    key={idx}
                    toolName={part.n || ''}
                    result={part.r}
                    error={part.e}
                    summary={part.s}
                  />
                )
              }
              return null
            })}
          </span>
        )
      }
      // 单条工具调用（旧格式或新格式）
      if (j.t === 'tc' || j.type === 'tool_call') {
        const norm = normalizeToolCall(j)
        return (
          <ToolInlineDisplay
            toolName={norm.tool_name}
            result={norm.result}
            error={norm.error}
            summary={norm.summary}
          />
        )
      }
    } catch {}
  }

  return (
    <>
      <MarkdownRenderer content={str || ''} />
      {isStreaming && <span className="cursor-blink">▋</span>}
    </>
  )
}

export default AssistantMessageContent
export { formatToolResultInline, TOOL_DISPLAY_NAMES, isToolCallContent, normalizeToolCall, ToolInlineDisplay }
