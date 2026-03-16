import { Button } from 'antd'
import { SendOutlined, EditOutlined, ReloadOutlined, StopOutlined } from '@ant-design/icons'
import ConnectionStatus from '../../components/ConnectionStatus'

export default function ChatInputArea({
  isChatToolSession,
  inputMessage,
  setInputMessage,
  sending,
  isStreaming,
  waitingForResponse,
  waitingForAiAfterTool,
  waitingForContent,
  refreshing,
  textareaRef,
  onSendMessage,
  onStopGeneration,
  onNewChatClick,
  onRefresh,
  onKeyDown,
  onCompositionStart,
  onCompositionEnd,
}) {
  const isInputDisabled =
    isChatToolSession ||
    sending ||
    isStreaming ||
    waitingForResponse ||
    waitingForAiAfterTool ||
    waitingForContent

  const canStop = sending || isStreaming || waitingForResponse || waitingForAiAfterTool || waitingForContent

  return (
    <div className="input-area">
      <div className="input-header">
        <div className="input-header-left">
          <Button
            className="new-chat-btn"
            icon={<EditOutlined />}
            onClick={onNewChatClick}
          >
            新对话
          </Button>
          <Button
            className="refresh-btn"
            icon={<ReloadOutlined />}
            onClick={onRefresh}
            loading={refreshing}
            disabled={refreshing}
          >
            刷新
          </Button>
        </div>
        <ConnectionStatus />
      </div>

      <div className="input-wrapper" onClick={() => textareaRef.current?.focus()}>
        <textarea
          ref={textareaRef}
          value={inputMessage}
          onChange={e => setInputMessage(e.target.value)}
          onKeyDown={onKeyDown}
          onCompositionStart={onCompositionStart}
          onCompositionEnd={onCompositionEnd}
          placeholder={isChatToolSession ? '此会话来自聊天工具，仅可查看' : '给 NAS AI 发送消息...'}
          disabled={isInputDisabled}
          rows={1}
        />
        <Button
          type="primary"
          className={`send-btn ${canStop ? 'stop-btn' : ''}`}
          icon={canStop ? <StopOutlined /> : <SendOutlined />}
          onClick={canStop ? onStopGeneration : onSendMessage}
          disabled={!canStop && (isInputDisabled || !inputMessage.trim())}
        />
      </div>
      <p className="input-hint">按 Enter 发送，Shift + Enter 换行</p>
    </div>
  )
}
