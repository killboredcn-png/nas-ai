# 优化工具调用时的 Content 渲染

## 📊 问题描述

在优化前，当 AI 调用工具时：
1. **后端**：检测到 tool_calls 后，不发送 content（即使有值）
2. **前端**：检测到工具调用进行中，暂停渲染文本内容
3. **结果**：调用前的 content 丢失，只有工具调用后的 content 被显示

### 问题表现

```
用户：请执行命令 'echo hello' 并告诉我结果

期望输出：
好的，我将为您执行 'echo hello' 命令。  ← 调用前的 content
[工具调用执行中...]
命令执行成功！结果是：hello  ← 调用后的 content

实际输出（优化前）：
[工具调用执行中...]
命令执行成功！结果是：hello  ← 只有调用后的 content
```

---

## ✅ 优化方案

### 1. 后端优化 (`chat_service.py`)

#### 修改 1：立即发送 content

**优化前**（第 616-628 行）：
```python
# 累积文本内容（但先不发送，等待确认没有工具调用后再发送）
content = delta.get('content', '')
if content:
    full_response += content
    # 只有确认没有工具调用时才发送 chunk
    if not has_tool_calls:
        chunk_count += 1
        yield {
            'type': 'chunk',
            'content': content,
            'session_id': session_id,
            'chunk_id': chunk_count
        }
```

**优化后**：
```python
# 累积文本内容（立即发送，支持调用前和调用后都有 content）
content = delta.get('content', '')
if content:
    full_response += content
    chunk_count += 1
    yield {
        'type': 'chunk',
        'content': content,
        'session_id': session_id,
        'chunk_id': chunk_count
    }
```

#### 修改 2：保存调用前的 content

**优化前**（第 720-726 行）：
```python
# 添加 AI 的工具调用消息
tool_call_msg = {
    'role': 'assistant',
    'content': None,  # ❌ 丢失了调用前的 content
    'tool_calls': tool_calls
}
```

**优化后**：
```python
# 保存调用前的 content（如果有）
pre_tool_content = full_response

# 添加 AI 的工具调用消息（保留调用前的 content）
tool_call_msg = {
    'role': 'assistant',
    'content': pre_tool_content if pre_tool_content else None,
    'tool_calls': tool_calls
}
```

#### 修改 3：合并调用前和调用后的 content

**优化前**（第 760-806 行）：
```python
# 处理第二次流式响应
final_response = ""
# ... 累积 post_tool_response ...

# 使用最终响应更新 full_response
full_response = final_response  # ❌ 覆盖了调用前的 content
```

**优化后**：
```python
# 保存调用前的 content（如果有）
pre_tool_content = full_response

# 处理第二次流式响应
post_tool_response = ""
# ... 累积 post_tool_response ...

# 合并调用前和调用后的 content
if pre_tool_content and post_tool_response:
    full_response = pre_tool_content + post_tool_response
elif post_tool_response:
    full_response = post_tool_response
```

---

### 2. 前端优化 (`chat/index.jsx`)

#### 修改 1：移除暂停渲染逻辑

**优化前**（第 87-97 行）：
```javascript
const handleWsResponseChunk = (data) => {
  // 检查是否正在处理工具调用
  const hasPendingToolCalls = Object.values(toolCallsRef.current).some(
    tc => tc.status === 'calling'
  )
  
  // 如果有待处理的工具调用，暂停渲染文本内容
  if (hasPendingToolCalls) {
    console.log('[WebSocket] 检测到工具调用进行中，暂停文本渲染')
    return  // ❌ 导致调用前的 content 不显示
  }
  
  // ... 渲染逻辑 ...
}
```

**优化后**：
```javascript
const handleWsResponseChunk = (data) => {
  // 确保有流式消息
  if (!streamingMessageRef.current) {
    // ... 创建逻辑 ...
  }
  
  // 累积流式内容并更新消息（无论是否有工具调用）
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

#### 修改 2：保留已有的 content

**优化前**（第 143-168 行）：
```javascript
const newMessages = prev.map(msg => {
  if (msg.isStreaming === true && msg.role === 'assistant') {
    return {
      ...msg,
      content: data.content,  // ❌ 如果 data.content 为空，会覆盖已有的 content
      isStreaming: false,
      message_id: data.message_id
    }
  }
  return msg
})

if (idx === -1 && streamingMessageRef.current) {
  newMessages.push({
    ...streamingMessageRef.current,
    content: data.content,  // ❌ 同上
    isStreaming: false,
    message_id: data.message_id
  })
}
```

**优化后**：
```javascript
const newMessages = prev.map(msg => {
  if (msg.isStreaming === true && msg.role === 'assistant') {
    return {
      ...msg,
      content: data.content || msg.content,  // ✅ 保留已有的 content
      isStreaming: false,
      message_id: data.message_id
    }
  }
  return msg
})

if (idx === -1 && streamingMessageRef.current) {
  newMessages.push({
    ...streamingMessageRef.current,
    content: data.content || streamingMessageRef.current.content,  // ✅ 同上
    isStreaming: false,
    message_id: data.message_id
  })
}
```

---

## 🧪 测试结果

### 测试场景
- 模型：qwen3.5-plus
- 消息：`请执行命令 'echo hello' 并告诉我结果`
- 配置：传入 soul.md（包含"调用工具前告知用户"的规则）

### 优化前

```
事件统计：
  start: 2
  chunk: 7
  tool_call: 1
  tool_result: 1
  complete: 1

Content 分布：
  工具调用前的 chunk 数：0  ← 丢失
  工具调用后的 chunk 数：7

完整响应：
命令执行成功！结果是：

**hello**

命令正常完成，没有错误输出。
```

### 优化后

```
事件统计：
  start: 2
  chunk: 11  ← 增加了 4 个 chunk
  tool_call: 1
  tool_result: 1
  complete: 1

Content 分布：
  工具调用前的 chunk 数：4  ← ✅ 正确保留
  工具调用后的 chunk 数：7

工具调用前的内容：
好的，我将为您执行 'echo hello' 命令。

...

工具调用后的内容：
命令执行成功！结果是：

**hello**

命令正常完成，没有错误输出。...

完整响应：
好的，我将为您执行 'echo hello' 命令。

命令执行成功！结果是：

**hello**

命令正常完成，没有错误输出。
```

---

## 📊 优化效果对比

| 指标 | 优化前 | 优化后 | 改善 |
|------|--------|--------|------|
| 总 chunk 数 | 7 | 11 | +57% |
| 调用前 chunk 数 | 0 | 4 | ✅ |
| 调用后 chunk 数 | 7 | 7 | ✅ |
| 完整响应长度 | 46 | 66 | +43% |
| 用户体验 | ❌ 缺少告知 | ✅ 完整流畅 | ✅ |

---

## 🎯 优化要点总结

### 1. 后端关键改动
- ✅ **立即发送 content**：不等待判断是否有 tool_calls
- ✅ **保存 pre_tool_content**：在发送工具调用前保存 content
- ✅ **合并 content**：将调用前和调用后的 content 拼接

### 2. 前端关键改动
- ✅ **移除暂停逻辑**：不再因为工具调用而暂停渲染
- ✅ **保留已有 content**：使用 `||` 操作符保留已渲染的内容

### 3. 消息结构变化

**优化前**：
```python
tool_call_msg = {
    'role': 'assistant',
    'content': None,  # ❌ 丢失
    'tool_calls': tool_calls
}
```

**优化后**：
```python
tool_call_msg = {
    'role': 'assistant',
    'content': pre_tool_content,  # ✅ 保留
    'tool_calls': tool_calls
}
```

---

## 💡 使用场景

### 场景 1：复杂操作（需要告知）

```
用户：删除这个文件

AI 响应流程：
1. 发送 content："在执行删除操作前，我先帮您确认一下文件路径。"
2. 发送 tool_call：list_directory
3. 发送 tool_result：[...]
4. 发送 content："确认了，这是当前目录的文件列表..."
```

### 场景 2：简单查询（直接调用）

```
用户：现在几点了？

AI 响应流程：
1. 发送 tool_call：get_current_time
2. 发送 tool_result：16:30
3. 发送 content："现在是北京时间 16:30。"
```

---

## 🔧 相关文件

- 后端：[`backend/services/chat_service.py`](file:///Volumes/PortableSSD/vscode_project/nas_ai/backend/services/chat_service.py)
  - 第 616-628 行：立即发送 content
  - 第 715-726 行：保存 pre_tool_content
  - 第 762-810 行：合并 content

- 前端：[`frontend/src/pages/chat/index.jsx`](file:///Volumes/PortableSSD/vscode_project/nas_ai/frontend/src/pages/chat/index.jsx)
  - 第 87-132 行：移除暂停渲染逻辑
  - 第 140-168 行：保留已有 content

- 测试：[`backend/tests/test_optimized_tool_call.py`](file:///Volumes/PortableSSD/vscode_project/nas_ai/backend/tests/test_optimized_tool_call.py)

---

生成时间：2026-03-06  
优化完成 ✅
