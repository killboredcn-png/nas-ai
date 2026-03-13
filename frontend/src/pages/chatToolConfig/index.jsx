import { useState, useEffect } from 'react'
import { Button, Input, Select, Modal, message, Form, Switch, Popconfirm } from 'antd'
import { PlusOutlined, EditOutlined, DeleteOutlined, FileTextOutlined } from '@ant-design/icons'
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
    { key: 'token', label: '消息校验 Token', placeholder: '接收消息时校验用，建议32位随机字符串', required: false, secret: true },
    { key: 'encoding_aes_key', label: 'EncodingAESKey', placeholder: '43位字符，用于消息加解密', required: false, secret: true },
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
  const [form] = Form.useForm()

  useEffect(() => {
    fetchTools()
  }, [])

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

  const handleSubmit = async (values) => {
    const platform = values.platform || 'wecom'
    const fields = PLATFORM_CONFIG_FIELDS[platform] || []
    const config = {}
    fields.forEach(({ key }) => {
      const val = values[key]
      if (val !== undefined && val !== '' && val !== '****') {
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
      initialValues[key] = val && val !== '****' ? val : ''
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
                {tool.is_active && <span className="active-badge">已启用</span>}
              </div>
              <h3 className="chat-tool-name">{tool.name}</h3>
              <p className="chat-tool-date">
                添加于 {tool.created_at ? new Date(tool.created_at).toLocaleDateString('zh-CN') : '-'}
              </p>
              <div className="chat-tool-actions">
                <Button
                  size="small"
                  type="link"
                  icon={<FileTextOutlined />}
                  onClick={() => openEditModal(tool, true)}
                >
                  文档
                </Button>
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
            {configFields.map(({ key, label, placeholder, required, secret }) => (
              <Form.Item
                key={key}
                label={label}
                name={key}
                rules={required ? [{ required: true, message: `请输入${label}` }] : []}
              >
                {secret ? (
                  <Input.Password
                    placeholder={placeholder}
                    autoComplete="new-password"
                    visibilityToggle
                  />
                ) : (
                  <Input placeholder={placeholder} />
                )}
              </Form.Item>
            ))}
          </div>

          <Form.Item
            label="启用"
            name="is_active"
            valuePropName="checked"
          >
            <Switch />
          </Form.Item>

          <Form.Item className="modal-actions">
            <Button
              onClick={() => {
                setShowModal(false)
                setDocPanelOpen(false)
                form.resetFields()
                setEditingTool(null)
              }}
            >
              取消
            </Button>
            <Button type="primary" htmlType="submit">
              {editingTool ? '保存修改' : '添加'}
            </Button>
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
    </div>
  )
}

export default ChatToolConfig
