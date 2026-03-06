# AI 工具调用流式输出行为分析报告

## 📊 测试概述

测试时间：2026-03-06  
模型：qwen3.5-plus  
API 提供商：DashScope（阿里云）

## 🔍 核心发现

### 1️⃣ **content 字段在工具调用时的行为**

**结论：当 AI 决定调用工具时，`content` 字段始终为 `None`，不会有值。**

从测试结果可以看到：

```
测试 1: 执行 shell 命令（38 个 chunk）
- Chunk #1-32: content: None
- Chunk #33-37: 检测到 tool_calls，content: None
- Chunk #38: content: None
- 完整 content: '' (空字符串)

测试 2: 查询时间（15 个 chunk）
- Chunk #1-6: content: None
- Chunk #7-14: 检测到 tool_calls，content: None
- Chunk #15: content: None
- 完整 content: '' (空字符串)

测试 3: 获取当前目录（10 个 chunk）
- Chunk #1-7: content: None
- Chunk #8-9: 检测到 tool_calls，content: None
- Chunk #10: content: None
- 完整 content: '' (空字符串)
```

### 2️⃣ **tool_calls 内容出现的时间**

**结论：tool_calls 在流式响应中分多个 chunk 逐步出现，按索引累积。**

#### 出现模式：

```
Chunk #33: 首次检测到 tool_calls
  {
    "id": "call_ee40231810a647aca6127f24",
    "type": "function",
    "function": {
      "name": "execute_shell_command",
      "arguments": ""  // 初始为空
    }
  }

Chunk #34: 累积参数（第一部分）
  "arguments": "{\"command\": \"echo hello"

Chunk #35: 累积参数（第二部分）
  "arguments": "{\"command\": \"echo hello world"

Chunk #36: 累积参数（第三部分）
  "arguments": "{\"command\": \"echo hello world\""

Chunk #37: 累积参数（完成）
  "arguments": "{\"command\": \"echo hello world\"}"
```

### 3️⃣ **流式响应的完整流程**

```
┌─────────────────────────────────────────────────────────┐
│ 1. 发送请求（包含 tools schema）                         │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│ 2. 接收流式响应                                          │
│    - Chunk #1-N: content 均为 None                       │
│    - 某个 Chunk 开始：出现 tool_calls 字段               │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│ 3. 流式累积 tool_calls                                   │
│    - 按 index 索引累积多个工具调用                        │
│    - 每个 chunk 包含部分数据：                           │
│      * 第一个 chunk: id, type, function.name            │
│      * 后续 chunks: function.arguments (逐步拼接)       │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│ 4. 响应结束（[DONE]）                                    │
│    - 此时 tool_calls 完全累积完成                        │
│    - content 仍为 None（或空字符串）                     │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│ 5. 执行工具调用                                          │
│    - 解析完整的 arguments JSON                           │
│    - 执行对应的工具函数                                  │
│    - 获取执行结果                                        │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│ 6. 发送工具结果给 AI（第二次请求）                       │
│    - 添加 assistant 消息（包含 tool_calls）              │
│    - 添加 tool 消息（包含执行结果）                      │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│ 7. 接收 AI 的最终响应（流式）                            │
│    - 此时 content 字段有值                               │
│    - 正常流式输出文本内容                                │
└─────────────────────────────────────────────────────────┘
```

## 📝 代码实现要点

### 1. 流式累积 tool_calls 的正确方式

```python
tool_calls = []

for line in response.iter_lines():
    # ... 解析 chunk ...
    
    delta = choices[0].get('delta', {})
    
    # 检测 tool_calls
    if 'tool_calls' in delta and delta['tool_calls']:
        for tc in delta['tool_calls']:
            index = tc.get('index')
            
            # 如果这个索引还没有，创建新条目
            if len(tool_calls) <= index:
                tool_calls.append({
                    'id': '',
                    'type': 'function',
                    'function': {
                        'name': '',
                        'arguments': ''
                    }
                })
            
            # 累积数据（关键：逐步拼接）
            if 'id' in tc and tc['id']:
                tool_calls[index]['id'] = tc['id']
            if 'type' in tc and tc['type']:
                tool_calls[index]['type'] = tc['type']
            if 'function' in tc:
                if 'name' in tc['function'] and tc['function']['name']:
                    tool_calls[index]['function']['name'] = tc['function']['name']
                if 'arguments' in tc['function'] and tc['function']['arguments']:
                    tool_calls[index]['function']['arguments'] += tc['function']['arguments']
```

### 2. 判断是否有工具调用

```python
# 错误方式：在流式过程中判断
if has_tool_calls:
    # 不发送 content
else:
    yield {'type': 'chunk', 'content': content}

# 正确方式：等待响应结束后判断
if tool_calls:
    # 有工具调用，不处理 content
    # 执行工具...
else:
    # 没有工具调用，正常处理 content
    yield {'type': 'chunk', 'content': full_response}
```

### 3. 工具调用完成后继续对话

```python
# 构建消息列表
messages = []

# 添加历史消息...

# 添加工具调用消息（assistant role with tool_calls）
if tool_calls:
    tool_call_msg = {
        'role': 'assistant',
        'content': None,  # 注意：这里是 None
        'tool_calls': tool_calls  # 完整的工具调用列表
    }
    messages.append(tool_call_msg)
    
    # 添加每个工具的结果（tool role）
    for tool_call in tool_calls:
        tool_call_id = tool_call.get('id')
        if tool_call_id in tool_results:
            tool_result_msg = {
                'role': 'tool',
                'tool_call_id': tool_call_id,
                'content': json.dumps(tool_result_data['result'], ensure_ascii=False)
            }
            messages.append(tool_result_msg)

# 第二次调用 API 获取最终响应
response2 = requests.post(
    f'{api_base}/chat/completions',
    headers=headers,
    json={'messages': messages, ...},
    stream=True
)

# 这次的流式响应中，content 字段会有值
```

## 🎯 关键结论

| 问题 | 答案 |
|------|------|
| **AI 调用工具时 content 有值吗？** | ❌ **没有**，content 始终为 None |
| **tool_calls 什么时候出现？** | 在流式响应的某个 chunk 开始，分多个 chunk 逐步出现 |
| **如何判断 AI 要调用工具？** | 检测 delta 中是否有 `tool_calls` 字段 |
| **如何获取完整的 tool_calls？** | 按 index 索引累积，arguments 需要字符串拼接 |
| **何时发送 content 给前端？** | 确认没有 tool_calls 后，或在工具调用完成后的第二次响应中 |

## 💡 最佳实践

1. **不要过早发送 content**：在确认没有 tool_calls 之前，不要将 content 发送给前端
2. **正确累积 tool_calls**：使用 index 索引，按 chunk 逐步拼接 arguments
3. **区分两种响应**：
   - 第一次响应：可能有 tool_calls，content 为 None
   - 第二次响应：工具执行后的最终响应，content 有值
4. **消息格式要正确**：
   - assistant 消息：`{'role': 'assistant', 'content': None, 'tool_calls': [...]}`
   - tool 消息：`{'role': 'tool', 'tool_call_id': '...', 'content': '...'}`

## 📋 测试数据汇总

| 测试场景 | Chunk 数 | 有 tool_calls | content 值 | 工具名称 |
|---------|---------|-------------|-----------|---------|
| 执行 shell 命令 | 38 | ✅ | None | execute_shell_command |
| 查询时间 | 15 | ✅ | None | get_current_time |
| 获取当前目录 | 10 | ✅ | None | get_current_directory |

**总计测试：3 次**  
**成功检测工具调用：3 次（100%）**  
**content 有值：0 次（0%）**

---

生成时间：2026-03-06  
测试文件：`backend/tests/test_tool_call_simple.py`
