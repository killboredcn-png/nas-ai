# 前端工具调用功能实现总结

## 概述

已完成前端与后端的工具调用功能集成，当 AI 需要调用工具时，前端会：
1. 显示工具调用卡片（包含参数、状态）
2. 自动执行工具（调用后端 API）
3. 将执行结果返回给后端
4. 接收 AI 看到工具结果后的继续响应

## 新增组件

### 1. ToolCallDisplay 组件
**位置**: `src/components/ToolCallDisplay.jsx`

展示工具调用的专用组件，支持三种状态：
- **calling**: 正在执行（蓝色，显示加载动画）
- **completed**: 执行成功（绿色，显示结果）
- **failed**: 执行失败（红色，显示错误信息）

**属性**:
```jsx
{
  toolName: string,      // 工具名称
  arguments: object,     // 工具参数
  status: string,        // 状态：'calling' | 'completed' | 'failed'
  result: any,          // 执行结果
  error: string         // 错误信息
}
```

### 2. 样式文件
**位置**: `src/components/ToolCallDisplay.css`

包含工具卡片的完整样式，支持明暗主题。

## 修改的文件

### 1. Chat 页面 (`src/pages/chat/index.jsx`)

**新增状态**:
```jsx
const [pendingToolCalls, setPendingToolCalls] = useState({})
const toolCallsRef = useRef({})
```

**工具调用处理逻辑**:
- 监听 `tool:call` WebSocket 事件
- 添加工具调用消息到聊天列表
- 根据工具名称调用相应的 API
- 更新工具状态（calling → completed/failed）
- 发送执行结果给后端

**消息渲染**:
```jsx
{msg.role === 'tool_call' ? (
  <ToolCallDisplay
    toolName={msg.tool_name}
    arguments={msg.arguments}
    status={msg.status}
    result={msg.result}
    error={msg.error}
  />
) : ...}
```

### 2. WebSocket 服务 (`src/utils/websocket.js`)

**更新方法**:
```javascript
sendToolResult(callId, toolName, result, sessionId, success = true)
```
- 新增 `success` 参数，支持发送失败状态

### 3. API 模块 (`src/api/index.js`)

**新增 toolsAPI**:
```javascript
export const toolsAPI = {
  getCurrentTime: (format) => ...,
  listDirectory: (path, includeHidden) => ...
}
```

### 4. 聊天样式 (`src/pages/chat/Chat.css`)

**新增工具消息样式**:
```css
.message.tool_call .message-avatar {
  background: #1890ff;
}
```

## 工具调用流程

```
用户发送消息
    ↓
AI 响应（流式）
    ↓
AI 决定调用工具
    ↓
后端发送 tool:call 事件
    ↓
前端显示工具调用卡片（calling 状态）
    ↓
前端调用 toolsAPI 执行工具
    ↓
工具执行完成
    ↓
更新卡片状态（completed/failed）
    ↓
发送 tool:result 给后端
    ↓
后端将工具结果发送给 AI
    ↓
AI 继续响应（流式）
    ↓
显示最终结果
```

## 支持的工具

### 1. get_current_time
获取当前时间
- **参数**: `format` (可选) - 时间格式
- **返回**: `{ time: string }`

### 2. list_directory
列举目录内容
- **参数**: 
  - `path` (必填) - 目录路径
  - `include_hidden` (可选) - 是否包含隐藏文件
- **返回**: `{ items: array, total: number }`

## UI 展示效果

### 工具调用中
```
┌─────────────────────────────────────┐
│ 🔧 获取当前时间                     │
│    get_current_time          ⏳     │
├─────────────────────────────────────┤
│ 正在执行工具...                     │
│                                     │
│ 参数                                │
│ format: %Y-%m-%d %H:%M:%S          │
└─────────────────────────────────────┘
```

### 工具执行成功
```
┌─────────────────────────────────────┐
│ 🔧 获取当前时间               ✅    │
│    get_current_time                 │
├─────────────────────────────────────┤
│ 参数                                │
│ format: %Y-%m-%d %H:%M:%S          │
│                                     │
│ 执行结果                            │
│ {                                   │
│   "time": "2026-03-05 14:30:00"    │
│ }                                   │
└─────────────────────────────────────┘
```

### 工具执行失败
```
┌─────────────────────────────────────┐
│ 🔧 列举目录                   ❌    │
│    list_directory                   │
├─────────────────────────────────────┤
│ 参数                                │
│ path: /root/secret                  │
│                                     │
│ 执行失败                            │
│ 不允许访问该路径：/root/secret      │
└─────────────────────────────────────┘
```

## 扩展新工具

添加新工具支持的步骤：

### 1. 后端添加工具
在 `backend/app/tools/` 目录下创建工具类

### 2. 前端添加 API
在 `src/api/index.js` 的 `toolsAPI` 中添加方法：
```javascript
export const toolsAPI = {
  // ... 现有工具
  yourNewTool: (param1, param2) =>
    request(`${API_BASE}/tools/your_new_tool`, {
      method: 'POST',
      body: JSON.stringify({ param1, param2 }),
    }),
}
```

### 3. 前端添加执行逻辑
在 `src/pages/chat/index.jsx` 的 `handleWsToolCall` 中添加 case：
```javascript
switch (tool_name) {
  // ... 现有工具
  case 'your_new_tool': {
    const res = await toolsAPI.yourNewTool(args.param1, args.param2)
    result = res
    break
  }
}
```

## 注意事项

1. **错误处理**: 工具执行失败时会发送失败状态给后端，AI 会给出友好的错误提示
2. **多个工具调用**: AI 可能一次性调用多个工具，每个工具独立显示和执行
3. **超时处理**: 如果工具执行时间过长，建议在后端设置超时机制
4. **安全性**: 敏感工具（如文件操作）需要在后端进行权限验证

## 测试建议

1. 测试时间查询工具：发送"现在几点了？"
2. 测试目录列举工具：发送"查看 /tmp 目录下有哪些文件"
3. 测试错误处理：发送"查看 /root/secret 目录"（应该失败）
4. 测试多工具调用：发送"先查看时间，然后列出 /tmp 目录"

## 后续优化

1. ⏳ 添加工具调用历史记录
2. ⏳ 支持手动重试失败的工具
3. ⏳ 添加工具调用确认（危险操作）
4. ⏳ 支持取消正在执行的工具
5. ⏳ 添加工具调用性能统计
