import { useState, useEffect, useRef, Fragment } from 'react'
import { Alert, Button, Input, Select, Modal, message, Form, Switch, Popconfirm, Space, Checkbox, List } from 'antd'
import { PlusOutlined, EditOutlined, DeleteOutlined, FileTextOutlined, PlayCircleOutlined, UserOutlined } from '@ant-design/icons'
import { chatToolsAPI } from '../../api'
import MarkdownRenderer from '../../components/MarkdownRenderer'
import './ChatToolConfig.css'

const DOC_PATHS = {
  wecom: '/docs/chat-tools/wecom.md',
  feishu: '/docs/chat-tools/feishu.md',
  dingtalk: '/docs/chat-tools/dingtalk.md',
}

const { Option } = Select

const PLATFORM_OPTIONS = [
  { value: 'wecom', label: '企业微信', needPublic: true },
  { value: 'feishu', label: '飞书', needPublic: false },
  { value: 'dingtalk', label: '钉钉', needPublic: false },
]

// 各平台配置字段
const PLATFORM_CONFIG_FIELDS = {
  wecom: [
    { key: 'corpid', label: '企业ID (CorpID)', placeholder: '在「我的企业」→「企业信息」中获取', required: true, secret: false },
    { key: 'corpsecret', label: '应用凭证 (CorpSecret)', placeholder: '在应用详情页获取', required: true, secret: true },
    { key: 'agent_id', label: '应用ID (AgentID)', placeholder: '在应用管理中获得', required: true, secret: false },
    { key: 'token', label: '消息校验 Token', placeholder: '接收消息时校验用，建议32位随机字符串（与企业微信后台一致）', required: false, secret: true },
    { key: 'encoding_aes_key', label: 'EncodingAESKey', placeholder: '43位字符，用于消息加解密（与企业微信后台一致）', required: false, secret: true },
    { key: 'callback_base_url', label: '服务器公网地址', placeholder: '如 https://your-domain.com:18123（企业微信可访问的地址）', required: false, secret: false },
    { key: 'proxy_url', label: 'API 请求代理', placeholder: '如 http://云服务器IP:3128 或 http://用户:密码@云服务器IP:3128（NAS IP 不固定时用认证）', required: false, secret: false },
  ],
  feishu: [
    { key: 'app_id', label: 'App ID', placeholder: '在飞书开放平台「凭证与基础信息」中获取', required: true, secret: false },
    { key: 'app_secret', label: 'App Secret', placeholder: '在飞书开放平台「凭证与基础信息」中获取', required: true, secret: true },
  ],
  dingtalk: [
    { key: 'client_id', label: 'Client ID', placeholder: '在钉钉开放平台应用详情中获取（对应 AppKey）', required: true, secret: false },
    { key: 'client_secret', label: 'Client Secret', placeholder: '在钉钉开放平台应用详情中获取（对应 AppSecret）', required: true, secret: true },
  ],
}

function ChatToolConfig() {
  const [tools, setTools] = useState([])
  const [loading, setLoading] = useState(true)
  const [showModal, setShowModal] = useState(false)
  const [editingTool, setEditingTool] = useState(null)
  const [docPanelOpen, setDocPanelOpen] = useState(false)
  const [docContent, setDocContent] = useState('')
  const [docLoading, setDocLoading] = useState(false)
  const [testLoading, setTestLoading] = useState(false)
  const [testSessionId, setTestSessionId] = useState(null)
  const [testStatus, setTestStatus] = useState(null)
  const testSuccessShownRef = useRef(false)
  const [toolUsers, setToolUsers] = useState([])
  const [toolUsersLoading, setToolUsersLoading] = useState(false)
  const [usersModalOpen, setUsersModalOpen] = useState(false)
  const [usersModalTool, setUsersModalTool] = useState(null)
  const [addUserUserId, setAddUserUserId] = useState('')
  const [addUserName, setAddUserName] = useState('')
  const [addUserLoading, setAddUserLoading] = useState(false)
  const [toggleLoading, setToggleLoading] = useState(null)
  const [feishuConnectionStatus, setFeishuConnectionStatus] = useState({}) // tool_id -> ready
  const [form] = Form.useForm()

  useEffect(() => {
    fetchTools()
  }, [])

  // 飞书连接状态：启用中的飞书工具需轮询，直到连接就绪
  const fetchFeishuConnectionStatus = async () => {
    try {
      const res = await chatToolsAPI.getFeishuConnectionStatus()
      if (res.success && res.data) {
        setFeishuConnectionStatus(res.data)
      }
    } catch {
      // 忽略错误，不影响主流程
    }
  }

  useEffect(() => {
    const enabledFeishu = tools.filter((t) => t.platform === 'feishu' && t.is_active)
    if (enabledFeishu.length === 0) return
    fetchFeishuConnectionStatus()
    const timer = setInterval(fetchFeishuConnectionStatus, 5000)
    return () => clearInterval(timer)
  }, [tools])

  const fetchTools = async () => {
    try {
      setLoading(true)
      const res = await chatToolsAPI.getAll()
      setTools(res.data || [])
    } catch (err) {
      console.error('获取聊天工具列表失败:', err)
      message.error(err.message || '加载失败')
    } finally {
      setLoading(false)
    }
  }

  // 密文占位符：编辑时未修改的敏感字段不参与提交，后端保留原值
  const isSecretUnchanged = (val) => {
    if (val === undefined || val === null) return true
    const s = String(val).trim()
    if (s === '') return true
    if (s === '****') return true
    if (/^\*+$/.test(s)) return true
    return false
  }

  const handleSubmit = async (values) => {
    const platform = values.platform || 'wecom'
    const fields = PLATFORM_CONFIG_FIELDS[platform] || []
    const config = {}
    fields.forEach(({ key }) => {
      const val = values[key]
      if (!isSecretUnchanged(val)) {
        config[key] = val
      }
    })

    const payload = {
      platform,
      name: values.name?.trim(),
      config,
      is_active: values.is_active ?? true,
    }

    try {
      if (editingTool) {
        await chatToolsAPI.update(editingTool.id, payload)
        message.success('已更新')
      } else {
        await chatToolsAPI.create(payload)
        message.success('已添加')
      }
      setShowModal(false)
      form.resetFields()
      setEditingTool(null)
      fetchTools()
    } catch (err) {
      message.error(err.message || '保存失败')
    }
  }

  const handleDelete = async (id) => {
    try {
      await chatToolsAPI.delete(id)
      message.success('已删除')
      fetchTools()
    } catch (err) {
      message.error(err.message || '删除失败')
    }
  }

  const handleToggleActive = async (tool) => {
    const nextActive = !tool.is_active
    try {
      setToggleLoading(tool.id)
      await chatToolsAPI.update(tool.id, { is_active: nextActive })
      message.success(nextActive ? '已启用' : '已停用')
      await fetchTools()
      if (nextActive && tool.platform === 'feishu') {
        fetchFeishuConnectionStatus()
      }
    } catch (err) {
      message.error(err.message || '操作失败')
    } finally {
      setToggleLoading(null)
    }
  }

  const openUsersModal = (tool) => {
    setUsersModalTool(tool)
    setUsersModalOpen(true)
    if (tool?.platform === 'feishu' || tool?.platform === 'wecom') {
      fetchToolUsers(tool.id)
    } else {
      setToolUsers([])
    }
  }

  const closeUsersModal = () => {
    setUsersModalOpen(false)
    setUsersModalTool(null)
    setToolUsers([])
    setAddUserUserId('')
    setAddUserName('')
  }

  const handleAddUser = async () => {
    const toolId = usersModalTool?.id
    if (!toolId) return
    const userId = (addUserUserId || '').trim()
    if (!userId) {
      message.warning('请输入用户 ID')
      return
    }
    try {
      setAddUserLoading(true)
      await chatToolsAPI.addUser(toolId, {
        platform_user_id: userId,
        platform_user_name: (addUserName || '').trim() || undefined,
        platform: usersModalTool?.platform || 'feishu',
      })
      message.success('已添加')
      setAddUserUserId('')
      setAddUserName('')
      fetchToolUsers(toolId)
    } catch (err) {
      message.error(err.message || '添加失败')
    } finally {
      setAddUserLoading(false)
    }
  }

  const openAddModal = () => {
    setEditingTool(null)
    setDocPanelOpen(false)
    form.resetFields()
    form.setFieldsValue({
      platform: 'feishu',
      name: '',
      is_active: true,
    })
    setShowModal(true)
  }

  const fetchToolUsers = async (toolId) => {
    if (!toolId) return
    try {
      setToolUsersLoading(true)
      const res = await chatToolsAPI.getUsers(toolId)
      setToolUsers(res.data || [])
    } catch {
      setToolUsers([])
    } finally {
      setToolUsersLoading(false)
    }
  }

  const openEditModal = (tool, withDoc = false) => {
    setEditingTool(tool)
    const config = tool.config || {}
    const fields = PLATFORM_CONFIG_FIELDS[tool.platform] || []
    const initialValues = {
      platform: tool.platform || 'wecom',
      name: tool.name,
      is_active: tool.is_active ?? true,
    }
    fields.forEach(({ key }) => {
      const val = config[key]
      // 密文脱敏时保留占位符，提交时不会发送，后端保留原值
      initialValues[key] = val && val !== '****' ? val : '****'
    })
    form.setFieldsValue(initialValues)
    setShowModal(true)
    if (withDoc) openDocPanel(tool.platform)
  }

  const currentPlatform = Form.useWatch('platform', form) || (editingTool?.platform ?? 'wecom')
  const configFields = PLATFORM_CONFIG_FIELDS[currentPlatform] || []
  const platformInfo = PLATFORM_OPTIONS.find((p) => p.value === currentPlatform)

  const getPlatformLabel = (platform) => {
    return PLATFORM_OPTIONS.find((p) => p.value === platform)?.label || platform
  }

  const openDocPanel = async (platform) => {
    const path = DOC_PATHS[platform]
    if (!path) return
    setDocPanelOpen(true)
    setDocContent('')
    setDocLoading(true)
    try {
      const res = await fetch(path)
      const text = await res.text()
      setDocContent(text || '文档加载失败')
    } catch (err) {
      setDocContent('文档加载失败，请稍后重试')
    } finally {
      setDocLoading(false)
    }
  }

  // 文档打开时，切换平台类型自动刷新文档
  useEffect(() => {
    if (showModal && docPanelOpen && currentPlatform) {
      openDocPanel(currentPlatform)
    }
  }, [currentPlatform])

  const buildTestParams = () => {
    const platform = form.getFieldValue('platform') || currentPlatform
    const fields = PLATFORM_CONFIG_FIELDS[platform] || []
    const config = {}
    fields.forEach(({ key }) => {
      const val = form.getFieldValue(key)
      if (val !== undefined && val !== '' && val !== '****') {
        config[key] = val
      }
    })
    const base = editingTool ? { tool_id: editingTool.id } : { platform }
    return { ...base, config: Object.keys(config).length ? config : undefined }
  }

  const handleStartTest = async () => {
    const params = buildTestParams()
    if (!editingTool && (!params.config?.app_id || !params.config?.app_secret)) {
      message.warning('请先填写 App ID 和 App Secret')
      return
    }
    try {
      setTestLoading(true)
      setTestStatus(null)
      setTestSessionId(null)
      const res = await chatToolsAPI.testFeishuStart(params)
      if (res.success && res.session_id) {
        setTestSessionId(res.session_id)
        setTestStatus({ status: 'waiting' })
        message.info('测试已启动，请等待约 30 秒（待后端日志出现「飞书生产接收器已启动」）后再在飞书中发送消息', 6)
      } else {
        message.error(res.error || '启动测试失败')
      }
    } catch (err) {
      message.error(err.message || '启动测试失败')
    } finally {
      setTestLoading(false)
    }
  }

  const handleUserNotifyChange = async (user, checked, toolId) => {
    if (!toolId) return
    try {
      await chatToolsAPI.updateUser(toolId, user.id, { can_notify: checked })
      setToolUsers((prev) =>
        prev.map((u) => (u.id === user.id ? { ...u, can_notify: checked } : u))
      )
    } catch {
      message.error('更新失败')
    }
  }

  const handleUserDelete = async (user, toolId) => {
    if (!toolId) return
    try {
      await chatToolsAPI.deleteUser(toolId, user.id)
      setToolUsers((prev) => prev.filter((u) => u.id !== user.id))
      message.success('已删除')
    } catch {
      message.error('删除失败')
    }
  }

  const handleStopTest = async () => {
    if (testSessionId) {
      try {
        await chatToolsAPI.testFeishuStop(testSessionId)
      } catch {
        // 忽略错误，仍清理本地状态
      }
    }
    setTestSessionId(null)
    setTestStatus(null)
  }

  useEffect(() => {
    if (!testSessionId) return
    testSuccessShownRef.current = false
    const timer = setInterval(async () => {
      try {
        const res = await chatToolsAPI.testFeishuStatus(testSessionId)
        if (res.success && res.data) {
          setTestStatus(res.data)
          if (res.data.status === 'replied' && !testSuccessShownRef.current) {
            testSuccessShownRef.current = true
            message.success('测试完成：已收到消息并回复成功')
            if (editingTool?.id && res.data.received_message?.sender) {
              const sender = res.data.received_message.sender
              const openId = sender.open_id || sender.user_id
              if (openId) {
                try {
                  await chatToolsAPI.addUser(editingTool.id, {
                    platform_user_id: openId,
                    platform_user_name: sender.name || undefined,
                    platform: 'feishu',
                  })
                } catch {
                  // 忽略保存失败
                }
              }
            }
          } else if (res.data.status === 'reply_failed' && !testSuccessShownRef.current) {
            testSuccessShownRef.current = true
            message.warning('已收到消息，但回复失败')
          }
        }
      } catch {
        // 会话过期或不存在，停止轮询并重置状态
        setTestSessionId(null)
      }
    }, 1000)
    return () => clearInterval(timer)
  }, [testSessionId, editingTool?.id])

  return (
    <div className="chat-tool-config-container">
      <div className="chat-tool-header">
        <div className="header-content">
          <h2>聊天工具配置</h2>
          <p>配置企业微信、飞书、钉钉等聊天平台</p>
        </div>
        <Button type="primary" icon={<PlusOutlined />} onClick={openAddModal}>
          添加工具
        </Button>
      </div>

      {loading ? (
        <div className="loading-state">
          <div className="loading-spinner"></div>
          <p>加载中...</p>
        </div>
      ) : tools.length === 0 ? (
        <div className="empty-state">
          <div className="empty-icon">💬</div>
          <h3>暂无聊天工具</h3>
          <p>添加企业微信、飞书、钉钉等聊天平台配置</p>
          <Button type="primary" icon={<PlusOutlined />} onClick={openAddModal}>
            添加工具
          </Button>
        </div>
      ) : (
        <div className="chat-tools-grid">
          {tools.map((tool) => (
            <div
              key={tool.id}
              className={`chat-tool-card ${tool.is_active ? 'active' : ''}`}
            >
              <div className="chat-tool-card-header">
                <span className="platform-badge">{getPlatformLabel(tool.platform)}</span>
                <span
                  className={`status-badge ${
                    tool.is_active
                      ? tool.platform === 'feishu' && !feishuConnectionStatus[tool.id]
                        ? 'connecting'
                        : 'active'
                      : 'inactive'
                  }`}
                >
                  {tool.is_active
                    ? tool.platform === 'feishu' && !feishuConnectionStatus[tool.id]
                      ? '启用中'
                      : '已启用'
                    : '已停用'}
                </span>
              </div>
              <h3 className="chat-tool-name">{tool.name}</h3>
              <p className="chat-tool-date">
                添加于 {tool.created_at ? new Date(tool.created_at).toLocaleDateString('zh-CN') : '-'}
              </p>
              <div className="chat-tool-card-toggle">
                <span className="toggle-label">{tool.is_active ? '启用' : '停用'}</span>
                <Switch
                  size="small"
                  checked={!!tool.is_active}
                  loading={toggleLoading === tool.id}
                  onChange={() => handleToggleActive(tool)}
                />
              </div>
              <div className="chat-tool-actions">
                {(tool.platform === 'feishu' || tool.platform === 'wecom') && (
                  <Button
                    size="small"
                    icon={<UserOutlined />}
                    onClick={() => openUsersModal(tool)}
                  >
                    用户列表
                  </Button>
                )}
                <Button
                  size="small"
                  icon={<EditOutlined />}
                  onClick={() => openEditModal(tool)}
                >
                  编辑
                </Button>
                <Popconfirm
                  title="确定删除此聊天工具？"
                  onConfirm={() => handleDelete(tool.id)}
                >
                  <Button size="small" danger icon={<DeleteOutlined />}>
                    删除
                  </Button>
                </Popconfirm>
              </div>
            </div>
          ))}
        </div>
      )}

      <Modal
        title={editingTool ? '编辑聊天工具' : '添加聊天工具'}
        open={showModal}
        maskClosable={false}
        onCancel={() => {
          setShowModal(false)
          setDocPanelOpen(false)
          form.resetFields()
          setEditingTool(null)
          setTestSessionId(null)
          setTestStatus(null)
          setToolUsers([])
        }}
        footer={null}
        width={docPanelOpen ? 1000 : 520}
        className={docPanelOpen ? 'chat-tool-modal-with-doc' : ''}
      >
        <div className={`chat-tool-modal-body ${docPanelOpen ? 'with-doc' : ''}`}>
          <div className="chat-tool-form-section">
            <Form
              form={form}
              layout="vertical"
              onFinish={handleSubmit}
              autoComplete="off"
            >
          <Form.Item
            label="平台类型"
            name="platform"
            rules={[{ required: true }]}
          >
            <Select disabled={!!editingTool}>
              {PLATFORM_OPTIONS.map((opt) => (
                <Option key={opt.value} value={opt.value}>
                  {opt.label}
                </Option>
              ))}
            </Select>
          </Form.Item>

          <Form.Item
            label="显示名称"
            name="name"
            rules={[{ required: true, message: '请输入显示名称' }]}
          >
            <Input placeholder="如：公司企业微信" />
          </Form.Item>

          <div className="config-section">
            <div className="config-section-header">
              <h4 className="config-section-title">
                {platformInfo?.label || currentPlatform} 配置
                {platformInfo && !platformInfo.needPublic && (
                  <span className="config-hint">（长连接模式，无需公网服务器）</span>
                )}
              </h4>
              <Button
                type="link"
                size="small"
                icon={<FileTextOutlined />}
                onClick={() => openDocPanel(currentPlatform)}
              >
                查看文档
              </Button>
            </div>
            {currentPlatform === 'wecom' && editingTool?.id && (
              <div className="wecom-callback-url" style={{ marginBottom: 16 }}>
                <div style={{ fontSize: 13, fontWeight: 500, marginBottom: 4 }}>接收消息回调 URL</div>
                <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginBottom: 8 }}>
                  复制此地址到企业微信后台「接收消息」→「设置 API 接收」的 URL 中
                </div>
                <Space.Compact style={{ width: '100%' }}>
                  <Input
                    readOnly
                    value={
                      (() => {
                        const base = form.getFieldValue('callback_base_url') || (editingTool?.config?.callback_base_url || '').trim()
                        if (!base) return '请先填写「服务器公网地址」'
                        return `${base.replace(/\/$/, '')}/api/wechat/callback/${editingTool.id}`
                      })()
                    }
                  />
                  <Button
                    type="primary"
                    onClick={() => {
                      const base = form.getFieldValue('callback_base_url') || (editingTool?.config?.callback_base_url || '').trim()
                      const url = base ? `${base.replace(/\/$/, '')}/api/wechat/callback/${editingTool.id}` : ''
                      if (url && navigator.clipboard) {
                        navigator.clipboard.writeText(url)
                        message.success('已复制')
                      } else if (!url) {
                        message.warning('请先填写服务器公网地址')
                      }
                    }}
                  >
                    复制
                  </Button>
                </Space.Compact>
              </div>
            )}
            {configFields.map(({ key, label, placeholder, required, secret }) => (
              <Fragment key={key}>
                <Form.Item
                  label={label}
                  name={key}
                  rules={
                    required && !(editingTool && secret)
                      ? [{ required: true, message: `请输入${label}` }]
                      : []
                  }
                >
                  {secret ? (
                    <Input.Password
                      placeholder={editingTool ? '留空则不修改，填写则替换' : placeholder}
                      autoComplete="new-password"
                      visibilityToggle
                    />
                  ) : (
                    <Input placeholder={placeholder} />
                  )}
                </Form.Item>
                {currentPlatform === 'wecom' && key === 'proxy_url' && (
                  <Alert
                    type="warning"
                    showIcon
                    message="代理安全提示"
                    description="使用 Squid 等代理时，必须在代理服务器配置 IP 白名单和/或目标域名限制（仅允许 .weixin.qq.com），否则代理可被任意人滥用。详见接入文档。"
                    style={{ marginBottom: 16 }}
                  />
                )}
              </Fragment>
            ))}
            {currentPlatform === 'feishu' && (
              <div className="config-test-section">
                <span className="config-test-label">连接测试</span>
                <div className="config-test-content">
                  {!testSessionId ? (
                    <Button
                      type="primary"
                      icon={<PlayCircleOutlined />}
                      loading={testLoading}
                      onClick={handleStartTest}
                    >
                      开始测试
                    </Button>
                  ) : (
                    <div className="config-test-status">
                      <div className="config-test-waiting-hint">
                        请在飞书中向该应用发送任意一条消息（私聊或群聊均可）
                      </div>
                      <div className="config-test-status-row">
                        <span className="config-test-status-label">状态：</span>
                        <span className={`config-test-status-value status-${testStatus?.status || 'waiting'}`}>
                          {testStatus?.status === 'waiting' && '正在等待用户发送消息...'}
                          {testStatus?.status === 'received' && '已收到消息'}
                          {testStatus?.status === 'replied' && '测试完成：已回复「测试成功」'}
                          {testStatus?.status === 'reply_failed' && '已收到消息，回复失败'}
                          {testStatus?.status === 'error' && (testStatus?.error || '连接失败')}
                        </span>
                      </div>
                      {testStatus?.received_message && (
                        <div className="config-test-received">
                          <div className="config-test-received-label">收到的消息：</div>
                          <div className="config-test-received-content">
                            {testStatus.received_message.content || '(空)'}
                          </div>
                        </div>
                      )}
                      <Button size="small" onClick={handleStopTest} style={{ marginTop: 12 }}>
                        停止测试
                      </Button>
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>

          <Form.Item
            label="启用"
            name="is_active"
            valuePropName="checked"
          >
            <Switch />
          </Form.Item>

          <Form.Item className="modal-actions">
            <Space size="large">
              <Button
              onClick={() => {
                setShowModal(false)
                setDocPanelOpen(false)
                form.resetFields()
                setEditingTool(null)
                setTestSessionId(null)
                setTestStatus(null)
                setToolUsers([])
              }}
              >
                取消
              </Button>
              <Button type="primary" htmlType="submit">
                {editingTool ? '保存修改' : '添加'}
              </Button>
            </Space>
          </Form.Item>
        </Form>
          </div>
          {docPanelOpen && (
            <div className="chat-tool-doc-section">
              <div className="chat-tool-doc-header">
                <span>接入文档</span>
                <Button
                  type="text"
                  size="small"
                  onClick={() => setDocPanelOpen(false)}
                >
                  关闭
                </Button>
              </div>
              <div className="chat-tool-doc-content">
                {docLoading ? (
                  <div className="doc-loading">加载中...</div>
                ) : (
                  <MarkdownRenderer content={docContent} />
                )}
              </div>
            </div>
          )}
        </div>
      </Modal>

      <Modal
        title={usersModalTool ? `${usersModalTool.name} - 用户列表` : '用户列表'}
        open={usersModalOpen}
        onCancel={closeUsersModal}
        footer={null}
        width={480}
      >
        {(usersModalTool?.platform === 'feishu' || usersModalTool?.platform === 'wecom') ? (
          <>
            <p className="config-users-hint">
              向机器人发送过消息的用户会出现在此列表，也可手动添加。勾选「可主动通知」后 AI 可向该用户推送消息
            </p>
            <div className="config-users-add-row" style={{ marginBottom: 16 }}>
              <Space.Compact style={{ width: '100%' }}>
                <Input
                  placeholder={
                    usersModalTool?.platform === 'feishu'
                      ? '用户 Open ID（如 ou_xxx）'
                      : '用户 ID（企业微信成员 ID）'
                  }
                  value={addUserUserId}
                  onChange={(e) => setAddUserUserId(e.target.value)}
                  onPressEnter={handleAddUser}
                  style={{ flex: 1 }}
                />
                <Input
                  placeholder="名称（选填）"
                  value={addUserName}
                  onChange={(e) => setAddUserName(e.target.value)}
                  onPressEnter={handleAddUser}
                  style={{ width: 120 }}
                />
                <Button type="primary" icon={<PlusOutlined />} loading={addUserLoading} onClick={handleAddUser}>
                  添加
                </Button>
              </Space.Compact>
            </div>
            {toolUsersLoading ? (
              <div className="config-users-loading">加载中...</div>
            ) : toolUsers.length === 0 ? (
              <div className="config-users-empty">暂无用户，可手动添加或进行连接测试让用户向应用发送消息</div>
            ) : (
              <List
                size="small"
                dataSource={toolUsers}
                renderItem={(user) => (
                  <List.Item
                    extra={
                      <Space>
                        <Checkbox
                          checked={user.can_notify}
                          onChange={(e) => handleUserNotifyChange(user, e.target.checked, usersModalTool?.id)}
                        >
                          可主动通知
                        </Checkbox>
                        <Popconfirm
                          title="确定删除该用户？"
                          onConfirm={() => handleUserDelete(user, usersModalTool?.id)}
                        >
                          <Button type="link" size="small" danger icon={<DeleteOutlined />}>
                            删除
                          </Button>
                        </Popconfirm>
                      </Space>
                    }
                  >
                    <List.Item.Meta
                      title={user.platform_user_name || user.platform_user_id || '未知用户'}
                      description={user.platform_user_id}
                    />
                  </List.Item>
                )}
              />
            )}
          </>
        ) : (
          <div className="config-users-empty">当前平台暂无用户列表功能</div>
        )}
      </Modal>

    </div>
  )
}

export default ChatToolConfig
