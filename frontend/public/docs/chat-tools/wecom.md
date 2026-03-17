# 企业微信接入指南

企业微信采用 **回调模式** 接收消息，需要配置公网可访问的 URL。若服务部署在内网（如 NAS），需通过 ECS + Nginx 转发或 FRP 等方式暴露接口。

## 配置参数说明

| 参数 | 说明 | 获取方式 |
|------|------|----------|
| 企业ID (CorpID) | 企业唯一标识 | 企业微信管理后台 → 我的企业 → 企业信息 |
| 应用凭证 (CorpSecret) | 应用密钥 | 应用管理 → 自建应用 → 应用详情 |
| 应用ID (AgentID) | 应用身份标识 | 应用管理 → 自建应用 → 应用详情 |
| 消息校验 Token | 与企业微信后台一致，用于回调验证 | 自定义 32 位随机字符串 |
| EncodingAESKey | 与企业微信后台一致，用于消息加解密 | 企业微信后台随机生成 |
| 服务器公网地址 | 企业微信可访问的回调根地址 | 如 `https://云服务器域名:18123` |
| API 请求代理 | 发送消息时经此代理，满足 IP 白名单 | 如 `http://云服务器IP:3128` 或 `http://用户:密码@云服务器IP:3128`（NAS 部署时必填） |

## 接入步骤

### 1. 创建自建应用

1. 登录 [企业微信管理后台](https://work.weixin.qq.com/)
2. 进入 **应用与小程序** → **应用** → **自建**
3. 点击 **创建应用**，填写应用名称、Logo、可见范围等
4. 创建后在应用详情页获取 **AgentID** 和 **CorpSecret**

### 2. 在本系统添加企业微信聊天工具

1. 在 **聊天工具配置** 页面点击 **添加工具**，选择 **企业微信**
2. 填写 **企业ID**、**应用凭证**、**应用ID**
3. **重要**：填写 **消息校验 Token**（建议 32 位随机字符串）和 **EncodingAESKey**（43 位字符，可在企业微信后台随机生成）
4. 保存后，在编辑弹窗或工具卡片中查看 **接收消息回调 URL**（格式：`http(s)://你的域名:端口/api/wechat/callback/工具ID`）

### 3. 在企业微信后台配置接收消息

1. 在应用详情页找到 **接收消息**
2. 点击 **设置 API 接收**
3. 填写以下信息（需与上一步在本系统的配置一致）：
   - **URL**：复制本系统显示的「接收消息回调 URL」
   - **Token**：与上一步填写的「消息校验 Token」完全一致
   - **EncodingAESKey**：与上一步填写的「EncodingAESKey」完全一致
4. 点击保存，企业微信会向该 URL 发送验证请求；验证通过后配置生效

### 4. 云服务器中转方案（NAS 内网部署必读）

NAS 部署在内网时，企业微信无法直接访问，且调用 API 的出口 IP 需在白名单内。推荐使用**云服务器中转**，同时解决「接收消息」和「发送消息」两个问题。

#### 4.1 整体架构

```
企业微信 ←→ 云服务器 ←→ NAS（本系统）
         ↑           ↑
    接收：回调请求    发送：经代理转发
    发送：API 调用    接收：FRP/Nginx 转发
```

- **接收消息**：企业微信 → 云服务器（FRP/Nginx）→ NAS 回调接口
- **发送消息**：NAS → 云服务器 HTTP 代理 → 企业微信 API（出口 IP 为云服务器）

#### 4.2 云服务器：接收消息转发（二选一）

**方案 A：FRP 内网穿透**

1. 云服务器安装 frps，NAS 安装 frpc
2. frpc 配置将云服务器某端口（如 18123）转发到 NAS 的 18123
3. 回调 URL 填写：`https://云服务器IP或域名:18123/api/wechat/callback/工具ID`

**方案 B：Nginx 反向代理**

1. 云服务器安装 Nginx，配置反向代理
2. 将 `/api/wechat/` 转发到 `http://NAS内网IP:18123`（需云服务器与 NAS 同内网，或通过 VPN/FRP 可达）
3. 回调 URL 填写：`https://云服务器域名/api/wechat/callback/工具ID`

#### 4.3 云服务器：HTTP 代理（发送消息用）

企业微信要求调用 API 的出口 IP 在白名单内。NAS 出口 IP 通常与云服务器不同，需通过代理使请求从云服务器发出。

##### ⚠️ 安全警告：Squid 代理必须加保护

**未加保护的 Squid 代理可被任何人滥用**，用于：
- 匿名访问任意网站（消耗你的带宽和流量）
- 发起恶意请求、爬虫、攻击等
- 导致云服务器 IP 被封禁或产生异常费用

**务必按下方配置添加访问限制**，禁止使用 `acl xxx src 0.0.0.0/0` 开放全网。

| 场景 | 推荐方案 |
|------|----------|
| NAS 出口 IP 固定（如专线、固定公网 IP） | IP 白名单 + 目标域名限制 |
| NAS 出口 IP 不固定（家庭宽带、PPPoE 等） | **Basic 认证** + 目标域名限制 |

##### Squid 部署步骤（CentOS/RHEL）

```bash
# 安装
sudo yum install squid -y

# 编辑配置
sudo vi /etc/squid/squid.conf
```

在文件**开头**添加（不要加 `#` 注释符）：

**推荐配置（IP 白名单 + 目标域名限制）：**

```
http_port 3128

# 1. 仅允许 NAS 使用代理（必做）
acl nas_allowed src NAS公网IP/32
# 若 NAS 出口 IP 不固定，可写多个或使用 CIDR，如：
# acl nas_allowed src 123.45.67.89/32
# acl nas_allowed src 10.0.0.0/8

# 2. 仅允许访问企业微信 API（强烈建议，防止代理被滥用）
# 企业微信 API 主域名为 qyapi.weixin.qq.com
acl wecom_dst dstdomain .weixin.qq.com .wechat.com
http_access allow nas_allowed wecom_dst
http_access deny nas_allowed

# 3. 拒绝其他所有请求
http_access deny all
```

> 将 `NAS公网IP` 替换为 NAS 实际出口 IP（可在 NAS 上执行 `curl ifconfig.me` 查看）。若 NAS 通过 FRP 等出网，出口 IP 可能为云服务器内网 IP，需根据实际网络填写。

##### NAS 出口 IP 不固定时：使用 Basic 认证

家庭宽带、PPPoE 等场景下 NAS 出口 IP 经常变动，无法用 IP 白名单。可改用 **Squid Basic 认证**：

```bash
# 1. 安装 htpasswd 工具（CentOS/RHEL 需单独安装）
sudo yum install httpd-tools -y
# Ubuntu/Debian 使用：sudo apt install apache2-utils -y

# 2. 创建密码文件（用户名自定，如 nas_wecom）
sudo htpasswd -c /etc/squid/passwd nas_wecom
# 按提示输入密码；-c 表示新建文件，追加用户时不要加 -c

# 3. 设置权限
sudo chmod 644 /etc/squid/passwd
```

在 `/etc/squid/squid.conf` 开头添加：

```
http_port 3128

# Basic 认证
auth_param basic program /usr/lib64/squid/basic_ncsa_auth /etc/squid/passwd
auth_param basic realm "Proxy Auth"
acl authenticated proxy_auth REQUIRED

# 仅允许访问企业微信 API（必做，防止代理被滥用）
acl wecom_dst dstdomain .weixin.qq.com .wechat.com
http_access allow authenticated wecom_dst
http_access deny authenticated
http_access deny all
```

> Ubuntu/Debian 的 basic_ncsa_auth 路径可能为 `/usr/lib/squid/basic_ncsa_auth`，可用 `find /usr -name basic_ncsa_auth` 查找。

本系统配置代理时填写：`http://nas_wecom:你的密码@云服务器IP:3128`（密码中的特殊字符需 URL 编码，如 `@` 改为 `%40`）。

**最小安全配置（仅 IP 白名单）：**

若 NAS 出口 IP 固定，可只用 IP 白名单；若无法确定 NAS 出口 IP 或需临时放宽，至少要做 IP 限制，**严禁**使用 `0.0.0.0/0`：

```
http_port 3128
acl nas_allowed src NAS公网IP/32
http_access allow nas_allowed
http_access deny all
```

```bash
# 启动并开机自启
sudo systemctl start squid
sudo systemctl enable squid

# 防火墙放行（建议安全组仅放行 NAS IP 访问 3128）
sudo firewall-cmd --permanent --add-port=3128/tcp
sudo firewall-cmd --reload
```

**Ubuntu/Debian** 使用 `apt install squid`，配置相同。阿里云/腾讯云等需在**安全组**中放行 3128 端口，并**建议将 3128 仅对 NAS 出口 IP 开放**，避免全网可访问。

#### 4.4 本系统配置

1. **服务器公网地址**：填写云服务器可访问的地址，如 `https://your-domain.com:18123` 或 `https://your-domain.com`
2. **API 请求代理**：
   - IP 白名单方式：`http://云服务器公网IP:3128`
   - Basic 认证方式（NAS IP 不固定时）：`http://用户名:密码@云服务器公网IP:3128`（密码含 `@`、`#` 等需 URL 编码）

#### 4.5 企业微信后台

在 **我的企业** → **企业信息** → **企业可信 IP** 中，添加云服务器公网 IP。

#### 4.6 环境变量方式（可选）

若不想在界面配置代理，可设置环境变量：

```
WECOM_HTTP_PROXY=http://云服务器IP:3128
# 或带认证：WECOM_HTTP_PROXY=http://用户:密码@云服务器IP:3128
```

## 注意事项

- 企业微信要求回调 URL 使用 **HTTPS**（生产环境）
- Token 和 EncodingAESKey 为**必填**，且与企业微信后台配置必须完全一致，否则会出现「openapi回调地址请求不通过」
- 若验证失败，请检查：① 回调 URL 是否公网可访问 ② Token/EncodingAESKey 是否与本系统配置一致 ③ 工具是否已启用
- **Squid 代理安全**：部署代理时必须配置 IP 白名单和/或目标域名限制，否则代理可被任意人滥用，导致带宽消耗、IP 封禁等风险
