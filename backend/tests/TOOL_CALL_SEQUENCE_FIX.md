# 工具调用消息顺序优化

## 问题描述

### 问题 1：消息顺序错乱
```
用户：现在几点了
[工具调用，工具结果已出]  ← 先显示
AI: 我来帮您查看当前时间。  ← 后显示（应该在前）
```

### 问题 2：前端渲染竞争条件
- WebSocket 消息发送是异步的
- 没有保证消息的先后顺序
- 工具调用消息可能先于 AI 文本到达前端

## 根本原因

1. **流式响应处理**：AI 先输出文本 chunk，然后检测到 tool_calls
2. **连续发送**：chunk 事件和 tool_call 事件连续发送，没有延迟
3. **网络传输**：WebSocket 消息是异步传输，可能乱序到达
4. **前端渲染**：前端收到消息立即渲染，没有排序机制

## 解决方案

### 1. 后端添加延迟（chat_service.py）

在发送 tool_call 之前等待一小段时间，确保 chunk 消息已经发送：

```python
# 等待一小段时间，确保前面的 chunk 消息已经发送到前端
import time
if full_response:
    logger.info(f"等待 chunk 消息发送完成 - 会话：{session_id}")
    time.sleep(0.1)  # 100ms 延迟，确保顺序

# 发送 tool_call 事件
yield {
    'type': 'tool_call',
    ...
}

# 执行工具后，也等待一下再发送 tool_result
time.sleep(0.05)  # 50ms 延迟
```

### 2. 添加 Sequence 编号（websocket_chat.py）

为每个消息添加递增的 sequence 编号，前端可以按顺序渲染：

```python
# Sequence 计数器
sequence_counter = [0]

def emit_with_sequence(event_name, data):
    """发送带 sequence 编号的事件，确保顺序"""
    sequence_counter[0] += 1
    data['sequence'] = sequence_counter[0]
    logger.debug(f"发送事件 #{sequence_counter[0]}: {event_name}")
    emit(event_name, data)

# 使用示例
emit_with_sequence('response:chunk', {...})
emit_with_sequence('tool:call', {...})
emit_with_sequence('tool:executed', {...})
```

## 消息顺序示例

### 优化前（可能乱序）
```
#1: response:chunk "我来"
#2: tool:call {name: "get_time"}  ← 可能先到达
#3: response:chunk "帮您"
#4: tool:executed {...}  ← 可能先到达
#5: response:chunk "查看"
```

### 优化后（保证顺序）
```
#1: response:chunk "我来"
#2: response:chunk "帮您"
#3: response:chunk "查看"
#4: response:chunk "当前时间。"
#5: tool:call {name: "get_time"}  ← 等待后发送
#6: tool:executed {...}  ← 等待后发送
```

## 修改文件

### 1. backend/services/chat_service.py
- 第 735-740 行：添加 100ms 延迟在 tool_call 之前
- 第 805-807 行：添加 50ms 延迟在 tool_result 之前

### 2. backend/api/websocket_chat.py
- 第 122-131 行：添加 emit_with_sequence 函数
- 第 143-499 行：所有 emit 调用改为 emit_with_sequence

## 前端配合建议

虽然后端已经添加了 sequence 编号，前端也可以实现缓冲排序：

```javascript
// 前端可以维护一个消息队列
const messageQueue = [];
let expectedSequence = 1;

socket.on('response:chunk', (data) => {
  messageQueue.push(data);
  processMessageQueue();
});

function processMessageQueue() {
  messageQueue.sort((a, b) => a.sequence - b.sequence);
  
  while (messageQueue.length > 0) {
    const msg = messageQueue[0];
    if (msg.sequence === expectedSequence) {
      // 渲染消息
      renderMessage(msg);
      messageQueue.shift();
      expectedSequence++;
    } else {
      // 等待缺失的消息
      break;
    }
  }
}
```

## 测试验证

### 测试场景 1：简单工具调用
```
用户：现在几点了
预期顺序：
1. AI: 我来帮您查看当前时间。
2. [工具调用：get_current_time]
3. [工具结果：14:30]
```

### 测试场景 2：多轮工具调用
```
用户：检查磁盘并清理
预期顺序：
1. AI: 我先检查磁盘空间。
2. [工具调用：check_disk]
3. [工具结果：空间不足]
4. AI: 开始清理文件。
5. [工具调用：clean_files]
6. [工具结果：清理完成]
7. AI: 清理完成，释放了 1GB 空间。
```

## 性能影响

- **延迟增加**：每次工具调用增加 100-150ms 延迟
- **用户体验**：消息顺序正确，体验更好
- **可接受性**：100ms 延迟用户几乎感知不到

## 注意事项

1. **延迟时间**：100ms 是经验值，可以根据实际情况调整
2. **网络状况**：网络差的情况下可能需要更长的延迟
3. **前端实现**：前端最好也实现消息排序机制
4. **调试**：可以通过 sequence 编号调试消息顺序问题

## 日志示例

```
2026-03-07 11:30:00 - 等待 chunk 消息发送完成 - 会话：123
2026-03-07 11:30:00 - 发送事件 #1: response:start
2026-03-07 11:30:00 - 发送事件 #2: response:chunk
2026-03-07 11:30:00 - 发送事件 #3: response:chunk
2026-03-07 11:30:00 - 发送事件 #4: response:chunk
2026-03-07 11:30:00 - 发送事件 #5: tool:call
2026-03-07 11:30:00 - 发送事件 #6: tool:executed
```

通过日志中的 sequence 编号，可以轻松追踪消息顺序问题。
