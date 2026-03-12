import { useState, useEffect } from 'react'
import {
  Tabs,
  Card,
  Button,
  Space,
  Table,
  Modal,
  Form,
  Input,
  Tag,
  message,
  Typography,
  Empty,
  Spin,
  Select
} from 'antd'
import {
  EditOutlined,
  SaveOutlined,
  PlusOutlined,
  DeleteOutlined,
  ReloadOutlined,
  FileTextOutlined,
  SettingOutlined,
  BookOutlined
} from '@ant-design/icons'
import './index.css'
import MarkdownRenderer from '../../components/MarkdownRenderer'

const { Title } = Typography
const { TextArea } = Input

const API_BASE = '/api'

async function request(url, options = {}) {
  const defaultOptions = {
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
    },
  }

  const response = await fetch(url, { ...defaultOptions, ...options })
  const contentType = response.headers.get('content-type') || ''
  let data
  try {
    if (contentType.includes('application/json')) {
      data = await response.json()
    } else {
      const text = await response.text()
      if (text && text.trim().startsWith('<')) {
        throw new Error('接口返回了 HTML 而非 JSON，请确认后端服务已正确启动且 API 路由正常')
      }
      try {
        data = JSON.parse(text)
      } catch {
        throw new Error(text?.slice(0, 100) || '解析响应失败')
      }
    }
  } catch (err) {
    if (err.message?.includes('HTML') || err.message?.includes('接口返回')) throw err
    throw new Error(err.message || '解析响应失败')
  }

  if (!response.ok) {
    throw new Error(data?.error || '请求失败')
  }

  return data
}

// workspace 文件配置
const WORKSPACE_FILE_TABS = [
  { key: 'soul', path: 'soul.md', label: 'AI 身份', icon: FileTextOutlined },
  { key: 'rules', path: 'rules.md', label: '沟通规则', icon: BookOutlined },
  { key: 'memory', path: 'MEMORY.md', label: '长期记忆', icon: BookOutlined },
]

function KnowledgeBaseManager() {
  const [activeTab, setActiveTab] = useState('soul')
  const [loading, setLoading] = useState(false)

  // workspace 文件
  const [workspaceFiles, setWorkspaceFiles] = useState([])
  const [currentFileContent, setCurrentFileContent] = useState('')
  const [currentFilePath, setCurrentFilePath] = useState('soul.md')
  const [editingFile, setEditingFile] = useState(false)
  const [savingFile, setSavingFile] = useState(false)

  // 每日记忆：可选编辑 memory/YYYY-MM-DD.md，默认 MEMORY.md
  const [dailyMemoryPath, setDailyMemoryPath] = useState('MEMORY.md')
  const [dailyMemoryOptions, setDailyMemoryOptions] = useState([])

  // 系统上下文
  const [contexts, setContexts] = useState([])
  const [contextModalVisible, setContextModalVisible] = useState(false)
  const [editingContext, setEditingContext] = useState(null)
  const [contextForm] = Form.useForm()

  // 根据 activeTab 确定当前文件路径
  const getCurrentPath = () => {
    if (activeTab === 'soul') return 'soul.md'
    if (activeTab === 'rules') return 'rules.md'
    if (activeTab === 'memory') return dailyMemoryPath
    return 'soul.md'
  }

  // 加载 workspace 文件列表
  const loadWorkspaceFiles = async () => {
    try {
      const data = await request(`${API_BASE}/knowledge/workspace_files`)
      setWorkspaceFiles(data.files || [])
      const daily = (data.files || []).filter(f => f.path.startsWith('memory/'))
      setDailyMemoryOptions(daily)
    } catch (err) {
      console.error('加载 workspace 文件列表失败:', err)
      message.error(err.message || '加载失败')
    }
  }

  // 加载当前文件内容
  const loadCurrentFile = async () => {
    const path = getCurrentPath()
    setLoading(true)
    try {
      const data = await request(`${API_BASE}/knowledge/workspace_file?path=${encodeURIComponent(path)}`)
      setCurrentFileContent(data.content ?? '')
      setCurrentFilePath(path)
    } catch (err) {
      console.error('加载文件失败:', err)
      message.error(err.message || '加载失败')
      setCurrentFileContent('')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (['soul', 'rules', 'memory'].includes(activeTab)) {
      loadWorkspaceFiles()
    }
  }, [activeTab])

  useEffect(() => {
    if (['soul', 'rules', 'memory'].includes(activeTab)) {
      loadCurrentFile()
    } else {
      loadContexts()
    }
  }, [activeTab, dailyMemoryPath])

  // 保存当前文件
  const saveCurrentFile = async () => {
    const path = getCurrentPath()
    setSavingFile(true)
    try {
      await request(`${API_BASE}/knowledge/workspace_file`, {
        method: 'PUT',
        body: JSON.stringify({ path, content: currentFileContent ?? '' })
      })
      message.success('已保存')
      setEditingFile(false)
      loadWorkspaceFiles()
    } catch (err) {
      console.error('保存失败:', err)
      message.error(err.message || '保存失败')
    } finally {
      setSavingFile(false)
    }
  }

  // 加载系统上下文
  const loadContexts = async () => {
    setLoading(true)
    try {
      const data = await request(`${API_BASE}/knowledge/contexts`)
      setContexts(data.contexts || [])
    } catch (err) {
      console.error('加载系统上下文失败:', err)
      message.error(err.message || '加载失败')
    } finally {
      setLoading(false)
    }
  }

  const openContextModal = (record = null) => {
    if (record) {
      setEditingContext(record)
      contextForm.setFieldsValue({
        name: record.name,
        value: record.value
      })
    } else {
      setEditingContext(null)
      contextForm.resetFields()
    }
    setContextModalVisible(true)
  }

  const saveContext = async () => {
    try {
      const values = await contextForm.validateFields()
      const url = editingContext
        ? `${API_BASE}/knowledge/contexts/${editingContext.id}`
        : `${API_BASE}/knowledge/contexts`
      const method = editingContext ? 'PUT' : 'POST'

      await request(url, {
        method,
        body: JSON.stringify(values)
      })
      message.success(editingContext ? '配置已更新' : '配置已创建')
      setContextModalVisible(false)
      loadContexts()
    } catch (err) {
      console.error('保存系统上下文失败:', err)
      message.error(err.message || '保存失败')
    }
  }

  const deleteContext = async (id) => {
    Modal.confirm({
      title: '确认删除',
      content: '确定要删除这条配置吗？',
      onOk: async () => {
        try {
          await request(`${API_BASE}/knowledge/contexts/${id}`, {
            method: 'DELETE'
          })
          message.success('配置已删除')
          loadContexts()
        } catch (err) {
          console.error('删除系统上下文失败:', err)
          message.error(err.message || '删除失败')
        }
      }
    })
  }

  const toggleContext = async (id) => {
    try {
      const data = await request(`${API_BASE}/knowledge/contexts/${id}/toggle`, {
        method: 'POST'
      })
      message.success(data.context.is_active ? '已启用' : '已禁用')
      loadContexts()
    } catch (err) {
      console.error('切换状态失败:', err)
      message.error(err.message || '操作失败')
    }
  }

  const contextColumns = [
    {
      title: '名称',
      dataIndex: 'name',
      key: 'name',
      width: 200,
      render: (text) => <span style={{ fontWeight: 500 }}>{text}</span>
    },
    {
      title: '值',
      dataIndex: 'value',
      key: 'value',
      ellipsis: true
    },
    {
      title: '状态',
      dataIndex: 'is_active',
      key: 'is_active',
      width: 80,
      render: (active) => (
        <Tag color={active ? 'green' : 'default'}>{active ? '启用' : '禁用'}</Tag>
      )
    },
    {
      title: '操作',
      key: 'action',
      width: 200,
      render: (_, record) => (
        <Space size="small">
          <Button
            type="link"
            size="small"
            icon={<EditOutlined />}
            onClick={() => openContextModal(record)}
          >
            编辑
          </Button>
          <Button
            type="link"
            size="small"
            danger
            icon={<DeleteOutlined />}
            onClick={() => deleteContext(record.id)}
          >
            删除
          </Button>
          <Button
            type="link"
            size="small"
            onClick={() => toggleContext(record.id)}
          >
            {record.is_active ? '禁用' : '启用'}
          </Button>
        </Space>
      )
    }
  ]

  const renderWorkspaceFileTab = (tabKey) => (
    <div className="soul-tab">
      <div className="tab-header">
        <Title level={4}>
          {WORKSPACE_FILE_TABS.find(t => t.key === tabKey)?.label || ''}
          {' '}({currentFilePath})
        </Title>
        <Space>
          {tabKey === 'memory' && (
            <Select
              value={dailyMemoryPath}
              onChange={setDailyMemoryPath}
              style={{ width: 200 }}
              placeholder="选择文件"
              options={[
                { value: 'MEMORY.md', label: 'MEMORY.md（长期记忆）' },
                ...dailyMemoryOptions.map(f => ({ value: f.path, label: f.path }))
              ]}
            />
          )}
          {!editingFile ? (
            <Button
              type="primary"
              icon={<EditOutlined />}
              onClick={() => setEditingFile(true)}
            >
              编辑
            </Button>
          ) : (
            <>
              <Button
                type="primary"
                icon={<SaveOutlined />}
                loading={savingFile}
                onClick={saveCurrentFile}
              >
                保存
              </Button>
              <Button
                onClick={() => {
                  setEditingFile(false)
                  loadCurrentFile()
                }}
              >
                取消
              </Button>
            </>
          )}
          <Button
            icon={<ReloadOutlined />}
            onClick={() => loadCurrentFile()}
          >
            刷新
          </Button>
        </Space>
      </div>
      <div className="soul-content">
        {loading ? (
          <div className="loading-wrapper">
            <Spin size="large" />
          </div>
        ) : editingFile ? (
          <TextArea
            value={currentFileContent ?? ''}
            onChange={(e) => setCurrentFileContent(e.target.value ?? '')}
            rows={30}
            className="soul-textarea"
            placeholder="编辑内容（可为空）..."
          />
        ) : (
          <div className="soul-preview">
            {(currentFileContent ?? '').trim() ? (
              <MarkdownRenderer content={currentFileContent} />
            ) : (
              <div className="empty-file-hint">（暂无内容，可点击编辑添加）</div>
            )}
          </div>
        )}
      </div>
    </div>
  )

  const tabItems = [
    ...WORKSPACE_FILE_TABS.map(tab => ({
      key: tab.key,
      label: (
        <span>
          <tab.icon />
          {tab.label}
        </span>
      ),
      children: renderWorkspaceFileTab(tab.key)
    })),
    {
      key: 'contexts',
      label: (
        <span>
          <SettingOutlined />
          系统上下文
        </span>
      ),
      forceRender: true,
      children: (
        <div className="contexts-tab">
          <div className="tab-header">
            <Title level={4}>系统上下文配置</Title>
            <Space>
              <Button
                type="primary"
                icon={<PlusOutlined />}
                onClick={() => openContextModal()}
              >
                新建配置
              </Button>
              <Button
                icon={<ReloadOutlined />}
                onClick={loadContexts}
              >
                刷新
              </Button>
            </Space>
          </div>
          <Table
            columns={contextColumns}
            dataSource={contexts}
            rowKey="id"
            loading={loading}
            pagination={{ pageSize: 20 }}
            locale={{
              emptyText: (
                <Empty
                  image={Empty.PRESENTED_IMAGE_SIMPLE}
                  description="暂无系统上下文配置"
                />
              )
            }}
          />
        </div>
      )
    }
  ]

  return (
    <div className="knowledge-base-manager">
      <Card>
        <Tabs
          activeKey={activeTab}
          onChange={setActiveTab}
          items={tabItems}
          animated={false}
          destroyInactiveTabPane={false}
        />
      </Card>

      <Modal
        title={editingContext ? '编辑系统配置' : '新建系统配置'}
        open={contextModalVisible}
        onOk={saveContext}
        onCancel={() => setContextModalVisible(false)}
        width={600}
      >
        <Form
          form={contextForm}
          layout="vertical"
        >
          <Form.Item
            label="名称"
            name="name"
            rules={[
              { required: true, message: '请输入配置名称' }
            ]}
            extra="配置项的中文名称，如：下载目录、NAS 型号"
          >
            <Input disabled={!!editingContext} placeholder="例如：下载目录" />
          </Form.Item>
          <Form.Item
            label="值"
            name="value"
            rules={[{ required: true, message: '请输入配置值' }]}
          >
            <Input placeholder="例如：/volume1/downloads" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}

export default KnowledgeBaseManager
