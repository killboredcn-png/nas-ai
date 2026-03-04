# 工具和知识库管理功能 - 完整实现文档

## 项目概述

本次更新为 NAS AI 系统添加了完整的工具和知识库管理功能，包括：
1. **后端向量数据库集成** - 支持常用工具和不常用工具的区分管理
2. **前端工具管理界面** - 可视化工具配置和管理
3. **前端知识库管理界面** - 完整的知识库 CRUD 操作

## 目录结构

### 后端新增文件
```
backend/
├── app/
│   ├── models/
│   │   └── knowledge_base.py          # 知识库数据模型
│   ├── managers/
│   │   ├── __init__.py
│   │   └── tool_manager.py            # 工具和知识库管理器
│   └── __init__.py                    # 更新：添加向量库同步
├── api/
│   ├── __init__.py                    # 更新：注册知识库蓝图
│   ├── chat.py                        # 更新：添加工具和知识检索
│   ├── tools.py                       # 更新：添加常用工具设置
│   └── knowledge.py                   # 新增：知识库 API
├── utils/
│   └── vector_store.py                # 新增：向量数据库存储
├── instance/
│   └── vector_store/                  # 向量数据库持久化目录
└── VECTOR_DB_README.md                # 后端实现文档
```

### 前端新增文件
```
frontend/
├── src/
│   ├── pages/
│   │   ├── pluginManager/
│   │   │   ├── index.jsx              # 工具管理页面
│   │   │   └── index.css              # 工具管理样式
│   │   └── knowledgeBaseManager/
│   │       ├── index.jsx              # 知识库管理页面
│   │       └── index.css              # 知识库管理样式
│   └── api/
│       └── index.js                   # 更新：添加工具和知识 API
└── FEATURE_IMPLEMENTATION.md          # 前端实现文档
```

## 核心功能

### 1. 工具管理

#### 功能特性
- ✅ 查看所有可用工具
- ✅ 启用/禁用工具
- ✅ 设置常用/不常用工具
- ✅ 同步工具到向量数据库
- ✅ 实时统计展示

#### 工作流程
```
常用工具 (is_frequent=true)
  └─> 每次 AI 对话都携带

不常用工具 (is_frequent=false)
  └─> 存储到向量数据库
  └─> AI 对话时按需检索
```

#### API 端点
```
GET    /api/tools                    # 获取工具列表
POST   /api/tools/<id>/toggle        # 启用/禁用工具
POST   /api/tools/<id>/frequent      # 设置常用/不常用
POST   /api/tools/sync               # 同步到向量数据库
```

### 2. 知识库管理

#### 功能特性
- ✅ 查看知识库列表
- ✅ 搜索知识库（标题/内容）
- ✅ 创建新知识
- ✅ 编辑知识（任意字段可修改）
- ✅ 删除知识（带确认）
- ✅ 启用/禁用知识
- ✅ 同步知识到向量数据库
- ✅ 实时统计展示

#### 数据模型
```javascript
{
  id: number,
  title: string,           // 标题（必填）
  content: string,         // 内容（必填）
  category: string,        // 分类（可选）
  tags: string[],          // 标签列表（可选）
  extra_data: object,      // 额外元数据（可选）
  is_active: boolean,      // 是否启用
  vector_id: string,       // 向量数据库 ID
  created_at: datetime,
  updated_at: datetime
}
```

#### API 端点
```
GET    /api/knowledge                 # 获取知识列表
GET    /api/knowledge/search?q=xxx    # 搜索知识
POST   /api/knowledge                 # 创建知识
PUT    /api/knowledge/<id>            # 更新知识
DELETE /api/knowledge/<id>            # 删除知识
POST   /api/knowledge/<id>/toggle     # 启用/禁用知识
POST   /api/knowledge/sync            # 同步到向量数据库
```

### 3. AI 聊天增强

#### 聊天流程
```
1. 用户发送消息
   ↓
2. 获取常用工具 (always included)
   ↓
3. 根据消息检索不常用工具 (vector DB)
   ↓
4. 根据消息检索相关知识 (vector DB)
   ↓
5. 构建系统提示词（包含工具和知识）
   ↓
6. 发送到 AI 模型
   ↓
7. 记录日志（包含使用的工具和知识）
   ↓
8. 返回响应（包含 used_tools 和 used_knowledge）
```

#### 系统提示词示例
```
You are a helpful AI assistant.

## Available Tools:
- get_current_time: 获取当前北京时间
- list_directory: 列举指定目录下的文件和文件夹
- search_files: 搜索文件（从向量数据库检索）

## Relevant Knowledge:
## NAS 配置指南
NAS 配置步骤：1. 连接网络 2. 初始化磁盘 3. 创建共享文件夹

Use the tools and knowledge above to help answer the user's questions.
```

#### 日志输出示例
```
2026-03-04 12:00:00 - nas_ai - INFO - AI 请求 - 模型：gpt-4, 会话：123
2026-03-04 12:00:00 - nas_ai - INFO - 使用的工具：['get_current_time', 'list_directory']
2026-03-04 12:00:00 - nas_ai - INFO - 使用的知识：['NAS 配置指南', '网络设置说明']
```

## 技术栈

### 后端
- **框架**: Flask + Flask-SQLAlchemy
- **向量数据库**: ChromaDB (带内存存储降级方案)
- **数据库**: MySQL/MariaDB
- **Python**: 3.10+

### 前端
- **框架**: React 18 + Vite
- **UI 库**: Ant Design
- **路由**: React Router v6
- **状态管理**: React Hooks

## 安装和配置

### 后端配置

1. 安装依赖
```bash
cd backend
source .venv/bin/activate
pip install -r requirements.txt
```

2. 数据库迁移
```bash
# 自动创建表（应用启动时）
python run.py
```

3. 初始化工具
```bash
# 访问 API 初始化工具
curl -X POST http://localhost:18123/api/tools/init \
  -H "Authorization: Bearer <token>"
```

### 前端配置

1. 安装依赖
```bash
cd frontend
npm install
```

2. 开发模式
```bash
npm run dev
```

3. 生产构建
```bash
npm run build
```

## 使用指南

### 工具管理

1. **访问工具管理页面**
   - 登录系统
   - 点击左侧菜单"工具管理"

2. **设置常用工具**
   - 找到要设置的工具
   - 点击"常用"列的开关
   - 绿色表示常用，灰色表示不常用

3. **启用/禁用工具**
   - 点击"操作"列的开关
   - 开启表示启用，关闭表示禁用

4. **同步工具**
   - 点击右上角"同步到向量数据库"按钮
   - 等待同步完成提示

### 知识库管理

1. **访问知识库管理页面**
   - 登录系统
   - 点击左侧菜单"知识库管理"

2. **创建知识**
   - 点击"新建知识"按钮
   - 填写表单：
     - 标题（必填）
     - 内容（必填，支持 Markdown）
     - 分类（可选）
     - 标签（可选）
     - 额外元数据（可选）
   - 点击"创建"按钮

3. **编辑知识**
   - 找到要编辑的知识
   - 点击"编辑"按钮
   - 修改任意字段
   - 点击"保存"按钮

4. **搜索知识**
   - 在搜索框输入关键词
   - 点击"搜索"按钮或按回车
   - 查看搜索结果

5. **删除知识**
   - 找到要删除的知识
   - 点击"删除"按钮
   - 确认删除

6. **同步知识**
   - 点击右上角"同步到向量数据库"按钮
   - 等待同步完成提示

## 最佳实践

### 工具管理
1. **常用工具设置**
   - 建议设置 3-5 个最常用的工具为"常用"
   - 例如：时间查询、文件操作等
   - 过多常用工具会增加每次对话的 token 消耗

2. **不常用工具**
   - 专业性较强的工具设为"不常用"
   - 系统会智能检索相关工具
   - 定期同步确保向量数据最新

### 知识库管理
1. **知识分类**
   - 使用统一的分类体系
   - 例如：配置、教程、FAQ、API、最佳实践

2. **标签使用**
   - 添加 2-5 个相关标签
   - 便于检索和归类

3. **内容质量**
   - 内容应准确、完整
   - 使用 Markdown 格式提高可读性
   - 定期更新过时知识

4. **同步频率**
   - 批量修改后执行同步
   - 无需每次修改都同步

## 故障排查

### 常见问题

1. **工具列表为空**
   ```bash
   # 检查工具是否初始化
   curl -X POST http://localhost:18123/api/tools/init
   ```

2. **同步失败**
   - 检查 ChromaDB 是否正常
   - 查看后端日志：`backend/logs/nas_ai_*.log`
   - 使用内存存储降级方案

3. **搜索无结果**
   - 确认知识已启用（is_active=true）
   - 检查搜索关键词是否正确
   - 尝试同步知识到向量数据库

### 日志位置
- 后端日志：`backend/logs/nas_ai_YYYY-MM-DD.log`
- 前端控制台：浏览器开发者工具

## 性能优化建议

1. **向量数据库**
   - 使用 Python 3.11-3.13 获得完整 ChromaDB 支持
   - 大量数据时考虑使用持久化存储

2. **前端性能**
   - 知识列表分页加载
   - 搜索防抖处理
   - 组件懒加载

3. **后端性能**
   - 数据库查询优化
   - 向量检索缓存
   - 异步同步任务

## 后续开发计划

- [ ] 工具参数配置界面
- [ ] 工具在线测试功能
- [ ] 知识版本历史
- [ ] 批量操作支持
- [ ] 知识导入导出
- [ ] 使用统计面板
- [ ] 高级搜索（多条件过滤）
- [ ] 知识关联推荐

## 贡献指南

提交代码前请确保：
1. 通过所有测试
2. 代码符合 ESLint/Prettier 规范
3. 更新相关文档
4. 提交信息清晰明确

## 许可证

与主项目保持一致
