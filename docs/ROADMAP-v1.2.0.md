# NAS AI 1.2.0 规划

> 本文档记录 v1.2.0 版本的技能系统重构规划，作为后续迭代的参考。

## 一、目标概述

1. **技能分类**：将技能分为系统内置技能与可安装/卸载技能
2. **技能市场**：将可安装技能迁移到独立项目 `nas-ai_skill`，作为技能市场
3. **安装/卸载**：本项目可从技能市场获取列表，自由安装和卸载技能
4. **开发手册**：编写技能开发手册，支持用户自行编写、从市场安装或上传技能包

---

## 二、技能分类

### 系统内置技能（不可卸载）

| 技能 | slug | 说明 |
|------|------|------|
| 聊天工具 | chat_tool | 使用聊天工具跟用户交互 |
| 文件操作 | file | 文件系统操作 |
| 记忆 | memory | 长期记忆管理 |
| 计划任务 | plan_task | 管理计划任务 |

### 可安装/卸载技能（迁移至 nas-ai_skill）

| 技能 | slug | 说明 |
|------|------|------|
| Emby | emby | Emby 媒体服务器管理 |
| TMDB | tmdb | TMDB 电影数据库 |
| MoviePilot | moviepilot | MoviePilot 订阅与下载 |
| Docker | docker | Docker 容器管理 |
| 证书 | certificate | 证书管理（阿里云 DV 证书） |

---

## 三、实施阶段

### 阶段一：技能分类

- 扩展 Skill 模型：增加 `source`（builtin | marketplace | custom）或 `is_builtin`
- 拆分 `init_system_skills()`：仅初始化 4 个内置技能
- 前端：内置技能不可卸载，可安装技能显示安装/卸载按钮

### 阶段二：nas-ai_skill 技能市场项目

- 独立项目结构：API、技能包存储、包格式
- 技能包 manifest 格式定义
- API：列表、详情、包下载

### 阶段三：安装/卸载能力

- 技能包存储：`workspace/installed_skills/<slug>/`
- 安装流程：拉取包 → 解压 → 写入 DB → 动态加载
- 卸载流程：删除文件、清理 DB
- 动态加载工具实现（importlib 或插件加载器）

### 阶段四：自定义技能（上传技能包）

- 上传接口：`POST /api/skills/upload`
- manifest 校验
- 前端上传入口

### 阶段五：技能开发手册

- 技能包结构、manifest 规范
- 工具开发规范（ToolRegistry、parameters、skill_config）
- 配置 schema 说明
- 打包与发布流程
- 示例技能

---

## 四、技能包格式（manifest.json）

```json
{
  "id": "emby",
  "name": "Emby",
  "slug": "emby",
  "version": "1.0.0",
  "description": "...",
  "config_schema": { },
  "tools": [
    {
      "name": "emby_search_media",
      "description": "...",
      "parameters": { }
    }
  ],
  "entry_module": "emby_tools",
  "dependencies": [],
  "min_nas_ai_version": "1.0.0"
}
```

---

## 五、技术难点与建议

| 难点 | 建议 |
|------|------|
| 工具代码动态加载 | 优先用 importlib 加载项目内或 workspace 下的模块 |
| 依赖管理 | 初期要求技能仅使用 nas-ai 已有依赖 |
| 版本兼容 | manifest 声明 min_nas_ai_version，安装时校验 |
| 卸载后工具残留 | 改为按技能动态收集工具，或接受重启后生效 |

---

## 六、实施顺序

1. 扩展 Skill 模型，增加 source/is_builtin
2. 拆分 init_system_skills，只保留 4 个内置技能
3. 创建 nas-ai_skill 项目骨架 + 技能包格式
4. 将 Emby、TMDB 等迁移为技能包，放入 nas-ai_skill
5. nas-ai 实现「从市场获取列表 + 安装」
6. nas-ai 实现「上传技能包」安装
7. 编写技能开发手册

---

## 七、规划审查与改进建议

> 以下为对上述规划的审查意见，供实施前参考与补充。

### 7.1 架构层面的缺口

**技能包与工具代码的关系未明确**

- 技能包是「纯元数据」还是「元数据 + 代码」？规划未明确
- 若只含 manifest：工具代码仍在本项目，安装只是「启用」已有实现
- 若含 Python 代码：需动态执行，涉及安全与沙箱
- 建议在实施前明确：技能包内容与加载策略

**工具注册与动态加载的冲突**

- 当前实现：工具在 import 时注册到 ToolRegistry，skill_executor 依赖 get_all_tools()
- 若「按技能动态收集工具」：需改造 ToolRegistry 或 get_all_tools() 的过滤逻辑
- 建议：选定方案 A（工具代码始终在 nas-ai，通过配置控制 import）或方案 B（改造 get_all_tools 按技能过滤）

### 7.2 安全相关

- **自定义技能包**：若允许上传含 Python 代码的包，存在任意代码执行风险，需补充沙箱、权限或审核流程
- **技能市场来源**：技能由谁维护、是否有审核/签名机制，规划未提及

### 7.3 升级与迁移

- **1.0.0 → 1.2.0 升级路径**：现有用户已有 Emby、TMDB 等技能在 DB 中，需设计迁移脚本，避免孤儿记录
- **技能更新机制**：已安装技能如何升级（如 1.0.0 → 1.0.1）、配置如何保留、是否支持回滚，规划未提及

### 7.4 冲突与边界情况

- **slug 冲突**：市场技能与自定义技能 slug 冲突时的处理策略
- **离线场景**：nas-ai_skill 不可达时，如何获取列表、是否支持离线安装

### 7.5 manifest 格式补充

- 建议补充字段：`author`、`license`、`icon`、`changelog`
- `entry_module` 需明确是 `app.tools.xxx` 还是相对路径
- manifest 与 entry_module 实际注册工具的一致性校验

### 7.6 实施顺序建议

- **先解决动态加载再拆技能**：第 4 步迁移前，应先实现可安装技能的加载/卸载机制
- **技能市场可后置**：若技能包为纯元数据，可先实现「上传技能包」安装，再建设 nas-ai_skill 市场

### 7.7 优先级总结

| 优先级 | 建议 |
|--------|------|
| 高 | 明确技能包是「元数据」还是「元数据+代码」 |
| 高 | 设计 1.0.0 → 1.2.0 的 DB 迁移与已有技能处理方案 |
| 高 | 明确 ToolRegistry 与动态加载/卸载的改造方案 |
| 中 | 补充技能更新、slug 冲突、离线场景的处理策略 |
| 中 | 完善 manifest 字段，并增加 manifest 与实现的校验 |
| 低 | 调整实施顺序：先实现加载机制，再迁移技能；市场可后置 |
