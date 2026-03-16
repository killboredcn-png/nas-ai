import { useState } from 'react'
import { Collapse } from 'antd'
import { CheckCircleOutlined, CloseCircleOutlined, LoadingOutlined, ToolOutlined, DownOutlined, UpOutlined } from '@ant-design/icons'
import './ToolCallDisplay.css'
import { getToolDisplayName as getDisplayName, formatToolResultForDisplay } from '../utils/toolDisplay'

const { Panel } = Collapse

const TOOL_NAMES = {
  skill_file: '文件操作技能',
  list_directory: '列举目录',
  read_file: '读取文件',
  write_file: '写入文件',
  move_file: '移动文件',
  create_file: '创建文件',
  create_directory: '创建目录',
  delete_file: '删除文件',
  delete_directory: '删除目录',
}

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
  const [isExpanded, setIsExpanded] = useState(false)
  const getToolDisplayName = (name) => TOOL_NAMES[name] || getDisplayName(name) || name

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

  const formatResult = (data, success = true) => {
    if (typeof data === 'string') return data
    return formatToolResultForDisplay(toolName, data, success)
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
    <div className={`tool-call-display ${status}`}>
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
                <div className="tool-call-result">{formatResult(result, true)}</div>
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
