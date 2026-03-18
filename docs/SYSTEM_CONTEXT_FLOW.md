# Soul、Rule 与 System Context 写入 AI 上下文的流程

## 一、数据来源

| 内容 | 来源 | 路径/表 |
|------|------|---------|
| **soul（灵魂记忆）** | 文件 | `workspace/soul.md` |
| **rules（沟通规则）** | 文件 | `workspace/rules.md` |
| **system_context（系统上下文）** | 数据库 | `system_context` 表，`is_active=True` 的记录 |
| **当前时间** | 运行时 | `utils.datetime_utils.now_beijing()` |
| **短期/长期记忆** | 数据库 + 文件 | `memory` 服务 + `workspace/memory/YYYY-MM-DD.md` |

## 二、写入流程（`build_system_messages`）

核心逻辑在 `backend/services/chat_service/context.py` 的 `build_system_messages()`：

```
1. 若 enable_memory=True：
   - 加载 soul.md → 追加 system 消息 "# AI 灵魂记忆\n\n{soul}"
   - 加载 rules.md → 追加 system 消息 "# AI 沟通规则\n\n{rules}"
   - 加载短期/长期记忆 → 若有则追加一条 system 消息

2. 追加 system_context（数据库）→ "## 系统上下文\n\n..."

3. 追加当前时间 → "【当前时间】YYYY-MM-DD HH:MM:SS 北京时间..."

4. 追加模式说明 → "## 当前模式：聊天/任务模式..."
```

最终发送给模型的是 **多条** `role: 'system'` 的消息，顺序为：

```
messages = [
  { role: 'system', content: '# AI 灵魂记忆\n\n...' },
  { role: 'system', content: '# AI 沟通规则\n\n...' },
  { role: 'system', content: '# 短期/长期记忆...' },  // 若有
  { role: 'system', content: '## 系统上下文\n\n...' },
  { role: 'system', content: '【当前时间】...' },
  { role: 'system', content: '## 当前模式：...' },
  ... history_messages (user/assistant)
]
```

## 三、为何部分模型（如 MiniMax-M2.5）读不到 system 内容？

1. **多条 system 消息**：当前实现会发送 5–7 条 system 消息。部分模型（如 MiniMax）文档建议使用 **单条** system 消息，可能只处理第一条或对后续 system 消息支持不完整。
2. **顺序**：若模型只取第一条 system，则 soul 会被读取，但 system_context、时间等排在后面的可能被忽略。
3. **API 兼容性**：MiniMax 有 OpenAI 兼容接口，但实现细节可能与 OpenAI 不同，对多 system 消息的处理可能不一致。

## 四、建议方案

将多条 system 消息 **合并为一条**，确保所有模型都能收到完整上下文：

```
单条 system 消息内容 = soul + rules + 记忆 + system_context + 时间 + 模式
```

这样即使模型只处理一条 system 消息，也能拿到全部信息。
