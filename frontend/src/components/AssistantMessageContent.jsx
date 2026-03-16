import MarkdownRenderer from './MarkdownRenderer'
import ToolCallDisplay from './ToolCallDisplay'

/**
 * 渲染单条 assistant 消息内容
 * 后端直接输出 markdown，前端只负责渲染
 * 支持：纯 markdown 字符串、合并格式(t:'a',p:[{k:'text',c:markdown}|{k:'tool',...}])
 */
function AssistantMessageContent({ content, isStreaming }) {
  if (!content && !isStreaming) return null

  const str = typeof content === 'string' ? content : ''
  if (str.startsWith('{')) {
    try {
      const j = JSON.parse(str)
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
