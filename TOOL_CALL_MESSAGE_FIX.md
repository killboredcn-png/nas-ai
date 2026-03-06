# 工具调用消息分离存储修复

## 🐛 问题描述

在 AI 调用工具时，工具调用前和调用后的回复内容被合并成了一条消息存储，导致：
1. 消息历史不够清晰
2. 无法区分工具调用前后的内容
3. 不符合对话逻辑

## ✅ 修复方案

### 1. 后端修改

**文件**: `backend/services/chat_service.py`

#### 修改前（第 809-824 行）
```python
# 合并调用前和调用后的 content
if pre_tool_content and post_tool_response:
    full_response = pre_tool_content + post_tool_response
elif post_tool_response:
    full_response = post_tool_response

# 保存最终响应
if full_response:
    ai_msg = _save_message(
        session_id=session_id,
        model_id=model_id,
        role='assistant',
        content=full_response  # 合并后的内容
    )
```

#### 修改后
```python
# 不合并调用前和调用后的 content，分开保存
# 先保存调用前的 content（如果有）
if pre_tool_content:
    pre_tool_msg = _save_message(
        session_id=session_id,
        model_id=model_id,
        role='assistant',
        content=pre_tool_content  # 调用前的回复
    )

# 保存调用后的 content（如果有）
if post_tool_response:
    ai_msg = _save_message(
        session_id=session_id,
        model_id=model_id,
        role='assistant',
        content=post_tool_response  # 调用后的回复
    )

# full_response 用于返回给前端（保持完整）
if pre_tool_content and post_tool_response:
    full_response = pre_tool_content + post_tool_response
elif post_tool_response:
    full_response = post_tool_response
elif pre_tool_content:
    full_response = pre_tool_content

# 如果没有工具调用，保存正常响应
if not executed_tool_results and full_response:
    ai_msg = _save_message(
        session_id=session_id,
        model_id=model_id,
        role='assistant',
        content=full_response
    )
```

#### WebSocket 响应修改（第 866-873 行）
```python
# 发送完整响应事件
# 如果有工具调用，content 应该是 post_tool_response（最后一条消息的内容）
# 如果没有工具调用，content 是 full_response
complete_content = post_tool_response if executed_tool_results else full_response
yield {
    'type': 'complete',
    'content': complete_content,
    'session_id': session_id,
    'message_id': ai_msg.id if ai_msg else None,
    'chunk_count': chunk_count
}
```

### 2. 前端逻辑

前端逻辑无需修改，因为：
- `handleWsToolCall` 在检测到工具调用时，会结束当前的流式消息（调用前的 content）
- 工具调用完成后，`handleWsResponseChunk` 会自动创建新的流式消息（调用后的 content）
- 前端已经正确处理了这种情况

## 📊 存储结构

### 修改前
```
消息 1 (user): "帮我执行 pwd 命令"
消息 2 (assistant): "好的，我来帮你执行这个命令。让我先检查一下当前目录。[工具调用 JSON]当前目录是 /home/user。接下来需要我做什么？"
```

### 修改后
```
消息 1 (user): "帮我执行 pwd 命令"
消息 2 (assistant): "好的，我来帮你执行这个命令。让我先检查一下当前目录。"
消息 3 (assistant): {"type": "tool_call", "tool_name": "execute_shell_command", ...}
消息 4 (assistant): "当前目录是 /home/user。接下来需要我做什么？"
```

## ✅ 测试验证

**测试文件**: `backend/tests/test_tool_call_separate_storage.py`

**测试结果**：
```
=== 验证消息存储 ===

📋 共查询到 3 条消息:

消息 1:
  角色：assistant
  内容：好的，我来帮你执行这个命令。让我先检查一下当前目录。

消息 2:
  角色：assistant
  内容：{"type": "tool_call", ...}
  类型：工具调用 (execute_shell_command)
  状态：成功

消息 3:
  角色：assistant
  内容：当前目录是 /home/user。接下来需要我做什么？

=== 验证结果 ===
✅ 检测到 3 条 assistant 消息
✅ 成功分离为 2 条普通消息
✅ 工具调用前的内容正确
✅ 工具调用后的内容正确
✅ 检测到 1 条工具调用消息
```

## 🎯 优势

1. **逻辑清晰**：工具调用前后的回复分开存储，符合对话逻辑
2. **易于管理**：每条消息独立，便于查询和管理
3. **用户友好**：前端可以分别渲染，用户更容易理解
4. **向后兼容**：前端无需修改，自动适配新结构

## 📝 相关文件

- 后端逻辑：`backend/services/chat_service.py`
- 前端渲染：`frontend/src/pages/chat/index.jsx`
- 测试脚本：`backend/tests/test_tool_call_separate_storage.py`
- 优化文档：`TOOL_MODULE_OPTIMIZATION.md`

## 🔄 执行流程

```
用户请求
  ↓
AI 响应（调用前 content）→ 保存为消息 1
  ↓
AI 工具调用 → 保存为消息 2（JSON）
  ↓
执行工具
  ↓
AI 响应（调用后 content）→ 保存为消息 3
  ↓
返回给前端（完整内容）
```

---

修复完成时间：2026-03-06
