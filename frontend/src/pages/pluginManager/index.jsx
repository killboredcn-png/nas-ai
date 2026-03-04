import { useState, useEffect } from 'react'
import {
  Card,
  Button,
  Switch,
  Tag,
  Space,
  message,
  Modal,
  Tooltip,
  Row,
  Col,
  Form,
  Input,
  Divider,
} from 'antd'
import {
  ToolOutlined,
  EditOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
  StarFilled,
  PlusOutlined,
} from '@ant-design/icons'
import { toolsAPI } from '../../api'
import './index.css'

const { TextArea } = Input

function ToolManager() {
  const [tools, setTools] = useState([])
  const [loading, setLoading] = useState(false)
  const [modalVisible, setModalVisible] = useState(false)
  const [editingTool, setEditingTool] = useState(null)
  const [form] = Form.useForm()

  useEffect(() => {
    loadTools()
  }, [])

  const loadTools = async () => {
    setLoading(true)
    try {
      const data = await toolsAPI.getAll()
      setTools(data.tools || [])
    } catch (err) {
      message.error('加载工具列表失败：' + err.message)
    } finally {
      setLoading(false)
    }
  }

  const handleToggle = async (toolId, e) => {
    e.stopPropagation()
    try {
      await toolsAPI.toggle(toolId)
      message.success('工具状态已更新')
      loadTools()
    } catch (err) {
      message.error('更新工具状态失败：' + err.message)
    }
  }

  const handleSetFrequent = async (toolId, isFrequent, e) => {
    e.stopPropagation()
    try {
      await toolsAPI.setFrequent(toolId, isFrequent)
      message.success(isFrequent ? '已设为常用工具' : '已设为不常用工具')
      loadTools()
    } catch (err) {
      message.error('更新工具设置失败：' + err.message)
    }
  }

  const handleEdit = (tool) => {
    setEditingTool(tool)
    form.setFieldsValue({
      name: tool.name,
      description: tool.description,
      function_name: tool.function_name,
      parameters: tool.parameters ? JSON.stringify(tool.parameters, null, 2) : '',
      is_active: tool.is_active,
      is_frequent: tool.is_frequent,
    })
    setModalVisible(true)
  }

  const handleSubmit = async () => {
    try {
      const values = await form.validateFields()
      
      // 注意：当前后端只支持修改 is_frequent 和 is_active
      // 如果需要修改其他字段，需要后端 API 支持
      if (editingTool) {
        // 更新常用状态
        if (values.is_frequent !== editingTool.is_frequent) {
          await toolsAPI.setFrequent(editingTool.id, values.is_frequent)
        }
        // 更新启用状态
        if (values.is_active !== editingTool.is_active) {
          await toolsAPI.toggle(editingTool.id)
        }
        message.success('工具已更新')
      }
      
      setModalVisible(false)
      loadTools()
    } catch (err) {
      if (err.message !== 'Validation failed') {
        message.error('更新工具失败：' + err.message)
      }
    }
  }

  const frequentCount = tools.filter((t) => t.is_frequent).length
  const activeCount = tools.filter((t) => t.is_active).length
  const inactiveCount = tools.filter((t) => !t.is_active).length

  return (
    <div className="tool-manager-container">
      <div className="page-header">
        <h1>工具管理</h1>
      </div>

      {/* 统计卡片 */}
      <Row gutter={16} style={{ marginBottom: 24 }}>
        <Col span={6}>
          <Card className="stat-card">
            <div className="stat-content">
              <div className="stat-icon" style={{ background: '#e6f7ff' }}>
                <ToolOutlined style={{ color: '#1890ff', fontSize: 24 }} />
              </div>
              <div className="stat-info">
                <div className="stat-value">{tools.length}</div>
                <div className="stat-label">工具总数</div>
              </div>
            </div>
          </Card>
        </Col>
        <Col span={6}>
          <Card className="stat-card">
            <div className="stat-content">
              <div className="stat-icon" style={{ background: '#fff7e6' }}>
                <StarFilled style={{ color: '#faad14', fontSize: 24 }} />
              </div>
              <div className="stat-info">
                <div className="stat-value" style={{ color: '#faad14' }}>{frequentCount}</div>
                <div className="stat-label">常用工具</div>
              </div>
            </div>
          </Card>
        </Col>
        <Col span={6}>
          <Card className="stat-card">
            <div className="stat-content">
              <div className="stat-icon" style={{ background: '#f6ffed' }}>
                <CheckCircleOutlined style={{ color: '#52c41a', fontSize: 24 }} />
              </div>
              <div className="stat-info">
                <div className="stat-value" style={{ color: '#52c41a' }}>{activeCount}</div>
                <div className="stat-label">已启用</div>
              </div>
            </div>
          </Card>
        </Col>
        <Col span={6}>
          <Card className="stat-card">
            <div className="stat-content">
              <div className="stat-icon" style={{ background: '#f5f5f5' }}>
                <CloseCircleOutlined style={{ color: '#d9d9d9', fontSize: 24 }} />
              </div>
              <div className="stat-info">
                <div className="stat-value" style={{ color: '#d9d9d9' }}>{inactiveCount}</div>
                <div className="stat-label">已禁用</div>
              </div>
            </div>
          </Card>
        </Col>
      </Row>

      {/* 工具卡片列表 */}
      <div className="tools-grid">
        {tools.map((tool) => (
          <Card
            key={tool.id}
            className="tool-card"
            hoverable
            onClick={() => handleEdit(tool)}
          >
            <div className="tool-card-body">
              {/* 上半部分：描述 */}
              <div className="tool-card-description">
                {tool.description || '无描述'}
              </div>
              
              {/* 下半部分：工具名称 */}
              <div className="tool-card-name">
                <ToolOutlined className="tool-card-name-icon" />
                <span>{tool.name}</span>
              </div>
              
              {/* 底部：按钮区 */}
              <div className="tool-card-actions">
                <div className="action-item">
                  <span className="action-label">启用</span>
                  <Switch
                    checked={tool.is_active}
                    onChange={() => handleToggle(tool.id)}
                    checkedChildren="开"
                    unCheckedChildren="关"
                    size="small"
                  />
                </div>
                <div className="action-item">
                  <span className="action-label">常用</span>
                  <Switch
                    checked={tool.is_frequent}
                    onChange={(checked) => handleSetFrequent(tool.id, checked)}
                    checkedChildren="是"
                    unCheckedChildren="否"
                    size="small"
                  />
                </div>
              </div>
            </div>
          </Card>
        ))}
      </div>

      {/* 编辑弹窗 */}
      <Modal
        title="编辑工具"
        open={modalVisible}
        onOk={handleSubmit}
        onCancel={() => setModalVisible(false)}
        width={700}
        okText="保存"
      >
        {editingTool && (
          <Form
            form={form}
            layout="vertical"
          >
            <Row gutter={16}>
              <Col span={12}>
                <Form.Item
                  name="name"
                  label="工具名称"
                  rules={[{ required: true, message: '请输入工具名称' }]}
                >
                  <Input disabled />
                </Form.Item>
              </Col>

              <Col span={12}>
                <Form.Item
                  name="function_name"
                  label="函数名"
                >
                  <Input disabled />
                </Form.Item>
              </Col>
            </Row>

            <Form.Item
              name="description"
              label="描述"
            >
              <TextArea
                rows={2}
                placeholder="请输入工具描述"
                disabled
              />
            </Form.Item>

            <Form.Item
              name="parameters"
              label="参数定义（JSON 格式）"
            >
              <TextArea
                rows={6}
                placeholder="请输入参数定义"
                disabled
              />
            </Form.Item>

            <Divider />

            <Row gutter={16}>
              <Col span={12}>
                <Form.Item
                  name="is_active"
                  label="工具状态"
                  valuePropName="checked"
                >
                  <Switch
                    checkedChildren="启用"
                    unCheckedChildren="禁用"
                  />
                </Form.Item>
              </Col>

              <Col span={12}>
                <Form.Item
                  name="is_frequent"
                  label="常用设置"
                  valuePropName="checked"
                >
                  <Switch
                    checkedChildren="常用"
                    unCheckedChildren="不常用"
                  />
                </Form.Item>
              </Col>
            </Row>

            <div className="form-note">
              <p>注意：工具的名称、描述和参数定义在系统初始化时设置，不可修改。</p>
              <p>您可以修改工具的<strong>启用状态</strong>和<strong>常用设置</strong>。</p>
            </div>
          </Form>
        )}
      </Modal>
    </div>
  )
}

export default ToolManager
