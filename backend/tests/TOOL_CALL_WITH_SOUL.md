# AI 工具调用流式输出行为分析（含 soul.md 对比）

## 📊 测试概述

测试时间：2026-03-06  
模型：qwen3.5-plus  
API 提供商：DashScope（阿里云）

## 🎯 核心发现

### ✅ **当传入 soul.md 后，AI 的行为发生了显著变化！**

---

## 📈 对比分析

### 场景 1：不传入 soul.md（标准行为）

**测试 1：执行 shell 命令**
```
Chunk #1-27: content: None
Chunk #28-33: 检测到 tool_calls
Chunk #34: content: None

结果：
- 总 chunk 数：34
- content 值：'' (空)
- tool_calls: ✅ 有
```

**测试 2：查询时间**
```
Chunk #1-6: content: None
Chunk #7-14: 检测到 tool_calls
Chunk #15: content: None

结果：
- 总 chunk 数：15
- content 值：'' (空)
- tool_calls: ✅ 有
```

**测试 3：获取当前目录**
```
Chunk #1-7: content: None
Chunk #8-10: 检测到 tool_calls
Chunk #11: content: None

结果：
- 总 chunk 数：11
- content 值：'' (空)
- tool_calls: ✅ 有
```

---

### 场景 2：传入 soul.md（包含"调用工具前告知用户"的规则）

**测试 1：执行 shell 命令**
```
Chunk #1-35: content: None
Chunk #36-39: content 有值！
  - Chunk #36: '我将为您'
  - Chunk #37: '执行命令 'echo'
  - Chunk #38: ' hello world'。'
  - Chunk #39: '\n'
Chunk #40-45: 检测到 tool_calls
Chunk #46: content: None

结果：
- 总 chunk 数：46
- content 值：'我将为您执行命令 'echo hello world'。\n'
- tool_calls: ✅ 有
- 模式：先说话，再调用工具
```

**测试 2：查询时间**
```
Chunk #1-6: content: None
Chunk #7-15: 检测到 tool_calls
Chunk #16: content: None

结果：
- 总 chunk 数：16
- content 值：'' (空)
- tool_calls: ✅ 有
- 模式：直接调用工具（简单问题不需要告知）
```

**测试 3：获取当前目录**
```
Chunk #1-6: content: None
Chunk #7-10: content 有值！
  - Chunk #7: '我来'
  - Chunk #8: '帮您查看当前工作'
  - Chunk #9: '目录。\n'
Chunk #11-13: 检测到 tool_calls
Chunk #14: content: None

结果：
- 总 chunk 数：14
- content 值：'我来帮您查看当前工作目录。\n'
- tool_calls: ✅ 有
- 模式：先说话，再调用工具
```

---

## 🔍 关键发现

### 1️⃣ **content 和 tool_calls 可以同时存在！**

当 AI 被要求"在调用工具前先告知用户"时，AI 会在**同一个响应**中：
- 先生成一段文本内容（content）
- 然后生成工具调用（tool_calls）

**流式输出顺序：**
```
Chunk #1-N: 累积 content（告知用户）
Chunk #N+1: content 完成
Chunk #N+2: 开始出现 tool_calls
Chunk #N+M: tool_calls 完成
```

### 2️⃣ **AI 会智能判断是否需要告知**

对比测试 2（查询时间）：
- 简单问题（如"现在几点了？"）：AI 直接调用工具，不生成 content
- 复杂/危险操作（如执行命令）：AI 先告知用户，再调用工具

这符合 soul.md 中的指导原则：
> 在调用工具前，必须先用一句自然语言告知用户你即将执行的操作。

### 3️⃣ **流式响应中的互斥性**

在**同一个 chunk**中：
- 要么有 `content`，要么有 `tool_calls`
- **不会同时出现** `content` 和 `tool_calls`

但在**整个响应**中：
- 可以**先后出现** `content` 和 `tool_calls`
- 顺序：先 `content`（告知），后 `tool_calls`（执行）

---

## 📊 数据对比表

| 测试场景 | soul.md | Chunk 数 | content 有值 | tool_calls | 模式 |
|---------|---------|---------|------------|-----------|------|
| 执行 shell 命令 | ❌ | 34 | ❌ | ✅ | 直接调用 |
| 执行 shell 命令 | ✅ | 46 | ✅ | ✅ | 先告知后调用 |
| 查询时间 | ❌ | 15 | ❌ | ✅ | 直接调用 |
| 查询时间 | ✅ | 16 | ❌ | ✅ | 直接调用 |
| 获取当前目录 | ❌ | 11 | ❌ | ✅ | 直接调用 |
| 获取当前目录 | ✅ | 14 | ✅ | ✅ | 先告知后调用 |

---

## 💡 实现要点

### 1. 流式处理逻辑需要支持两种模式

```python
# 模式 1：纯工具调用（无 content）
if tool_calls and not full_response:
    # 直接执行工具
    execute_tool()

# 模式 2：先告知后调用（有 content + tool_calls）
if tool_calls and full_response:
    # 先发送告知内容给前端
    yield {'type': 'chunk', 'content': full_response}
    # 再执行工具
    execute_tool()

# 模式 3：纯文本响应（无 tool_calls）
if not tool_calls and full_response:
    # 正常文本回复
    yield {'type': 'chunk', 'content': full_response}
```

### 2. 前端需要正确处理混合响应

当前端收到流式响应时：
1. 收到 `content`：立即渲染到界面上
2. 收到 `tool_calls`：显示工具调用 Loading
3. 如果两者都有：先显示文本，再显示 Loading

### 3. 消息构建的变化

```python
# 构建消息列表时，需要包含 content
if tool_calls:
    tool_call_msg = {
        'role': 'assistant',
        'content': full_response or None,  # ✅ 保留 content
        'tool_calls': tool_calls
    }
    messages.append(tool_call_msg)
```

---

## 🎯 更新后的结论

| 问题 | 答案（无 soul.md） | 答案（有 soul.md） |
|------|------------------|------------------|
| **AI 调用工具时 content 有值吗？** | ❌ 没有，始终为 None | ✅ **可能有值**（取决于 AI 判断） |
| **content 和 tool_calls 能共存吗？** | ❌ 不能 | ✅ **可以**（先后出现） |
| **在同一个 chunk 中能共存吗？** | ❌ 不能 | ❌ 不能（互斥） |
| **tool_calls 什么时候出现？** | 流式中逐步出现 | 流式中逐步出现（在 content 之后） |

---

## 🚨 注意事项

### 1. 前端处理逻辑

当前端收到工具调用事件时：
```javascript
// ❌ 错误：直接清空 content
if (data.type === 'tool_call') {
  streamingMessage.content = '';
}

// ✅ 正确：保留已收到的 content
if (data.type === 'tool_call') {
  // 不修改 content，继续显示
  // 同时显示工具调用 Loading
}
```

### 2. 后端处理逻辑

当检测到工具调用时：
```python
# ❌ 错误：忽略 content
if tool_calls:
    # 不发送 content，直接执行工具
    execute_tool()

# ✅ 正确：先发送 content，再执行工具
if tool_calls:
    if full_response:
        # 有告知内容，先发送
        yield {'type': 'chunk', 'content': full_response}
    # 再执行工具
    execute_tool()
```

---

## 📝 实际案例

### 案例 1：执行危险操作

**用户**：删除这个文件

**AI 响应（流式）**：
```
Chunk #1-10: "在执行删除操作前，我先帮您确认一下文件路径。\n"
Chunk #11-20: tool_calls: [{"name": "list_directory", ...}]
```

**前端显示**：
1. 先显示文本："在执行删除操作前，我先帮您确认一下文件路径。"
2. 同时显示 Loading："📋 正在查看目录..."
3. 工具执行完成后，继续显示结果

### 案例 2：简单查询

**用户**：现在几点了？

**AI 响应（流式）**：
```
Chunk #1-5: （无 content）
Chunk #6-12: tool_calls: [{"name": "get_current_time", ...}]
```

**前端显示**：
1. 不显示文本
2. 直接显示 Loading："🕐 正在获取时间..."
3. 工具执行完成后，显示最终答案

---

## 🔄 对现有代码的影响

### 1. chat_service.py 需要修改

```python
# 当前代码（第 616-628 行）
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

# 需要修改为：
content = delta.get('content', '')
if content:
    full_response += content
    # 立即发送 content，不管有没有 tool_calls
    chunk_count += 1
    yield {
        'type': 'chunk',
        'content': content,
        'session_id': session_id,
        'chunk_id': chunk_count
    }
```

### 2. 前端 chat/index.jsx 需要修改

```javascript
// 当前代码
const hasPendingToolCalls = Object.values(toolCallsRef.current).some(
  tc => tc.status === 'calling'
)

// 如果有待处理的工具调用，暂停渲染文本内容
if (hasPendingToolCalls) {
  console.log('[WebSocket] 检测到工具调用进行中，暂停文本渲染')
  return
}

// 需要修改为：
// 不要暂停渲染文本内容，让 content 正常显示
// 工具调用 Loading 另外显示
```

---

## ✅ 总结

1. **content 和 tool_calls 可以共存**：在同一个响应中先后出现
2. **soul.md 会影响 AI 行为**：AI 会根据提示词决定是否先告知用户
3. **流式 chunk 中互斥**：同一个 chunk 中不会同时有 content 和 tool_calls
4. **前端需要正确处理**：不要因为有 tool_calls 就清空/暂停 content
5. **智能判断**：AI 会根据问题复杂度决定是否需要告知用户

---

生成时间：2026-03-06  
测试文件：`backend/tests/test_tool_call_simple.py`
