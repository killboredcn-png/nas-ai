import { CheckCircleOutlined, CloseCircleOutlined, LoadingOutlined, ToolOutlined } from '@ant-design/icons'
import './ToolCallDisplay.css'

/**
 * 工具调用展示组件
 * @param {Object} props
 * @param {string} props.toolName - 工具名称
 * @param {Object} props.arguments - 工具参数
 * @param {string} props.status - 状态：'calling' | 'completed' | 'failed'
 * @param {any} props.result - 工具执行结果
 * @param {string} props.error - 错误信息
 */
function ToolCallDisplay({ toolName, arguments: args, status = 'calling', result, error }) {
  const getToolDisplayName = (name) => {
    const toolNames = {
      'get_current_time': '获取当前时间',
      'list_directory': '列举目录',
    }
    return toolNames[name] || name
  }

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

  const formatResult = (data) => {
    if (typeof data === 'string') {
      return data
    }
    return JSON.stringify(data, null, 2)
  }

  const formatArguments = (args) => {
    if (!args || Object.keys(args).length === 0) {
      return '无参数'
    }
    return Object.entries(args).map(([key, value]) => (
      <div key={key} className="tool-arg-item">
        <span className="tool-arg-key">{key}:</span>
        <span className="tool-arg-value">{typeof value === 'object' ? JSON.stringify(value) : String(value)}</span>
      </div>
    ))
  }

  return (
    <div className={`tool-call-display ${status}`}>
      <div className="tool-call-header">
        <div className="tool-call-title">
          <ToolOutlined className="tool-call-icon" />
          <span className="tool-call-name">{getToolDisplayName(toolName)}</span>
          <span className="tool-call-name-en">{toolName}</span>
        </div>
        {getStatusIcon()}
      </div>

      <div className="tool-call-body">
        {status === 'calling' && (
          <div className="tool-call-status-text">
            正在执行工具...
          </div>
        )}

        <div className="tool-call-section">
          <div className="tool-call-section-title">参数</div>
          <div className="tool-call-args">
            {formatArguments(args)}
          </div>
        </div>

        {status === 'completed' && result && (
          <div className="tool-call-section">
            <div className="tool-call-section-title success">执行结果</div>
            <pre className="tool-call-result">{formatResult(result)}</pre>
          </div>
        )}

        {status === 'failed' && error && (
          <div className="tool-call-section">
            <div className="tool-call-section-title failed">执行失败</div>
            <div className="tool-call-error">{error}</div>
          </div>
        )}
      </div>
    </div>
  )
}

export default ToolCallDisplay
