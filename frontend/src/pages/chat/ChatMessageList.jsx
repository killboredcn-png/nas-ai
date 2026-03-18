import AssistantMessageContent from '../../components/AssistantMessageContent'

export default function ChatMessageList({
  messages,
  activeModel,
  aiName,
  userAvatar,
  isChatToolSession,
  activeSession,
  waitingForContent,
  waitingForAiAfterTool,
  messagesEndRef,
}) {
  return (
    <div className="messages-list">
      {messages.map((msg, msgIndex) => (
        <div key={msg.id} className={`message ${msg.role}`}>
          <div className="message-avatar">
            {msg.role === 'user' ? (
              <img
                src={userAvatar || '/default-user-avatar.png'}
                alt="User"
                className="user-avatar-img"
              />
            ) : (
              <img
                src={activeModel?.avatar_url || '/default-model-avatar.png'}
                alt=""
                className="model-avatar-img"
              />
            )}
          </div>
          <div className="message-content">
            <div className="message-role">
              {msg.role === 'user' ? (
                <>
                  {msg.chat_tool_name && (
                    <span className="message-chat-tool-tag">
                      {msg.chat_tool_name}
                    </span>
                  )}
                  {msg.platform_user_name || '你'}
                </>
              ) : (
                aiName || msg.model_name || activeModel?.name
              )}
            </div>
            <div className="message-text">
              {msg.role === 'user' ? (
                msg.content
              ) : msg.role === 'assistant' ? (
                <>
                  <AssistantMessageContent
                    content={msg.parts ? JSON.stringify({ t: 'a', p: msg.parts }) : (msg.content ?? '')}
                    isStreaming={msg.isStreaming}
                  />
                  {(() => {
                    const isLastMessage = msgIndex === messages.length - 1
                    const showLoading = isLastMessage && (waitingForContent || waitingForAiAfterTool)
                    return showLoading ? (
                      <div className="typing-indicator">
                        <span></span>
                        <span></span>
                        <span></span>
                      </div>
                    ) : null
                  })()}
                </>
              ) : null}
            </div>
            <div className="message-time">
              {msg.role === 'assistant' && (msg.model_name || activeModel?.name) && (
                <span className="message-time-model">{msg.model_name || activeModel?.name}</span>
              )}
              <span>{new Date(msg.created_at).toLocaleString('zh-CN')}</span>
            </div>
          </div>
        </div>
      ))}
      {messagesEndRef && <div ref={messagesEndRef} />}
    </div>
  )
}
