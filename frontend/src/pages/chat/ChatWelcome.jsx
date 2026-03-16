import {
  BulbOutlined,
  ReadOutlined,
  ToolOutlined,
  FileTextOutlined,
} from '@ant-design/icons'
import logo from '../../assets/logo.png'
import ConnectionStatus from '../../components/ConnectionStatus'

const SUGGESTION_CARDS = [
  { icon: <BulbOutlined />, text: '帮我分析一下存储使用情况' },
  { icon: <ReadOutlined />, text: '生成一份系统健康报告' },
  { icon: <ToolOutlined />, text: '如何优化系统性能？' },
  { icon: <FileTextOutlined />, text: '文件管理最佳实践' },
]

export default function ChatWelcome({ activeModel, isChatToolSession, onSuggestionClick }) {
  return (
    <div className="welcome-screen">
      <img src={logo} alt="NAS AI" className="welcome-logo" />
      <h1>NAS AI</h1>
      <p className="welcome-subtitle">智能存储管理系统</p>
      <p className="welcome-text">
        当前模型：<strong>{activeModel?.name}</strong>
        {isChatToolSession && (
          <span className="chat-tool-badge"> · 聊天工具会话（仅查看）</span>
        )}
      </p>
      <div className="connection-status-wrapper">
        <ConnectionStatus />
      </div>
      <div className="suggestion-cards">
        {SUGGESTION_CARDS.map((card) => (
          <div
            key={card.text}
            className="suggestion-card"
            onClick={() => onSuggestionClick(card.text)}
          >
            <span className="suggestion-icon">{card.icon}</span>
            <p>{card.text}</p>
          </div>
        ))}
      </div>
    </div>
  )
}
