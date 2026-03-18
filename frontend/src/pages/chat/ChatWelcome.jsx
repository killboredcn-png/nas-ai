import {
  BulbOutlined,
  ReadOutlined,
  ToolOutlined,
  FileTextOutlined,
  FolderOutlined,
  CalendarOutlined,
} from '@ant-design/icons'
import logo from '../../assets/logo.png'
import ConnectionStatus from '../../components/ConnectionStatus'

const SUGGESTION_CARDS = [
  { icon: <BulbOutlined />, text: 'Emby 里最近添加了什么？' },
  { icon: <ReadOutlined />, text: 'TMDB 上有什么热门电影推荐？' },
  { icon: <ToolOutlined />, text: '帮我搜索 MoviePilot 有什么可下载的资源' },
  { icon: <FileTextOutlined />, text: '查看 Docker 容器运行状态' },
  { icon: <FolderOutlined />, text: '列出指定目录下的文件' },
  { icon: <CalendarOutlined />, text: '创建每天凌晨 1 点的定时提醒' },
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
          <span className="chat-tool-badge"> · 含聊天工具消息，可继续对话</span>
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
