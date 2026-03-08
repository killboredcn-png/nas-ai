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
  Spin
} from 'antd'
import {
  EditOutlined,
  SaveOutlined,
  PlusOutlined,
  DeleteOutlined,
  ReloadOutlined,
  FileTextOutlined,
  SettingOutlined
} from '@ant-design/icons'
import './index.css'
import MarkdownRenderer from '../../components/MarkdownRenderer'

const { Title } = Typography
const { TextArea } = Input

// 使用相对路径，自动适配当前访问的后端地址
const API_BASE = '/api'

// 通用请求函数，自动携带 cookie
async function request(url, options = {}) {
  const defaultOptions = {
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
    },
  }
  
  const response = await fetch(url, { ...defaultOptions, ...options })
  const data = await response.json()
  
  if (!response.ok) {
    throw new Error(data.error || '请求失败')
  }
  
  return data
}

function KnowledgeBaseManager() {
  const [activeTab, setActiveTab] = useState('soul')
  const [loading, setLoading] = useState(false)
  
  // AI 身份配置
  const [soulContent, setSoulContent] = useState('')
  const [editingSoul, setEditingSoul] = useState(false)
  const [savingSoul, setSavingSoul] = useState(false)

  // 系统上下文
  const [contexts, setContexts] = useState([])
  const [contextModalVisible, setContextModalVisible] = useState(false)
  const [editingContext, setEditingContext] = useState(null)
  const [contextForm] = Form.useForm()

  // 加载数据
  useEffect(() => {
    if (activeTab === 'soul') {
      loadSoul()
    } else {
      loadContexts()
    }
  }, [activeTab])

  // 加载 AI 身份配置
  const loadSoul = async () => {
    setLoading(true)
    try {
      const data = await request(`${API_BASE}/knowledge/soul`)
      setSoulContent(data.content)
    } catch (err) {
      console.error('加载 soul.md 失败:', err)
      message.error(err.message || '加载失败')
    } finally {
      setLoading(false)
    }
  }

  // 保存 AI 身份配置
  const saveSoul = async () => {
    setSavingSoul(true)
    try {
      const data = await request(`${API_BASE}/knowledge/soul`, {
        method: 'PUT',
        body: JSON.stringify({ content: soulContent })
      })
      message.success('AI 身份配置已更新')
      setEditingSoul(false)
    } catch (err) {
      console.error('保存 soul.md 失败:', err)
      message.error(err.message || '保存失败')
    } finally {
      setSavingSoul(false)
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

  // 打开新建/编辑弹窗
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

  // 保存系统上下文
  const saveContext = async () => {
    try {
      const values = await contextForm.validateFields()
      const url = editingContext ?
        `${API_BASE}/knowledge/contexts/${editingContext.id}` :
        `${API_BASE}/knowledge/contexts`
      const method = editingContext ? 'PUT' : 'POST'

      const data = await request(url, {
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

  // 删除系统上下文
  const deleteContext = async (id) => {
    Modal.confirm({
      title: '确认删除',
      content: '确定要删除这条配置吗？',
      onOk: async () => {
        try {
          const data = await request(`${API_BASE}/knowledge/contexts/${id}`, {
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

  // 切换启用状态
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

  // 系统上下文表格列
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

  return (
    <div className="knowledge-base-manager">
      <Card>
        <Tabs
          activeKey={activeTab}
          onChange={setActiveTab}
          items={[
            {
              key: 'soul',
              label: (
                <span>
                  <FileTextOutlined />
                  AI 身份配置
                </span>
              ),
              children: (
                <div className="soul-tab">
                  <div className="tab-header">
                    <Title level={4}>AI 身份配置 (soul.md)</Title>
                    <Space>
                      {!editingSoul ? (
                        <Button
                          type="primary"
                          icon={<EditOutlined />}
                          onClick={() => setEditingSoul(true)}
                        >
                          编辑
                        </Button>
                      ) : (
                        <>
                          <Button
                            type="primary"
                            icon={<SaveOutlined />}
                            loading={savingSoul}
                            onClick={saveSoul}
                          >
                            保存
                          </Button>
                          <Button
                            onClick={() => {
                              setEditingSoul(false)
                              loadSoul()
                            }}
                          >
                            取消
                          </Button>
                        </>
                      )}
                      <Button
                        icon={<ReloadOutlined />}
                        onClick={loadSoul}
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
                    ) : editingSoul ? (
                      <TextArea
                        value={soulContent}
                        onChange={(e) => setSoulContent(e.target.value)}
                        rows={30}
                        className="soul-textarea"
                        placeholder="编辑 AI 身份配置..."
                      />
                    ) : (
                      <div className="soul-preview">
                        <MarkdownRenderer content={soulContent} />
                      </div>
                    )}
                  </div>
                </div>
              )
            },
            {
              key: 'contexts',
              label: (
                <span>
                  <SettingOutlined />
                  系统上下文
                </span>
              ),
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
          ]}
        />
      </Card>

      {/* 新建/编辑系统上下文弹窗 */}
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
