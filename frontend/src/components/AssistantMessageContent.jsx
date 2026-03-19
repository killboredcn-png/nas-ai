import MarkdownRenderer from './MarkdownRenderer'
import ToolCallDisplay from './ToolCallDisplay'

/**
 * 将后端紧凑格式 t:'tc' 转为 ToolCallDisplay 所需格式
 * 避免未合并消息时直接渲染原始 JSON
 */
function normalizeToolCallFromTc(j) {
  if (j?.t !== 'tc') return null
  return {
    tool_name: j.n || '',
    arguments: j.a || {},
    result: j.r,
    error: j.e,
    summary: j.s,
    status: j.e ? 'failed' : 'completed'
  }
}

/**
 * 渲染单条 assistant 消息内容
 * 后端直接输出 markdown，前端只负责渲染
 * 支持：纯 markdown 字符串、合并格式(t:'a',p:[...])、单条工具调用(t:'tc')
 */
function AssistantMessageContent({ content, isStreaming }) {
  if (!content && !isStreaming) return null

  const str = typeof content === 'string' ? content : ''
  if (str.startsWith('{')) {
    try {
      const j = JSON.parse(str)
      // 合并格式：工具+文本混合
      if (j.t === 'a' && Array.isArray(j.p)) {
        return (
          <div className="assistant-merged-content">
            {j.p.map((part, idx) => {
              if (part.k === 'text' && part.c) {
                return (
                  <div key={idx} className="assistant-merged-part">
                    <MarkdownRenderer content={part.c} />
                  </div>
                )
              }
              if (part.k === 'tool') {
                return (
                  <div key={idx} className="assistant-merged-part assistant-tool-part">
                    <ToolCallDisplay
                      toolName={part.tool_name}
                      arguments={part.arguments}
                      status={part.status || 'calling'}
                      result={part.result}
                      error={part.error}
                      summary={part.summary}
                    />
                  </div>
                )
              }
              return null
            })}
          </div>
        )
      }
      // 单条工具调用格式（未合并时）：直接渲染为 ToolCallDisplay，避免显示原始 JSON
      const tc = normalizeToolCallFromTc(j)
      if (tc) {
        return (
          <div className="assistant-merged-content">
            <div className="assistant-merged-part assistant-tool-part">
              <ToolCallDisplay
                toolName={tc.tool_name}
                arguments={tc.arguments}
                status={tc.status}
                result={tc.result}
                error={tc.error}
                summary={tc.summary}
              />
            </div>
          </div>
        )
      }
    } catch (e) {
      // 解析失败时可能是 "JSON + 文本" 混合（如 LLM 回显工具结果），尝试提取首段完整 JSON
      let depth = 0
      let end = -1
      for (let i = 0; i < str.length; i++) {
        if (str[i] === '{') depth++
        else if (str[i] === '}') {
          depth--
          if (depth === 0) {
            end = i
            break
          }
        }
      }
      if (end > 0) {
        try {
          const head = str.slice(0, end + 1)
          const j = JSON.parse(head)
          const tc = normalizeToolCallFromTc(j)
          if (tc) {
            const tail = str.slice(end + 1).replace(/^[\s：:]+/, '').trim()
            return (
              <div className="assistant-merged-content">
                <div className="assistant-merged-part assistant-tool-part">
                  <ToolCallDisplay
                    toolName={tc.tool_name}
                    arguments={tc.arguments}
                    status={tc.status}
                    result={tc.result}
                    error={tc.error}
                    summary={tc.summary}
                  />
                </div>
                {tail && (
                  <div className="assistant-merged-part">
                    <MarkdownRenderer content={tail} />
                  </div>
                )}
              </div>
            )
          }
        } catch {}
      }
    }
  }

  return (
    <>
      <MarkdownRenderer content={str || ''} />
      {isStreaming && <span className="cursor-blink">▋</span>}
    </>
  )
}

export default AssistantMessageContent
