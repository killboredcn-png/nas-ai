# AI 聊天工具调用前的消息保存修复

## 问题描述

当 AI 调用工具前先说一句话（如"我将为你查询文件列表"），这句话在前端会显示，但**没有保存到数据库**，导致刷新页面后这句话消失。

### 示例场景

```
用户：F:\ipv6\电视 app 下面有什么文件
AI: 我将为你查询文件列表  ← 这句话前端显示但数据库未保存
[调用工具 list_files]
AI: 这个目录下面有 xxxxx  ← 这句话保存了
```

刷新页面后：
```
用户：F:\ipv6\电视 app 下面有什么文件
AI: 这个目录下面有 xxxxx  ← "我将为你查询文件列表"消失了
```

## 根本原因

1. **流式响应处理**：AI 的响应是流式的，先输出"我将为你查询文件列表"，然后输出 tool_calls
2. **消息保存时机**：原代码只在对话完全结束时保存一次 `final_response_content`
3. **工具调用中断**：当检测到工具调用时，生成器可能提前返回（等待用户交互），导致前面的内容未保存

## 修复方案

### 1. 工具调用前立即保存（user_confirm/ask_user）

对于需要用户交互的工具（user_confirm、ask_user），在返回之前立即保存 AI 的话语：

```python
if tool_name in ['user_confirm', 'ask_user']:
    # 保存工具调用前的 AI 响应到数据库
    if full_response:
        pre_tool_msg = _save_message(
            session_id=session_id,
            model_id=model_id,
            role='assistant',
            content=full_response
        )
        logger.info(f"AI 工具调用前的响应已保存 - 会话：{session_id}")
    
    # ... 保存工具调用记录 ...
    
    return  # 等待用户交互
```

### 2. 每轮工具执行后保存（自动执行工具）

对于自动执行的工具，在工具执行完成后保存：

```python
# 保存调用工具前的 AI 响应（如果有的话）
if full_response and executed_tool_results:
    pre_tool_msg = _save_message(
        session_id=session_id,
        model_id=model_id,
        role='assistant',
        content=full_response
    )
    logger.info(f"AI 工具调用前的响应已保存 - 会话：{session_id}")
```

### 3. 最终响应保存

对话结束时，保存最终的响应内容：

```python
if final_response_content:
    ai_msg = _save_message(
        session_id=session_id,
        model_id=model_id,
        role='assistant',
        content=final_response_content
    )
elif executed_tool_results:
    # 如果只有工具调用没有最终响应，记录工具执行摘要
    tool_summary = f"已执行工具：{', '.join([t['tool_name'] for t in executed_tool_results])}"
    ai_msg = _save_message(
        session_id=session_id,
        model_id=model_id,
        role='assistant',
        content=tool_summary
    )
```

## 修复后的效果

### 场景 1：需要用户确认的工具

```
用户：删除这个文件
数据库消息：
  1. 用户：删除这个文件
  2. AI: 我将为你删除文件，请确认  ← 已保存 ✓
  3. AI: {tool_call: user_confirm}  ← 工具调用记录
```

### 场景 2：自动执行的工具

```
用户：F:\ipv6\电视 app 下面有什么文件
数据库消息：
  1. 用户：F:\ipv6\电视 app 下面有什么文件
  2. AI: 我将为你查询文件列表  ← 已保存 ✓
  3. AI: {tool_call: list_files, result: {...}}  ← 工具调用结果
  4. AI: 这个目录下面有 xxxxx  ← 已保存 ✓
```

### 场景 3：多轮工具调用

```
用户：检查磁盘空间并清理
数据库消息：
  1. 用户：检查磁盘空间并清理
  2. AI: 我先检查磁盘空间  ← 已保存 ✓
  3. AI: {tool_call: check_disk, result: {...}}  ← 工具 1 结果
  4. AI: 空间不足，开始清理  ← 已保存 ✓
  5. AI: {tool_call: clean_files, result: {...}}  ← 工具 2 结果
  6. AI: 清理完成，释放了 1GB 空间  ← 已保存 ✓
```

## 修改文件

- `backend/services/chat_service.py`
  - `_save_tool_call()` - 新增函数，保存等待用户交互的工具调用
  - `_save_tool_call_result()` - 保存工具调用结果
  - `chat_stream_advanced()` - 优化保存逻辑

## 测试验证

1. **测试工具调用前的消息保存**
   - 发送需要调用工具的消息
   - 检查数据库中是否有工具调用前的 AI 消息
   - 刷新页面验证消息是否还在

2. **测试多轮工具调用**
   - 发送需要多次调用工具的消息
   - 检查每轮对话是否都保存到数据库

3. **测试用户交互工具**
   - 发送需要确认的操作
   - 检查确认消息是否保存

## 注意事项

1. **消息顺序**：数据库中的消息按 `created_at` 排序，确保显示顺序正确
2. **消息去重**：避免重复保存相同内容
3. **工具调用记录**：使用 JSON 格式存储工具调用和结果，便于查询
