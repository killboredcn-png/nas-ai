# 钉钉接入指南

钉钉支持 **Stream 流式接入**，客户端主动连接钉钉服务器，通过 WebSocket 接收消息。**无需公网 IP 或域名**，适合 NAS 等内网部署。

## 配置参数说明

| 参数 | 说明 | 获取方式 |
|------|------|----------|
| Client ID | 应用唯一标识（对应旧版 AppKey） | 钉钉开放平台 → 应用详情 → 应用信息 |
| Client Secret | 应用密钥（对应旧版 AppSecret） | 钉钉开放平台 → 应用详情 → 应用信息 |

## 接入步骤

### 1. 创建应用

1. 登录 [钉钉开放平台](https://open.dingtalk.com/)
2. 进入 **应用开发** → **企业内部开发** → **H5 微应用** 或 **机器人**
3. 创建应用，填写应用名称、描述等
4. 在应用详情页 **应用信息** 中获取 **Client ID** 和 **Client Secret**

### 2. 配置 Stream 推送

1. 在应用管理中找到 **Stream 推送** 或 **流式接入** 配置
2. 开通 Stream 模式
3. 无需配置回调 URL，通过 WebSocket 建立长连接

### 3. 连接流程简述

1. 使用 Client ID 和 Client Secret 向钉钉 API 注册连接
2. 获取 endpoint 和 ticket
3. 使用 ticket 建立 WebSocket 连接
4. 通过连接接收消息推送

## 优势

- **无需公网**：客户端主动连接钉钉服务器
- **内网友好**：NAS 等内网环境可直接使用
- **实时推送**：WebSocket 长连接，消息即时送达

## 相关文档

- [钉钉 Stream 模式概述](https://open.dingtalk.com/document/stream/stream-mode-overview)
- [配置 Stream 推送](https://open.dingtalk.com/document/development/configure-stream-push)
