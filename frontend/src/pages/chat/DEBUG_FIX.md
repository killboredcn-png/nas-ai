# 调试指南：工具调用 Content 分离问题

## 🔍 问题描述

两个消息（调用前和调用后的 content）都被放在一起，显示在工具调用的上方。

## 🛠️ 修复方案

### 关键修改

#### 1. handleWsToolCall：清空 streamingMessageRef

**修改位置**：`frontend/src/pages/chat/index.jsx` 第 223-246 行

```javascript
// 关键：结束当前的流式消息（调用前的 content）
if (streamingMessageRef.current && streamingMessageRef.current.content) {
  console.log('[WebSocket] 检测到工具调用，结束当前流式消息（调用前的 content）')
  
  // 1. 立即更新 streamingMessageRef 的状态
  const preToolMessage = {
    ...streamingMessageRef.current,
    isStreaming: false
  }
  streamingMessageRef.current = null  // ✅ 清空引用，让 handleWsResponseChunk 创建新的
  
  // 2. 更新消息列表
  setMessages(prev => {
    const newMessages = [...prev]
    const streamingIndex = newMessages.findIndex(m => m.id === preToolMessage.id)
    if (streamingIndex !== -1) {
      newMessages[streamingIndex] = preToolMessage
    }
    return newMessages
  })
  
  console.log('[WebSocket] 已清空 streamingMessageRef，等待创建新的流式消息')
}
```

**关键点**：
- ✅ 立即清空 `streamingMessageRef.current = null`
- ✅ 这样 `handleWsResponseChunk` 会检测到 `!streamingMessageRef.current`
- ✅ 从而创建**新的**流式消息

---

#### 2. handleWsResponseChunk：简化逻辑

**修改位置**：`frontend/src/pages/chat/index.jsx` 第 87-120 行

```javascript
const handleWsResponseChunk = (data) => {
  // 确保有流式消息
  if (!streamingMessageRef.current) {
    // 创建新的流式消息（可能是调用后的 content）
    streamingMessageRef.current = {
      id: Date.now(),
      role: 'assistant',
      content: '',
      created_at: new Date().toISOString(),
      isStreaming: true
    }
    // 立即添加到消息列表
    setMessages(prev => [...prev, streamingMessageRef.current])
    console.log('[WebSocket] 创建新的流式消息（可能是工具调用后的 content）')
  } else {
    // 第一次响应的第一个 chunk，添加到消息列表
    if (streamingMessageRef.current.content === '') {
      setMessages(prev => [...prev, streamingMessageRef.current])
      console.log('[WebSocket] 第一次响应，添加流式消息到列表')
    }
  }
  
  // 累积流式内容并更新消息
  streamingMessageRef.current.content += data.content
  
  // 触发重新渲染
  setMessages(prev => {
    const newMessages = [...prev]
    const idx = newMessages.findIndex(m => m.id === streamingMessageRef.current?.id)
    if (idx !== -1) {
      newMessages[idx] = { ...streamingMessageRef.current }
    }
    return newMessages
  })
}
```

**简化逻辑**：
- ❌ 移除了复杂的检查逻辑
- ✅ 只检查 `!streamingMessageRef.current`
- ✅ 如果为空，自动创建新的流式消息

---

## 📊 执行流程

### 正确的流程

```
T0: 用户发送消息
    ↓
T1: 收到调用前的 content
    handleWsResponseChunk('好的，我将...')
    → streamingMessageRef.current = null
    → 创建消息 1
    → streamingMessageRef.current = { id: 1, content: '', isStreaming: true }
    → 累积 content: '好的，我将...'
    ↓
T2: 收到工具调用
    handleWsToolCall({ tool_name: 'execute_shell_command' })
    → 创建 preToolMessage = { id: 1, isStreaming: false }
    → streamingMessageRef.current = null  ✅ 清空
    → 更新消息 1：isStreaming = false
    ↓
T3: 收到调用后的 content
    handleWsResponseChunk('命令执行成功...')
    → streamingMessageRef.current = null  ✅ 检测到为空
    → 创建消息 2
    → streamingMessageRef.current = { id: 2, content: '', isStreaming: true }
    → 累积 content: '命令执行成功...'
    ↓
T4: 响应完成
    handleWsResponseComplete()
    → 更新所有 isStreaming=true 的消息

最终消息列表：
[
  { id: 1, content: '好的，我将...', isStreaming: false },
  { id: 'tool-123', role: 'tool_call' },
  { id: 2, content: '命令执行成功...', isStreaming: false }
]
```

---

## 🧪 调试步骤

### 1. 打开浏览器控制台

访问前端页面，打开开发者工具（F12）

### 2. 查看关键日志

#### 调用前的 content

```
[WebSocket] 创建新的流式消息（可能是工具调用后的 content）
[WebSocket] 第一次响应，添加流式消息到列表
```

#### 工具调用

```
[WebSocket] 工具调用：{ tool_name: 'execute_shell_command', ... }
[WebSocket] 检测到工具调用，结束当前流式消息（调用前的 content）
[WebSocket] 已清空 streamingMessageRef，等待创建新的流式消息
```

#### 调用后的 content

```
[WebSocket] 创建新的流式消息（可能是工具调用后的 content）
```

### 3. 检查消息列表

在控制台中输入：
```javascript
console.log('当前消息列表:', messagesRef.current)
```

**期望输出**：
```javascript
[
  { 
    id: 1, 
    role: 'assistant', 
    content: '好的，我将...', 
    isStreaming: false 
  },
  { 
    id: 'tool-123', 
    role: 'tool_call', 
    status: 'calling' 
  },
  { 
    id: 2, 
    role: 'assistant', 
    content: '命令执行成功...', 
    isStreaming: true 
  }
]
```

---

## ❌ 常见问题

### 问题 1：两个消息仍然在一起

**可能原因**：`streamingMessageRef.current` 没有被清空

**检查点**：
```javascript
// 在 handleWsToolCall 中添加日志
console.log('清空前 streamingMessageRef:', streamingMessageRef.current)
streamingMessageRef.current = null
console.log('清空后 streamingMessageRef:', streamingMessageRef.current)
```

### 问题 2：没有创建新的流式消息

**可能原因**：`handleWsResponseChunk` 没有检测到 `streamingMessageRef.current = null`

**检查点**：
```javascript
// 在 handleWsResponseChunk 开始添加日志
console.log('收到 chunk:', data)
console.log('当前 streamingMessageRef:', streamingMessageRef.current)

if (!streamingMessageRef.current) {
  console.log('创建新的流式消息')
}
```

### 问题 3：消息顺序不对

**可能原因**：工具调用消息没有插入到正确位置

**检查点**：
```javascript
// 在 handleWsToolCall 的 setMessages 中添加日志
setMessages(prev => {
  console.log('更新前消息数量:', prev.length)
  const newMessages = [...prev]
  const streamingIndex = newMessages.findIndex(m => m.isStreaming)
  console.log('流式消息索引:', streamingIndex)
  
  if (streamingIndex !== -1) {
    newMessages.splice(streamingIndex + 1, 0, toolCallMsg)
    console.log('工具消息已插入到索引:', streamingIndex + 1)
  }
  
  return newMessages
})
```

---

## 🔧 修复验证

### 测试消息

```
请执行命令 'echo hello' 并告诉我结果
```

### 期望的日志输出

```
1. [WebSocket] 创建新的流式消息（可能是工具调用后的 content）
2. [WebSocket] 第一次响应，添加流式消息到列表
3. [WebSocket] 工具调用：{ tool_name: 'execute_shell_command', ... }
4. [WebSocket] 检测到工具调用，结束当前流式消息（调用前的 content）
5. [WebSocket] 已清空 streamingMessageRef，等待创建新的流式消息
6. [WebSocket] 创建新的流式消息（可能是工具调用后的 content）
```

### 期望的消息结构

```
消息 1 (Assistant):
  - content: "好的，我将为您执行 `echo hello` 命令。\n\n"
  - isStreaming: false

消息 2 (Tool Call):
  - role: "tool_call"
  - tool_name: "execute_shell_command"
  - status: "calling" → "completed"

消息 3 (Assistant):
  - content: "命令执行成功！结果是：..."
  - isStreaming: false
```

---

## 📝 相关文件

- 前端主逻辑：[`frontend/src/pages/chat/index.jsx`](file:///Volumes/PortableSSD/vscode_project/nas_ai/frontend/src/pages/chat/index.jsx)
  - 第 87-120 行：handleWsResponseChunk
  - 第 223-246 行：handleWsToolCall

---

生成时间：2026-03-06  
修复版本：v2
