# 向量数据库集成文档

## 概述

本次更新为 NAS AI 后端引入了向量数据库功能，支持：
- **常用工具**：每次 AI 对话都会携带的工具
- **不常用工具**：存储在向量数据库中，按需检索
- **知识库**：存储在向量数据库中，聊天时按需使用
- **增强日志**：AI 请求日志中包含被使用的工具和知识

## 主要改动

### 1. 数据模型变更

#### AI 工具表 (`ai_tools`)
- 新增字段：`is_frequent` (Boolean) - 标记是否为常用工具
  - `True`: 常用工具，每次对话都会携带
  - `False`: 不常用工具，存储在向量数据库中，按需检索

#### 知识库表 (`knowledge_base`) - 新增
- `id`: 主键
- `title`: 知识标题
- `content`: 知识内容
- `category`: 分类
- `tags`: 标签列表 (JSON)
- `extra_data`: 额外元数据 (JSON)
- `is_active`: 是否启用
- `vector_id`: 向量数据库中的 ID
- `created_at`, `updated_at`: 时间戳

### 2. 向量数据库

使用 **ChromaDB** 作为向量数据库（如果不可用则自动降级到内存存储）

- **工具集合** (`ai_tools`): 存储不常用工具的向量表示
- **知识集合** (`knowledge_base`): 存储知识的向量表示

### 3. API 端点

#### 工具管理
```
GET    /api/tools              - 获取所有工具
GET    /api/tools/available    - 获取可用的工具
POST   /api/tools/execute      - 执行工具
POST   /api/tools/init         - 初始化工具
POST   /api/tools/<id>/toggle  - 启用/禁用工具
POST   /api/tools/<id>/frequent - 设置工具为常用/不常用
POST   /api/tools/sync         - 同步工具到向量数据库
```

#### 知识库管理
```
GET    /api/knowledge              - 获取知识库列表
GET    /api/knowledge/<id>         - 获取单条知识
GET    /api/knowledge/search?q=xxx - 搜索知识
POST   /api/knowledge              - 创建知识
PUT    /api/knowledge/<id>         - 更新知识
DELETE /api/knowledge/<id>         - 删除知识
POST   /api/knowledge/<id>/toggle  - 启用/禁用知识
POST   /api/knowledge/sync         - 同步知识到向量数据库
```

#### 聊天增强
```
POST   /api/chat/<model_id>        - 发送消息（自动包含工具和知识上下文）
```

响应中新增字段：
- `used_tools`: 本次对话使用的工具列表
- `used_knowledge`: 本次对话使用的知识列表

### 4. 工作流程

#### 聊天流程
1. 用户发送消息
2. 系统获取所有**常用工具**（`is_frequent=True`）
3. 系统根据用户消息从向量数据库检索相关的**不常用工具**
4. 系统根据用户消息从向量数据库检索相关的**知识**
5. 构建包含工具和知识的系统提示词
6. 发送请求到 AI 模型
7. 记录日志（包含使用的工具和知识）
8. 返回 AI 响应及使用的工具/知识信息

#### 工具管理流程
- 设置工具为常用：`POST /api/tools/<id>/frequent` with `{"is_frequent": true}`
  - 工具会从向量数据库中移除
  - 每次对话都会携带
  
- 设置工具为不常用：`POST /api/tools/<id>/frequent` with `{"is_frequent": false}`
  - 工具会添加到向量数据库
  - 仅在相关查询时检索

#### 知识管理流程
- 创建知识后自动添加到向量数据库
- 禁用知识时自动从向量数据库移除
- 支持通过关键词搜索相关知识

### 5. 日志增强

AI 请求日志现在包含：
```
2026-03-04 12:00:00 - nas_ai - INFO - AI 请求 - 模型：gpt-4, 会话：123
2026-03-04 12:00:00 - nas_ai - INFO - 使用的工具：['get_current_time', 'list_directory']
2026-03-04 12:00:00 - nas_ai - INFO - 使用的知识：['NAS 配置指南', '网络设置说明']
```

## 使用示例

### 设置常用工具
```bash
curl -X POST http://localhost:5000/api/tools/1/frequent \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <token>" \
  -d '{"is_frequent": true}'
```

### 创建知识库
```bash
curl -X POST http://localhost:5000/api/knowledge \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <token>" \
  -d '{
    "title": "NAS 配置指南",
    "content": "NAS 配置步骤：1. 连接网络 2. 初始化磁盘 3. 创建共享文件夹",
    "category": "配置",
    "tags": ["NAS", "配置", "指南"]
  }'
```

### 搜索知识
```bash
curl "http://localhost:5000/api/knowledge/search?q=NAS 配置&limit=5" \
  -H "Authorization: Bearer <token>"
```

### 同步数据到向量数据库
```bash
# 同步工具
curl -X POST http://localhost:5000/api/tools/sync \
  -H "Authorization: Bearer <token>"

# 同步知识
curl -X POST http://localhost:5000/api/knowledge/sync \
  -H "Authorization: Bearer <token>"
```

## 降级方案

由于 ChromaDB 与 Python 3.14+ 的兼容性问题，系统会自动降级到内存存储：
- 内存存储使用关键词匹配代替向量相似度搜索
- 数据不会持久化，重启后丢失
- 建议在生产环境使用 Python 3.11-3.13 以获得完整的 ChromaDB 支持

## 依赖

```
chromadb>=0.4.0
```

如果 ChromaDB 不可用，系统会自动使用内存存储作为降级方案。

## 注意事项

1. **常用工具**应该是最频繁使用的工具（建议不超过 5 个）
2. **不常用工具**会在相关查询时被检索到
3. 知识库内容应该是有价值的参考信息
4. 定期同步工具和知识到向量数据库以确保数据一致性
5. 日志中会记录每次 AI 请求使用的工具和知识，便于审计和调试
