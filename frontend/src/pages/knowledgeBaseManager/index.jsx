import { useState, useEffect } from 'react'
import {
  Table,
  Button,
  Switch,
  Tag,
  Space,
  message,
  Modal,
  Form,
  Input,
  Select,
  Card,
  Row,
  Col,
  Statistic,
  Typography,
  Divider,
  Popconfirm,
  Badge,
} from 'antd'
import {
  SyncOutlined,
  BookOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
  PlusOutlined,
  EditOutlined,
  DeleteOutlined,
  SearchOutlined,
  StarOutlined,
} from '@ant-design/icons'
import { knowledgeAPI } from '../../api'
import './index.css'

const { TextArea } = Input
const { Title } = Typography

function KnowledgeBaseManager() {
  const [knowledgeList, setKnowledgeList] = useState([])
  const [loading, setLoading] = useState(false)
  const [syncing, setSyncing] = useState(false)
  const [modalVisible, setModalVisible] = useState(false)
  const [editingKnowledge, setEditingKnowledge] = useState(null)
  const [form] = Form.useForm()
  const [searchText, setSearchText] = useState('')

  useEffect(() => {
    loadKnowledge()
  }, [])

  const loadKnowledge = async () => {
    setLoading(true)
    try {
      const data = await knowledgeAPI.getAll()
      setKnowledgeList(data.knowledge || [])
    } catch (err) {
      message.error('加载知识库失败：' + err.message)
    } finally {
      setLoading(false)
    }
  }

  const handleToggle = async (knowledgeId) => {
    try {
      await knowledgeAPI.toggle(knowledgeId)
      message.success('知识状态已更新')
      loadKnowledge()
    } catch (err) {
      message.error('更新知识状态失败：' + err.message)
    }
  }

  const handleSync = async () => {
    setSyncing(true)
    try {
      await knowledgeAPI.sync()
      message.success('知识已同步到向量数据库')
      loadKnowledge()
    } catch (err) {
      message.error('同步知识失败：' + err.message)
    } finally {
      setSyncing(false)
    }
  }

  const handleCreate = () => {
    setEditingKnowledge(null)
    form.resetFields()
    setModalVisible(true)
  }

  const handleEdit = (record) => {
    setEditingKnowledge(record)
    form.setFieldsValue({
      title: record.title,
      content: record.content,
      category: record.category,
      tags: record.tags,
      extra_data: record.extra_data,
    })
    setModalVisible(true)
  }

  const handleDelete = async (knowledgeId) => {
    try {
      await knowledgeAPI.delete(knowledgeId)
      message.success('知识已删除')
      loadKnowledge()
    } catch (err) {
      message.error('删除知识失败：' + err.message)
    }
  }

  const handleSubmit = async () => {
    try {
      const values = await form.validateFields()
      
      if (editingKnowledge) {
        await knowledgeAPI.update(editingKnowledge.id, values)
        message.success('知识已更新')
      } else {
        await knowledgeAPI.create(values)
        message.success('知识已创建')
      }
      
      setModalVisible(false)
      loadKnowledge()
    } catch (err) {
      if (err.message !== 'Validation failed') {
        message.error((editingKnowledge ? '更新' : '创建') + '知识失败：' + err.message)
      }
    }
  }

  const handleSearch = async () => {
    if (!searchText.trim()) {
      loadKnowledge()
      return
    }

    setLoading(true)
    try {
      const data = await knowledgeAPI.search(searchText.trim(), 100)
      setKnowledgeList(data.results || [])
      message.success(`找到 ${data.results?.length || 0} 条相关知识`)
    } catch (err) {
      message.error('搜索失败：' + err.message)
    } finally {
      setLoading(false)
    }
  }

  const columns = [
    {
      title: '标题',
      dataIndex: 'title',
      key: 'title',
      render: (title, record) => (
        <Space>
          <BookOutlined />
          <strong>{title}</strong>
          {record.is_active && (
            <Badge status="success" text="启用" />
          )}
        </Space>
      ),
    },
    {
      title: '分类',
      dataIndex: 'category',
      key: 'category',
      render: (category) => (
        category ? <Tag color="blue">{category}</Tag> : <Tag>未分类</Tag>
      ),
    },
    {
      title: '标签',
      dataIndex: 'tags',
      key: 'tags',
      render: (tags) => (
        <Space wrap>
          {tags && tags.length > 0 ? (
            tags.map((tag, index) => (
              <Tag key={index} color="green">{tag}</Tag>
            ))
          ) : (
            <span style={{ color: '#999' }}>无标签</span>
          )}
        </Space>
      ),
    },
    {
      title: '内容摘要',
      dataIndex: 'content',
      key: 'content',
      ellipsis: true,
      render: (content) => {
        const summary = content?.substring(0, 50) || '无内容'
        return content?.length > 50 ? summary + '...' : summary
      },
    },
    {
      title: '状态',
      dataIndex: 'is_active',
      key: 'is_active',
      render: (isActive) => (
        <Tag icon={isActive ? <CheckCircleOutlined /> : <CloseCircleOutlined />} color={isActive ? 'success' : 'default'}>
          {isActive ? '已启用' : '已禁用'}
        </Tag>
      ),
    },
    {
      title: '操作',
      key: 'action',
      width: 280,
      render: (_, record) => (
        <Space>
          <Button
            type="link"
            icon={<EditOutlined />}
            onClick={() => handleEdit(record)}
          >
            编辑
          </Button>
          <Popconfirm
            title="确定要删除这条知识吗？"
            onConfirm={() => handleDelete(record.id)}
            okText="确定"
            cancelText="取消"
          >
            <Button
              type="link"
              danger
              icon={<DeleteOutlined />}
            >
              删除
            </Button>
          </Popconfirm>
          <Switch
            checked={record.is_active}
            onChange={() => handleToggle(record.id)}
            checkedChildren="开"
            unCheckedChildren="关"
            size="small"
          />
        </Space>
      ),
    },
  ]

  const activeCount = knowledgeList.filter((k) => k.is_active).length
  const inactiveCount = knowledgeList.filter((k) => !k.is_active).length
  const categoryCount = new Set(knowledgeList.map((k) => k.category).filter(Boolean)).size

  return (
    <div className="knowledge-manager-container">
      <div className="page-header">
        <h1>知识库管理</h1>
        <Space>
          <Space.Compact>
            <Input
              placeholder="搜索知识库..."
              prefix={<SearchOutlined />}
              value={searchText}
              onChange={(e) => setSearchText(e.target.value)}
              onPressEnter={handleSearch}
              style={{ width: 250 }}
            />
            <Button type="primary" onClick={handleSearch}>搜索</Button>
            <Button onClick={() => { setSearchText(''); loadKnowledge() }}>重置</Button>
          </Space.Compact>
          <Button
            type="primary"
            icon={<SyncOutlined spin={syncing} />}
            onClick={handleSync}
            loading={syncing}
          >
            同步到向量数据库
          </Button>
          <Button
            type="primary"
            icon={<PlusOutlined />}
            onClick={handleCreate}
          >
            新建知识
          </Button>
        </Space>
      </div>

      <Row gutter={16} style={{ marginBottom: 24 }}>
        <Col span={6}>
          <Card>
            <Statistic
              title="知识总数"
              value={knowledgeList.length}
              prefix={<BookOutlined />}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic
              title="已启用"
              value={activeCount}
              prefix={<CheckCircleOutlined />}
              valueStyle={{ color: '#52c41a' }}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic
              title="已禁用"
              value={inactiveCount}
              prefix={<CloseCircleOutlined />}
              valueStyle={{ color: '#d9d9d9' }}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic
              title="分类数"
              value={categoryCount}
              prefix={<StarOutlined />}
              valueStyle={{ color: '#1890ff' }}
            />
          </Card>
        </Col>
      </Row>

      <Table
        columns={columns}
        dataSource={knowledgeList}
        loading={loading}
        rowKey="id"
        pagination={{
          pageSize: 10,
          showSizeChanger: true,
          showTotal: (total) => `共 ${total} 条知识`,
        }}
        scroll={{ x: 1000 }}
      />

      <div className="info-card">
        <h3>使用说明</h3>
        <ul>
          <li><strong>知识库作用：</strong>存储 AI 可以参考的专业知识、文档、指南等，AI 会在对话时智能检索相关知识</li>
          <li><strong>创建知识：</strong>点击"新建知识"按钮，填写标题、内容、分类和标签</li>
          <li><strong>编辑知识：</strong>点击每条知识的"编辑"按钮可以修改任意字段</li>
          <li><strong>启用/禁用：</strong>禁用的知识不会被 AI 检索到</li>
          <li><strong>搜索：</strong>可以根据标题或内容搜索知识库</li>
          <li><strong>同步：</strong>将知识同步到向量数据库，以便 AI 进行语义检索</li>
        </ul>
      </div>

      {/* 新建/编辑弹窗 */}
      <Modal
        title={editingKnowledge ? '编辑知识' : '新建知识'}
        open={modalVisible}
        onOk={handleSubmit}
        onCancel={() => setModalVisible(false)}
        width={800}
        okText={editingKnowledge ? '保存' : '创建'}
      >
        <Form
          form={form}
          layout="vertical"
          initialValues={{
            tags: [],
            extra_data: {},
          }}
        >
          <Form.Item
            name="title"
            label="标题"
            rules={[{ required: true, message: '请输入标题' }]}
          >
            <Input placeholder="请输入知识标题" />
          </Form.Item>

          <Form.Item
            name="content"
            label="内容"
            rules={[{ required: true, message: '请输入内容' }]}
          >
            <TextArea
              rows={8}
              placeholder="请输入知识内容，支持 Markdown 格式"
            />
          </Form.Item>

          <Row gutter={16}>
            <Col span={12}>
              <Form.Item
                name="category"
                label="分类"
              >
                <Select
                  placeholder="请选择或输入分类"
                  allowClear
                  showSearch
                  mode="tags"
                  maxTagCount="responsive"
                >
                  <Select.Option value="配置">配置</Select.Option>
                  <Select.Option value="教程">教程</Select.Option>
                  <Select.Option value="FAQ">FAQ</Select.Option>
                  <Select.Option value="API">API</Select.Option>
                  <Select.Option value="最佳实践">最佳实践</Select.Option>
                </Select>
              </Form.Item>
            </Col>

            <Col span={12}>
              <Form.Item
                name="tags"
                label="标签"
              >
                <Select
                  mode="tags"
                  placeholder="请输入标签，按回车确认"
                  tokenSeparators={[',', ' ']}
                  maxTagCount="responsive"
                />
              </Form.Item>
            </Col>
          </Row>

          <Form.Item
            name="extra_data"
            label="额外元数据（JSON 格式）"
            extra="可选，用于存储额外的结构化数据"
          >
            <TextArea
              rows={3}
              placeholder='例如：{"author": "admin", "version": "1.0"}'
            />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}

export default KnowledgeBaseManager
