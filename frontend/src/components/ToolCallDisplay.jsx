import { useState } from 'react'
import { Collapse } from 'antd'
import { CheckCircleOutlined, CloseCircleOutlined, LoadingOutlined, ToolOutlined, DownOutlined, UpOutlined } from '@ant-design/icons'
import './ToolCallDisplay.css'
import { getToolDisplayName, getToolDescription, formatToolResultForDisplay, resolveEffectiveToolName, truncateErrorForDisplay } from '../utils/toolDisplay'

const { Panel } = Collapse

/**
 * 工具调用展示组件
 * 三部分结构：工具名称、工具描述、工具结果（简略）
 * @param {Object} props
 * @param {string} props.toolName - 工具名称
 * @param {Object} props.arguments - 工具参数
 * @param {string} props.status - 状态：'calling' | 'completed' | 'failed'
 * @param {any} props.result - 工具执行结果
 * @param {string} props.error - 错误信息
 * @param {string} props.summary - 后端提供的简略结果（历史消息用，与 result_to_string 一致）
 */
function ToolCallDisplay({ toolName, arguments: args, status = 'calling', result, error, summary }) {
  const [isExpanded, setIsExpanded] = useState(false)

  const getStatusIcon = () => {
    switch (status) {
      case 'calling':
        return <LoadingOutlined className="tool-call-status-icon calling" spin />
      case 'completed':
        return <CheckCircleOutlined className="tool-call-status-icon success" />
      case 'failed':
        return <CloseCircleOutlined className="tool-call-status-icon failed" />
      default:
        return <ToolOutlined className="tool-call-status-icon" />
    }
  }

  const effectiveToolName = resolveEffectiveToolName(toolName, args)
  const formatResult = (data, success = true) => {
    if (typeof data === 'string') return data
    return formatToolResultForDisplay(effectiveToolName, data, success)
  }

  const formatArgValue = (value) => {
    if (value == null) return ''
    if (typeof value === 'string') return value.length > 50 ? value.slice(0, 50) + '...' : value
    if (typeof value === 'object') {
      const s = JSON.stringify(value)
      return s.length > 50 ? s.slice(0, 50) + '...' : s
    }
    return String(value)
  }

  const formatArguments = (args) => {
    if (!args || Object.keys(args).length === 0) return '无参数'
    return Object.entries(args).map(([key, value]) => (
      <div key={key} className="tool-arg-item">
        <span className="tool-arg-key">{key}:</span>
        <span className="tool-arg-value">{formatArgValue(value)}</span>
      </div>
    ))
  }

  const getStatusText = () => {
    switch (status) {
      case 'calling':
        return '执行中'
      case 'completed':
        return '已完成'
      case 'failed':
        return '已失败'
      default:
        return ''
    }
  }

  const toggleExpand = () => setIsExpanded(!isExpanded)

  const displayName = getToolDisplayName(toolName, args)
  const description = getToolDescription(toolName, args)
  const errorDisplay = status === 'failed' && error
    ? (() => {
        const { text, truncated, omittedLines } = truncateErrorForDisplay(String(error), 5)
        return truncated ? `${text}\n\n（已省略前 ${omittedLines} 行）` : text
      })()
    : null

  const briefResult = status === 'calling'
    ? '正在执行...'
    : status === 'failed'
      ? (errorDisplay || error || '执行失败')
      : (summary && String(summary).trim())
        ? summary
        : result != null
          ? formatResult(result, true)
          : '已执行'

  return (
    <div className={`tool-call-display tool-call-three-parts ${status}`}>
      {/* 第一部分：工具名称（折叠时仅显示此项） */}
      <div className="tool-call-header" onClick={toggleExpand}>
        <div className="tool-call-title">
          <ToolOutlined className="tool-call-icon" />
          <span className="tool-call-name">{displayName}</span>
          {status !== 'calling' && (
            <span className="tool-call-name-en">{effectiveToolName}</span>
          )}
          <span className={`tool-call-status-text ${status}`}>{getStatusText()}</span>
        </div>
        <div className="tool-call-header-right">
          {getStatusIcon()}
          <span className="expand-icon">
            {isExpanded ? <UpOutlined /> : <DownOutlined />}
          </span>
        </div>
      </div>

      {/* 折叠内容：描述、结果、参数、完整结果 */}
      <Collapse
        bordered={false}
        activeKey={isExpanded ? ['detail'] : []}
        onChange={() => setIsExpanded(!isExpanded)}
        className="tool-call-collapse"
        expandIcon={null}
      >
        <Panel header="" key="detail" className="tool-call-panel">
          <div className="tool-call-body">
            {/* 工具描述 */}
            {description && (
              <div className="tool-call-description">
                <span className="tool-call-desc-label">描述：</span>
                <span className="tool-call-desc-text">{description}</span>
              </div>
            )}
            {/* 工具结果（简略） */}
            <div className="tool-call-result-brief">
              <span className="tool-call-result-label">结果：</span>
              <span className="tool-call-result-text">{briefResult}</span>
            </div>
            {/* 参数 */}
            <div className="tool-call-section">
              <div className="tool-call-section-title">参数</div>
              <div className="tool-call-args">
                {formatArguments(args)}
              </div>
            </div>
            {status === 'completed' && result && (
              <div className="tool-call-section">
                <div className="tool-call-section-title success">完整结果</div>
                <div className="tool-call-result">{formatResult(result, true)}</div>
              </div>
            )}
            {status === 'failed' && error && (
              <div className="tool-call-section">
                <div className="tool-call-section-title failed">错误详情</div>
                <div className="tool-call-error">{errorDisplay || error}</div>
              </div>
            )}
          </div>
        </Panel>
      </Collapse>
    </div>
  )
}

export default ToolCallDisplay
