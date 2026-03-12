import { useState, useEffect, useRef } from 'react'
import { Button, Input, Select, Modal, message, Form } from 'antd'
import { PlusOutlined, CheckOutlined, CameraOutlined } from '@ant-design/icons'
import './ModelManager.css'
import { modelsAPI } from '../../api'

const { TextArea } = Input
const { Option } = Select

const PROVIDER_OPTIONS = [
  { value: 'openai', label: 'OpenAI' },
  { value: 'anthropic', label: 'Anthropic' },
  { value: 'azure', label: 'Azure OpenAI' },
  { value: 'custom', label: '自定义' }
]

const MODEL_PRESETS = {
  openai: ['gpt-4', 'gpt-4-turbo', 'gpt-3.5-turbo', 'gpt-4o', 'gpt-4o-mini'],
  anthropic: ['claude-3-opus-20240229', 'claude-3-sonnet-20240229', 'claude-3-haiku-20240307', 'claude-sonnet-4-20250514'],
  azure: ['gpt-4', 'gpt-35-turbo'],
  custom: []
}

function ModelManager() {
  const [models, setModels] = useState([])
  const [loading, setLoading] = useState(true)
  const [showModal, setShowModal] = useState(false)
  const [editingModel, setEditingModel] = useState(null)
  const [testingModel, setTestingModel] = useState(null)
  const [uploadingAvatar, setUploadingAvatar] = useState(false)
  const [form] = Form.useForm()
  const modelAvatarInputRef = useRef(null)

  useEffect(() => {
    fetchModels()
  }, [])

  const fetchModels = async () => {
    try {
      const data = await modelsAPI.getAll()
      setModels(data.models || [])
    } catch (err) {
      console.error('获取模型列表失败:', err)
    } finally {
      setLoading(false)
    }
  }

  const handleSubmit = async (values) => {
    try {
      const data = editingModel
        ? await modelsAPI.update(editingModel.id, values)
        : await modelsAPI.create(values)

      setShowModal(false)
      fetchModels()
      form.resetFields()
      setEditingModel(null)
      message.success(editingModel ? '模型已更新' : '模型已添加')
      // 若设置为当前使用，通知 Dashboard 和 Chat 同步
      if (data?.model?.is_active) {
        window.dispatchEvent(new CustomEvent('modelActivated', {
          detail: { model: data.model }
        }))
      }
    } catch (err) {
      console.error('保存模型失败:', err)
      message.error(err.message || '保存失败，请重试')
    }
  }

  const handleDelete = async (id) => {
    try {
      await modelsAPI.delete(id)
      fetchModels()
      message.success('模型已删除')
    } catch (err) {
      console.error('删除模型失败:', err)
      message.error(err.message || '删除失败，请重试')
    }
  }

  const handleActivate = async (id) => {
    try {
      const data = await modelsAPI.activate(id)
      fetchModels()
      message.success('模型已激活')
      // 通知 Dashboard 和 Chat 同步更新当前模型
      if (data?.model) {
        window.dispatchEvent(new CustomEvent('modelActivated', {
          detail: { model: data.model }
        }))
      }
    } catch (err) {
      console.error('激活模型失败:', err)
      message.error('激活失败')
    }
  }

  const handleTest = async (model) => {
    setTestingModel(model.id)
    try {
      const data = await modelsAPI.test(model.id)
      if (data.success) {
        message.success('连接测试成功！')
      } else {
        message.error(data.message)
      }
    } catch (err) {
      message.error(err.message || '测试失败，请检查网络')
    } finally {
      setTestingModel(null)
    }
  }

  const openEditModal = (model) => {
    setEditingModel(model)
    form.setFieldsValue({
      name: model.name,
      provider: model.provider,
      api_base: model.api_base || '',
      is_active: model.is_active,
    })
    setShowModal(true)
  }

  const openAddModal = () => {
    setEditingModel(null)
    form.resetFields()
    form.setFieldsValue({
      provider: 'openai',
      is_active: false,
    })
    setShowModal(true)
  }

  const handleProviderChange = (provider) => {
    form.setFieldsValue({
      name: MODEL_PRESETS[provider]?.[0] || '',
    })
  }

  const handleModelAvatarClick = () => modelAvatarInputRef.current?.click()
  const handleModelAvatarChange = async (e) => {
    const file = e.target.files?.[0]
    if (!file || !editingModel) return
    if (!file.type.startsWith('image/')) {
      message.error('请选择图片文件')
      return
    }
    if (file.size > 2 * 1024 * 1024) {
      message.error('头像大小不能超过 2MB')
      return
    }
    e.target.value = ''
    setUploadingAvatar(true)
    try {
      const data = await modelsAPI.uploadAvatar(editingModel.id, file)
      setEditingModel({ ...editingModel, avatar_url: data.avatar_url })
      fetchModels()
      message.success('头像已更新')
      if (data?.model?.is_active) {
        window.dispatchEvent(new CustomEvent('modelActivated', { detail: { model: data.model } }))
      }
    } catch (err) {
      message.error(err.message || '上传失败')
    } finally {
      setUploadingAvatar(false)
    }
  }

  return (
    <div className="model-manager-container">
      <div className="model-header">
        <div className="header-content">
          <h2>AI 模型配置</h2>
          <p>管理您的 AI 模型配置，添加或切换模型</p>
        </div>
        <Button
          type="primary"
          icon={<PlusOutlined />}
          onClick={openAddModal}
        >
          添加模型
        </Button>
      </div>

      {loading ? (
        <div className="loading-state">
          <div className="loading-spinner"></div>
          <p>加载中...</p>
        </div>
      ) : models.length === 0 ? (
        <div className="empty-state">
          <div className="empty-icon">⚙️</div>
          <h3>暂无模型配置</h3>
          <p>添加第一个 AI 模型来开始使用</p>
          <Button type="primary" icon={<PlusOutlined />} onClick={openAddModal}>
            添加模型
          </Button>
        </div>
      ) : (
        <div className="models-grid">
          {models.map(model => (
            <div
              key={model.id}
              className={`model-card ${model.is_active ? 'active' : ''}`}
            >
              <div className="model-card-header">
                <div className="model-avatar-wrap">
                  <img
                    src={model.avatar_url || '/default-model-avatar.png'}
                    alt=""
                    className="model-card-avatar"
                  />
                </div>
                <div className="model-info">
                  <h3>{model.name}</h3>
                  <span className="provider-badge">{model.provider}</span>
                </div>
                {model.is_active && (
                  <span className="active-badge">
                    <CheckOutlined /> 当前使用
                  </span>
                )}
              </div>

              {model.api_base && (
                <p className="api-base">API: {model.api_base}</p>
              )}

              <p className="model-date">
                添加于 {new Date(model.created_at).toLocaleDateString('zh-CN')}
              </p>

              <div className="model-actions">
                {!model.is_active && (
                  <Button
                    size="small"
                    onClick={() => handleActivate(model.id)}
                  >
                    设为当前
                  </Button>
                )}
                <Button
                  size="small"
                  loading={testingModel === model.id}
                  onClick={() => handleTest(model)}
                >
                  {testingModel === model.id ? '测试中...' : '测试'}
                </Button>
                <Button
                  size="small"
                  onClick={() => openEditModal(model)}
                >
                  编辑
                </Button>
                <Button
                  size="small"
                  danger
                  onClick={() => handleDelete(model.id)}
                >
                  删除
                </Button>
              </div>
            </div>
          ))}
        </div>
      )}

      <Modal
        title={editingModel ? '编辑模型' : '添加模型'}
        open={showModal}
        onCancel={() => {
          setShowModal(false)
          form.resetFields()
          setEditingModel(null)
        }}
        footer={null}
        width={520}
      >
        <Form
          form={form}
          layout="vertical"
          onFinish={handleSubmit}
          autoComplete="off"
        >
          <Form.Item
            label="提供商"
            name="provider"
            rules={[{ required: true, message: '请选择提供商' }]}
          >
            <Select onChange={handleProviderChange}>
              {PROVIDER_OPTIONS.map(opt => (
                <Option key={opt.value} value={opt.value}>{opt.label}</Option>
              ))}
            </Select>
          </Form.Item>

          <Form.Item
            label="模型名称"
            name="name"
            rules={[{ required: true, message: '请输入模型名称' }]}
          >
            <Input placeholder="如：gpt-4" list="model-suggestions" />
          </Form.Item>

          <Form.Item
            label="API Key"
            name="api_key"
            rules={[{ required: !editingModel, message: '请输入 API Key' }]}
          >
            <Input.Password placeholder="sk-..." />
          </Form.Item>

          <Form.Item
            label="API Base URL"
            name="api_base"
            tooltip="留空使用默认地址"
          >
            <Input placeholder="https://api.openai.com/v1" type="url" />
          </Form.Item>

          {editingModel && (
            <Form.Item label="模型头像">
              <div className="model-avatar-upload">
                <input
                  ref={modelAvatarInputRef}
                  type="file"
                  accept="image/png,image/jpeg,image/jpg,image/gif,image/webp"
                  onChange={handleModelAvatarChange}
                  style={{ display: 'none' }}
                />
                <div className="model-avatar-preview" onClick={handleModelAvatarClick}>
                  <img
                    src={editingModel.avatar_url || '/default-model-avatar.png'}
                    alt=""
                  />
                  <span className="model-avatar-upload-hint">点击更换</span>
                </div>
                {uploadingAvatar && <span className="avatar-uploading">上传中...</span>}
              </div>
            </Form.Item>
          )}

          <Form.Item
            label="添加后立即启用"
            name="is_active"
            valuePropName="checked"
            style={{ marginBottom: '24px' }}
          >
            <input type="checkbox" style={{ marginLeft: '8px' }} />
          </Form.Item>

          <Form.Item className="modal-actions">
            <Button onClick={() => {
              setShowModal(false)
              form.resetFields()
              setEditingModel(null)
            }}>
              取消
            </Button>
            <Button type="primary" htmlType="submit">
              {editingModel ? '保存修改' : '添加模型'}
            </Button>
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}

export default ModelManager
