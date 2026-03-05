import { CheckCircleOutlined, CloseCircleOutlined, LoadingOutlined, ToolOutlined } from '@ant-design/icons'
import { Button } from 'antd'
import './ToolCallDisplay.css'

/**
 * 工具调用展示组件
 * @param {Object} props
 * @param {string} props.toolName - 工具名称
 * @param {Object} props.arguments - 工具参数
 * @param {string} props.status - 状态：'calling' | 'completed' | 'failed'
 * @param {any} props.result - 工具执行结果
 * @param {string} props.error - 错误信息
 * @param {function} props.onConfirm - 用户确认回调函数
 * @param {function} props.onReject - 用户拒绝回调函数
 * @param {string} props.callId - 工具调用ID
 */
function ToolCallDisplay({ toolName, arguments: args, status = 'calling', result, error, onConfirm, onReject, callId }) {
  const getToolDisplayName = (name) => {
    const toolNames = {
      'get_current_time': '获取当前时间',
      'list_directory': '列举目录',
      'user_confirmation': '二次用户确认',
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
    if (!args || typeof args !== 'object' || Object.keys(args).length === 0) {
      return '无参数'
    }
    return Object.entries(args).map(([key, value]) => (
      <div key={key} className="tool-arg-item">
        <span className="tool-arg-key">{key}:</span>
        <span className="tool-arg-value">{typeof value === 'object' ? JSON.stringify(value) : String(value)}</span>
      </div>
    ))
  }

  // 处理二次用户确认工具的特殊显示
  const renderConfirmation = () => {
    if (toolName === 'user_confirmation' && status === 'calling') {
      return (
        <div className="tool-call-confirmation">
          <div className="tool-call-confirmation-message">
            {args.message || '您确定要执行此操作吗？'}
          </div>
          <div className="tool-call-confirmation-buttons">
            <Button 
              type="primary" 
              onClick={() => onConfirm && onConfirm(callId)}
              style={{ marginRight: 8 }}
            >
              同意
            </Button>
            <Button 
              onClick={() => onReject && onReject(callId)}
            >
              拒绝
            </Button>
          </div>
        </div>
      )
    }
    return null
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
        {status === 'calling' && toolName !== 'user_confirmation' && (
          <div className="tool-call-status-text">
            正在执行工具...
          </div>
        )}

        {/* 渲染二次确认界面 */}
        {renderConfirmation()}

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
