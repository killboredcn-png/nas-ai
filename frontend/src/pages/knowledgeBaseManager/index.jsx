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
  Select,
  DatePicker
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
import './KnowledgeBaseManager.css'
import MarkdownRenderer from '../../components/MarkdownRenderer'
import { knowledgeAPI } from '../../api'

const { Title } = Typography
const { TextArea } = Input

// workspace 文件配置（短期记忆用 memory/YYYY-MM-DD.md）
const WORKSPACE_FILE_TABS = [
  { key: 'soul', path: 'soul.md', label: 'AI 身份', icon: FileTextOutlined },
  { key: 'rules', path: 'rules.md', label: '沟通规则', icon: BookOutlined },
  { key: 'short_term', path: '', label: '短期记忆', icon: BookOutlined },
  { key: 'long_term', path: '', label: '长期记忆', icon: BookOutlined },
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

  // 短期记忆：memory/YYYY-MM-DD.md，可选日期
  const [shortTermPath, setShortTermPath] = useState('')
  const [shortTermOptions, setShortTermOptions] = useState([])

  // 长期记忆（数据库，列表展示）
  const [longTermMemories, setLongTermMemories] = useState([])
  const [memorySearchKeyword, setMemorySearchKeyword] = useState('')
  const [memorySearchStartDate, setMemorySearchStartDate] = useState(null)
  const [memorySearchEndDate, setMemorySearchEndDate] = useState(null)
  const [memoryModalVisible, setMemoryModalVisible] = useState(false)
  const [editingMemoryId, setEditingMemoryId] = useState(null)
  const [editingContent, setEditingContent] = useState('')
  const [savingMemoryId, setSavingMemoryId] = useState(null)
  const [memoryForm] = Form.useForm()

  // 系统上下文
  const [contexts, setContexts] = useState([])
  const [contextModalVisible, setContextModalVisible] = useState(false)
  const [editingContext, setEditingContext] = useState(null)
  const [contextForm] = Form.useForm()

  // 根据 activeTab 确定当前文件路径
  const getCurrentPath = () => {
    if (activeTab === 'soul') return 'soul.md'
    if (activeTab === 'rules') return 'rules.md'
    if (activeTab === 'short_term') return shortTermPath || ''
    return 'soul.md'
  }

  // 加载 workspace 文件列表
  const loadWorkspaceFiles = async () => {
    try {
      const data = await knowledgeAPI.getWorkspaceFiles()
      setWorkspaceFiles(data.files || [])
      const daily = (data.files || []).filter(f => f.path.startsWith('memory/'))
      setShortTermOptions(daily)
      if (!shortTermPath && daily.length > 0) {
        setShortTermPath(daily[0].path)
      }
    } catch (err) {
      console.error('加载 workspace 文件列表失败:', err)
      message.error(err.message || '加载失败')
    }
  }

  // 加载当前文件内容
  const loadCurrentFile = async () => {
    const path = getCurrentPath()
    if (!path) return
    setLoading(true)
    try {
      const data = await knowledgeAPI.getWorkspaceFile(path)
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
    if (['soul', 'rules', 'short_term'].includes(activeTab)) {
      loadWorkspaceFiles()
    }
  }, [activeTab])

  useEffect(() => {
    if (['soul', 'rules', 'short_term'].includes(activeTab)) {
      loadCurrentFile()
    } else if (activeTab === 'long_term') {
      loadLongTermMemoriesList()
    } else {
      loadContexts()
    }
  }, [activeTab, shortTermPath])

  // 加载长期记忆列表
  const loadLongTermMemoriesList = async () => {
    setLoading(true)
    try {
      const data = await knowledgeAPI.getLongTermMemoriesList({
        keyword: memorySearchKeyword || undefined,
        start_date: memorySearchStartDate ? memorySearchStartDate.format('YYYY-MM-DD') : undefined,
        end_date: memorySearchEndDate ? memorySearchEndDate.format('YYYY-MM-DD') : undefined,
        limit: 50
      })
      setLongTermMemories(data.memories || [])
    } catch (err) {
      console.error('加载长期记忆失败:', err)
      message.error(err.message || '加载失败')
      setLongTermMemories([])
    } finally {
      setLoading(false)
    }
  }

  // 搜索长期记忆（复用列表加载）
  const searchLongTermMemories = () => loadLongTermMemoriesList()

  const openMemoryModal = () => {
    memoryForm.resetFields()
    setMemoryModalVisible(true)
  }

  const saveMemory = async () => {
    try {
      const values = await memoryForm.validateFields()
      await knowledgeAPI.createLongTermMemory({
        title: values.title || undefined,
        content: values.content,
        keywords: values.keywords ? values.keywords.split(/[,，\s]+/).filter(Boolean) : undefined
      })
      message.success('已添加记忆')
      setMemoryModalVisible(false)
      loadLongTermMemoriesList()
    } catch (err) {
      console.error('添加记忆失败:', err)
      message.error(err.message || '添加失败')
    }
  }

  const startEditMemory = (mem) => {
    setEditingMemoryId(mem.id)
    setEditingContent(mem.content || '')
  }

  const cancelEditMemory = () => {
    setEditingMemoryId(null)
    setEditingContent('')
  }

  const saveMemoryInline = async (mem) => {
    setSavingMemoryId(mem.id)
    try {
      await knowledgeAPI.updateLongTermMemory(mem.id, { content: editingContent })
      message.success('已保存')
      setEditingMemoryId(null)
      setEditingContent('')
      loadLongTermMemoriesList()
    } catch (err) {
      console.error('更新记忆失败:', err)
      message.error(err.message || '更新失败')
    } finally {
      setSavingMemoryId(null)
    }
  }

  const deleteMemory = (record) => {
    Modal.confirm({
      title: '确认删除',
      content: '确定要删除这条记忆吗？',
      onOk: async () => {
        try {
          await knowledgeAPI.deleteLongTermMemory(record.id)
          message.success('已删除')
          setEditingMemoryId(null)
          loadLongTermMemoriesList()
        } catch (err) {
          console.error('删除记忆失败:', err)
          message.error(err.message || '删除失败')
        }
      }
    })
  }

  // 保存当前文件
  const saveCurrentFile = async () => {
    const path = getCurrentPath()
    setSavingFile(true)
    try {
      await knowledgeAPI.updateWorkspaceFile(path, currentFileContent ?? '')
      message.success('已保存')
      setEditingFile(false)
      loadWorkspaceFiles()
      if (path === 'soul.md') {
        window.dispatchEvent(new CustomEvent('soulUpdated'))
      }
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
      const data = await knowledgeAPI.getContexts()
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
      if (editingContext) {
        await knowledgeAPI.updateContext(editingContext.id, values)
      } else {
        await knowledgeAPI.createContext(values)
      }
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
          await knowledgeAPI.deleteContext(id)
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
      const data = await knowledgeAPI.toggleContext(id)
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

  const renderWorkspaceFileTab = (tabKey) => {
    if (tabKey === 'long_term') {
      return (
        <div className="soul-tab">
          <div className="tab-header">
            <Title level={4}>长期记忆</Title>
            <Space wrap>
              <Button type="primary" icon={<PlusOutlined />} onClick={() => openMemoryModal()}>
                新增记忆
              </Button>
              <Button icon={<ReloadOutlined />} onClick={loadLongTermMemoriesList}>
                刷新
              </Button>
            </Space>
          </div>
          <div style={{ marginBottom: 16 }}>
            <Space wrap>
              <Input
                placeholder="关键字搜索（支持 RAG 相似度）"
                value={memorySearchKeyword}
                onChange={(e) => setMemorySearchKeyword(e.target.value)}
                style={{ width: 220 }}
                allowClear
              />
              <DatePicker
                placeholder="开始日期"
                value={memorySearchStartDate}
                onChange={setMemorySearchStartDate}
                style={{ width: 140 }}
              />
              <DatePicker
                placeholder="结束日期"
                value={memorySearchEndDate}
                onChange={setMemorySearchEndDate}
                style={{ width: 140 }}
              />
              <Button type="primary" onClick={searchLongTermMemories}>
                搜索
              </Button>
              <Button onClick={() => { setMemorySearchKeyword(''); setMemorySearchStartDate(null); setMemorySearchEndDate(null); loadLongTermMemoriesList() }}>
                重置
              </Button>
            </Space>
          </div>
          <div className="soul-content">
            {loading ? (
              <div className="loading-wrapper"><Spin size="large" /></div>
            ) : longTermMemories.length > 0 ? (
              <div className="long-term-memory-doc soul-preview">
                {longTermMemories.map((mem) => {
                  const isEditing = editingMemoryId === mem.id
                  return (
                    <div key={mem.id} className="memory-block">
                      <div className="memory-block-header">
                        <h2 className="memory-title">{mem.title || '未分类'}</h2>
                        <Space size="small">
                          {isEditing ? (
                            <>
                              <Button
                                type="link"
                                size="small"
                                icon={<SaveOutlined />}
                                loading={savingMemoryId === mem.id}
                                onClick={() => saveMemoryInline(mem)}
                              />
                              <Button
                                type="link"
                                size="small"
                                danger
                                icon={<DeleteOutlined />}
                                onClick={() => deleteMemory(mem)}
                              />
                              <Button
                                type="link"
                                size="small"
                                onClick={cancelEditMemory}
                              >
                                取消
                              </Button>
                            </>
                          ) : (
                            <Button
                              type="link"
                              size="small"
                              icon={<EditOutlined />}
                              onClick={() => startEditMemory(mem)}
                            />
                          )}
                        </Space>
                      </div>
                      <div className="memory-block-divider" />
                      <div className="memory-block-content">
                        {isEditing ? (
                          <TextArea
                            value={editingContent}
                            onChange={(e) => setEditingContent(e.target.value)}
                            rows={12}
                            className="soul-textarea"
                            placeholder="编辑 Markdown 内容..."
                          />
                        ) : (
                          <MarkdownRenderer content={mem.content || ''} />
                        )}
                      </div>
                    </div>
                  )
                })}
              </div>
            ) : (
              <div className="empty-file-hint">暂无长期记忆，可点击「新增记忆」添加</div>
            )}
          </div>
        </div>
      )
    }
    return (
      <div className="soul-tab">
        <div className="tab-header">
          <Title level={4}>
            {WORKSPACE_FILE_TABS.find(t => t.key === tabKey)?.label || ''}
            {tabKey === 'short_term' && shortTermPath && ` (${shortTermPath})`}
            {!['short_term', 'long_term'].includes(tabKey) && ` (${currentFilePath})`}
          </Title>
          <Space>
            {tabKey === 'short_term' && (
              <Select
                value={shortTermPath}
                onChange={setShortTermPath}
                style={{ width: 200 }}
                placeholder="选择日期文件"
                options={shortTermOptions.map(f => ({ value: f.path, label: f.path }))}
              />
            )}
            {!['long_term'].includes(tabKey) && (
              <>
                {!editingFile ? (
                  <Button type="primary" icon={<EditOutlined />} onClick={() => setEditingFile(true)} disabled={!getCurrentPath()}>
                    编辑
                  </Button>
                ) : (
                  <>
                    <Button type="primary" icon={<SaveOutlined />} loading={savingFile} onClick={saveCurrentFile}>
                      保存
                    </Button>
                    <Button onClick={() => { setEditingFile(false); loadCurrentFile() }}>
                      取消
                    </Button>
                  </>
                )}
                <Button icon={<ReloadOutlined />} onClick={loadCurrentFile} disabled={!getCurrentPath()}>
                  刷新
                </Button>
              </>
            )}
          </Space>
        </div>
        <div className="soul-content">
          {tabKey === 'short_term' && !shortTermPath ? (
            <div className="empty-file-hint">请先选择日期文件，或通过 AI 对话编辑 memory/YYYY-MM-DD.md 创建</div>
          ) : loading ? (
            <div className="loading-wrapper"><Spin size="large" /></div>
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
  }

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

      <Modal
        title="新增长期记忆"
        open={memoryModalVisible}
        onOk={saveMemory}
        onCancel={() => setMemoryModalVisible(false)}
        width={560}
      >
        <Form form={memoryForm} layout="vertical">
          <Form.Item
            label="分类标题"
            name="title"
            rules={[{ required: true, message: '请输入分类标题' }]}
            extra="如：用户偏好、游戏模式。多个片段可共用同一分类"
          >
            <Input placeholder="例如：用户偏好" />
          </Form.Item>
          <Form.Item
            label="记忆内容"
            name="content"
            rules={[{ required: true, message: '请输入记忆内容' }]}
          >
            <TextArea rows={4} placeholder="要记住的重要信息、用户偏好、经验总结等" />
          </Form.Item>
          <Form.Item
            label="关键字（可选）"
            name="keywords"
            extra="逗号分隔，用于检索匹配。不填则自动从内容提取"
          >
            <Input placeholder="例如：TMDB, 偏好, 游戏" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}

export default KnowledgeBaseManager
