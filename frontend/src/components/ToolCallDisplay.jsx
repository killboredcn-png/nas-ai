import { useState } from 'react'
import { Button, Input, Collapse } from 'antd'
import { CheckCircleOutlined, CloseCircleOutlined, LoadingOutlined, ToolOutlined, DownOutlined, UpOutlined } from '@ant-design/icons'
import './ToolCallDisplay.css'

const { TextArea } = Input
const { Panel } = Collapse

/**
 * 工具调用展示组件
 * @param {Object} props
 * @param {string} props.toolName - 工具名称
 * @param {Object} props.arguments - 工具参数
 * @param {string} props.status - 状态：'calling' | 'completed' | 'failed'
 * @param {any} props.result - 工具执行结果
 * @param {string} props.error - 错误信息
 * @param {Function} props.onConfirm - 用户确认回调（用于 user_confirm 工具）
 * @param {Function} props.onAnswer - 用户回答回调（用于 ask_user 工具）
 */
function ToolCallDisplay({ toolName, arguments: args, status = 'calling', result, error, onConfirm, onAnswer }) {
  const [isExpanded, setIsExpanded] = useState(false)
  const getToolDisplayName = (name) => {
    const toolNames = {
      'get_current_time': '获取当前时间',
      'list_directory': '列举目录',
      'user_confirm': '用户确认',
      'ask_user': '用户问答',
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

  // 处理 user_confirm 工具的特殊显示
  const isUserConfirm = toolName === 'user_confirm'
  const confirmMessage = isUserConfirm ? (args?.message || '请确认') : null
  const isConfirmWaiting = status === 'calling' && isUserConfirm

  // 处理 ask_user 工具的特殊显示
  const isAskUser = toolName === 'ask_user'
  const askQuestion = isAskUser ? (args?.question || '请回答') : null
  const askOptions = isAskUser ? (Array.isArray(args?.options) ? args.options : []) : []
  const isAskWaiting = status === 'calling' && isAskUser

  // 获取状态文本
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

  // 切换展开/折叠状态
  const toggleExpand = () => {
    setIsExpanded(!isExpanded)
  }

  return (
    <div className={`tool-call-display ${status} ${isUserConfirm ? 'user-confirm' : ''} ${isAskUser ? 'ask-user' : ''}`}>
      {/* 可折叠的头部 */}
      <div className="tool-call-header" onClick={toggleExpand}>
        <div className="tool-call-title">
          <ToolOutlined className="tool-call-icon" />
          <span className="tool-call-name">{getToolDisplayName(toolName)}</span>
          {status !== 'calling' && (
            <span className="tool-call-name-en">{toolName}</span>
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

      {/* 折叠面板内容 */}
      <Collapse 
        bordered={false} 
        activeKey={isExpanded ? ['content'] : []} 
        onChange={() => setIsExpanded(!isExpanded)}
        className="tool-call-collapse"
        expandIcon={null}
      >
        <Panel header="" key="content" className="tool-call-panel">
          <div className="tool-call-body">
            {status === 'calling' && !isUserConfirm && !isAskUser && (
              <div className="tool-call-status-text">
                正在执行工具...
              </div>
            )}

            {isUserConfirm && isConfirmWaiting && (
              <div className="user-confirm-message">
                <div className="confirm-text">{confirmMessage}</div>
                <div className="confirm-buttons">
                  <Button 
                    type="primary" 
                    onClick={() => onConfirm?.(true)}
                    icon={<CheckCircleOutlined />}
                  >
                    同意
                  </Button>
                  <Button 
                    danger 
                    onClick={() => onConfirm?.(false)}
                    icon={<CloseCircleOutlined />}
                  >
                    拒绝
                  </Button>
                </div>
              </div>
            )}

            {isAskUser && isAskWaiting && (
              <div className="ask-user-message">
                <div className="ask-question">{askQuestion}</div>
                {askOptions.length > 0 && (
                  <div className="ask-options">
                    <div className="options-title">请选择：</div>
                    <div className="option-buttons">
                      {askOptions.map((option, index) => (
                        <Button
                          key={index}
                          onClick={() => onAnswer?.(option)}
                          icon={<CheckCircleOutlined />}
                        >
                          {option}
                        </Button>
                      ))}
                    </div>
                  </div>
                )}
                <div className="ask-input">
                  <div className="input-title">{askOptions.length > 0 ? '或输入回答：' : '请输入回答：'}</div>
                  <TextArea
                    rows={4}
                    placeholder="请输入您的回答..."
                    onPressEnter={(e) => {
                      if (e.ctrlKey || e.metaKey) {
                        const value = e.target.value.trim()
                        if (value) {
                          onAnswer?.(value)
                        }
                      }
                    }}
                    onBlur={(e) => {
                      const value = e.target.value.trim()
                      if (value && !askOptions.includes(value)) {
                        onAnswer?.(value)
                      }
                    }}
                  />
                  <Button 
                    type="primary" 
                    onClick={(e) => {
                      const textarea = e.target.previousSibling?.previousSibling || e.target.previousSibling
                      const value = textarea?.value?.trim()
                      if (value) {
                        onAnswer?.(value)
                      }
                    }}
                    style={{ marginTop: 8 }}
                  >
                    发送
                  </Button>
                </div>
              </div>
            )}

            {!isUserConfirm && !isAskUser && (
              <div className="tool-call-section">
                <div className="tool-call-section-title">参数</div>
                <div className="tool-call-args">
                  {formatArguments(args)}
                </div>
              </div>
            )}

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
        </Panel>
      </Collapse>
    </div>
  )
}

export default ToolCallDisplay
