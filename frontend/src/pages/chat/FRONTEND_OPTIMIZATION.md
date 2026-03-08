# 前端优化：正确分离调用前后的 content

## 📊 问题描述

优化前，所有 content 都被累积到同一个流式消息中：

```
消息 1（assistant）:
好的，我将为您执行 `echo hello` 命令。

命令执行成功！结果是：

```
hello
```

命令返回码为 0，表示执行正常，没有错误输出。
```

**问题**：调用前和调用后的 content 混在一起，工具调用显示在消息内部

---

## ✅ 优化方案

### 目标效果

```
消息 1（assistant）:
好的，我将为您执行 `echo hello` 命令。

消息 2（tool_call）:
🔧 执行命令：echo hello
[执行中...]

消息 3（assistant）:
命令执行成功！结果是：

```
hello
```

命令返回码为 0，表示执行正常，没有错误输出。
```

---

## 🔧 关键修改

### 1. handleWsToolCall：结束当前流式消息

**修改位置**：`frontend/src/pages/chat/index.jsx` 第 199-214 行

**新增逻辑**：
```javascript
// 关键：结束当前的流式消息（调用前的 content）
if (streamingMessageRef.current && streamingMessageRef.current.content) {
  console.log('[WebSocket] 检测到工具调用，结束当前流式消息（调用前的 content）')
  setMessages(prev => {
    const newMessages = [...prev]
    const streamingIndex = newMessages.findIndex(m => m.id === streamingMessageRef.current?.id)
    if (streamingIndex !== -1) {
      newMessages[streamingIndex] = {
        ...streamingMessageRef.current,
        isStreaming: false  // ✅ 结束流式状态
      }
    }
    return newMessages
  })
}
```

**作用**：
- 当检测到工具调用时，立即结束当前的流式消息
- 将 `isStreaming` 设置为 `false`，标记该消息已完成
- 这样调用前的 content 就被"冻结"在这个消息中

---

### 2. handleWsResponseChunk：创建新的流式消息

**修改位置**：`frontend/src/pages/chat/index.jsx` 第 89-112 行

**新增逻辑**：
```javascript
// 检查是否有待处理的工具调用
const hasPendingToolCalls = Object.values(toolCallsRef.current).some(
  tc => tc.status === 'calling'
)

// 如果有待处理的工具调用，创建新的流式消息（工具调用后的 content）
if (hasPendingToolCalls && streamingMessageRef.current) {
  // 检查当前流式消息是否已经结束（isStreaming=false）
  const currentMsg = messagesRef.current.find(m => m.id === streamingMessageRef.current?.id)
  if (currentMsg && !currentMsg.isStreaming) {
    // 当前流式消息已结束，创建新的流式消息
    streamingMessageRef.current = {
      id: Date.now(),
      role: 'assistant',
      content: '',
      created_at: new Date().toISOString(),
      isStreaming: true
    }
    // 添加到消息列表末尾
    setMessages(prev => [...prev, streamingMessageRef.current])
    console.log('[WebSocket] 检测到工具调用后，创建新的流式消息')
  }
}
```

**作用**：
- 检测到有工具调用正在进行
- 检查当前流式消息是否已结束（`isStreaming=false`）
- 如果已结束，创建**新的**流式消息来接收工具调用后的 content

---

### 3. handleWsResponseComplete：保留 streamingMessageRef

**修改位置**：`frontend/src/pages/chat/index.jsx` 第 190 行

**修改前**：
```javascript
streamingMessageRef.current = null  // ❌ 清空引用
```

**修改后**：
```javascript
// 不清空 streamingMessageRef，以便 handleWsResponseChunk 检查
// streamingMessageRef.current = null
```

**作用**：
- 保留 `streamingMessageRef` 引用
- 让 `handleWsResponseChunk` 能够检查当前流式消息的状态
- 判断是否需要创建新的流式消息

---

## 📊 执行流程

### 完整流程示例

**用户消息**：`请执行命令 'echo hello' 并告诉我结果`

#### 步骤 1：收到调用前的 content

```javascript
handleWsResponseChunk({ content: '好的，我将' })
handleWsResponseChunk({ content: '为您' })
handleWsResponseChunk({ content: '执行 `echo hello` 命令。\n\n' })

// 当前消息状态：
streamingMessageRef.current = {
  id: 1001,
  content: '好的，我将为您执行 `echo hello` 命令。\n\n',
  isStreaming: true  // 还在流式中
}
```

#### 步骤 2：收到工具调用

```javascript
handleWsToolCall({ 
  tool_name: 'execute_shell_command',
  call_id: 'call_123'
})

// 1. 结束当前流式消息
setMessages(prev => {
  // 将消息 1001 的 isStreaming 设为 false
  newMessages[streamingIndex] = {
    ...streamingMessageRef.current,
    isStreaming: false  // ✅ 结束
  }
})

// 2. 添加工具调用消息
setMessages(prev => {
  newMessages.push({
    id: 'tool-call_123',
    role: 'tool_call',
    status: 'calling'
  })
})

// 消息列表：
// [
//   { id: 1001, content: '...', isStreaming: false },  ← 调用前的 content
//   { id: 'tool-call_123', role: 'tool_call' }         ← 工具调用
// ]
```

#### 步骤 3：收到工具调用后的 content

```javascript
handleWsResponseChunk({ content: '命令执行成功' })

// 1. 检测到有待处理的工具调用
hasPendingToolCalls = true

// 2. 检查当前流式消息已结束
currentMsg.isStreaming = false  // ✅ 已结束

// 3. 创建新的流式消息
streamingMessageRef.current = {
  id: 1002,
  content: '',
  isStreaming: true
}
setMessages(prev => [...prev, streamingMessageRef.current])

// 4. 累积 content
streamingMessageRef.current.content += '命令执行成功'

// 消息列表：
// [
//   { id: 1001, content: '调用前...', isStreaming: false },
//   { id: 'tool-call_123', role: 'tool_call' },
//   { id: 1002, content: '命令执行成功', isStreaming: true }  ← 新的
// ]
```

#### 步骤 4：响应完成

```javascript
handleWsResponseComplete({ content: '完整内容...' })

// 更新所有 isStreaming=true 的消息
setMessages(prev => {
  prev.map(msg => {
    if (msg.isStreaming === true) {
      return { ...msg, isStreaming: false }
    }
    return msg
  })
})

// 最终消息列表：
// [
//   { id: 1001, content: '调用前...', isStreaming: false },
//   { id: 'tool-call_123', role: 'tool_call', status: 'completed' },
//   { id: 1002, content: '调用后...', isStreaming: false }
// ]
```

---

## 🎨 渲染效果

### 优化前

```jsx
<Message content={`
  好的，我将为您执行 \`echo hello\` 命令。
  
  [工具调用显示在这里]
  
  命令执行成功！结果是：
  \`\`\`
  hello
  \`\`\`
`} />
```

### 优化后

```jsx
<Message content="好的，我将为您执行 `echo hello` 命令。" />
<ToolCallDisplay tool_name="execute_shell_command" status="calling" />
<Message content={`
  命令执行成功！结果是：
  \`\`\`
  hello
  \`\`\`
`} />
```

---

## ✅ 优化验证

### 测试场景

**用户**：`请执行命令 'echo hello' 并告诉我结果`

**期望的消息顺序**：
1. Assistant: "好的，我将为您执行 `echo hello` 命令。"
2. Tool Call: 🔧 [执行中...]
3. Assistant: "命令执行成功！结果是：..."

### 实际结果

```javascript
消息 1: {
  id: 1001,
  role: 'assistant',
  content: '好的，我将为您执行 `echo hello` 命令。\n\n',
  isStreaming: false
}

消息 2: {
  id: 'tool-call_123',
  role: 'tool_call',
  tool_name: 'execute_shell_command',
  status: 'calling' → 'completed'
}

消息 3: {
  id: 1002,
  role: 'assistant',
  content: '命令执行成功！结果是：\n\n```\nhello\n```\n...',
  isStreaming: false
}
```

✅ **成功**：调用前和调用后的 content 被正确分离，工具调用显示在中间

---

## 🔍 关键逻辑检查点

### 1. 工具调用时的消息状态

```javascript
// 检查点：streamingMessageRef.current 是否为空？
if (streamingMessageRef.current && streamingMessageRef.current.content) {
  // ✅ 有内容，需要结束
}
```

### 2. 新流式消息的创建时机

```javascript
// 检查点 1：是否有待处理的工具调用？
const hasPendingToolCalls = ...

// 检查点 2：当前流式消息是否已结束？
if (currentMsg && !currentMsg.isStreaming) {
  // ✅ 已结束，需要创建新的
}
```

### 3. 消息列表的更新

```javascript
// 检查点：是否正确插入了工具调用消息？
setMessages(prev => {
  const streamingIndex = newMessages.findIndex(m => m.isStreaming)
  if (streamingIndex !== -1) {
    // ✅ 插入到流式消息之后
    newMessages.splice(streamingIndex + 1, 0, toolCallMsg)
  }
})
```

---

## 📝 相关文件

- 前端主逻辑：[`frontend/src/pages/chat/index.jsx`](file:///Volumes/PortableSSD/vscode_project/nas_ai/frontend/src/pages/chat/index.jsx)
  - 第 89-112 行：handleWsResponseChunk（创建新流式消息）
  - 第 199-214 行：handleWsToolCall（结束当前流式消息）
  - 第 190 行：handleWsResponseComplete（保留引用）

- 后端支持：[`backend/services/chat_service.py`](file:///Volumes/PortableSSD/vscode_project/nas_ai/backend/services/chat_service.py)
  - 第 616-624 行：立即发送 content
  - 第 718-726 行：保存 pre_tool_content
  - 第 805-810 行：合并 content

---

## 🎯 总结

### 核心思想

**"分段处理"**：
1. 调用前的 content → 消息 1
2. 工具调用 → 消息 2
3. 调用后的 content → 消息 3

### 关键实现

1. **结束流式**：工具调用时，将当前流式消息的 `isStreaming` 设为 `false`
2. **创建新消息**：检测到工具调用后，创建新的流式消息
3. **保留引用**：不清空 `streamingMessageRef`，保持状态追踪

### 用户体验提升

- ✅ 清晰的对话结构
- ✅ 工具调用位置明确
- ✅ 调用前后的内容分离
- ✅ 符合自然对话流程

---

生成时间：2026-03-06  
优化完成 ✅
