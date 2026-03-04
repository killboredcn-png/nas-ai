import { useState, useEffect } from 'react'
import './ModelManager.css'

const API_BASE = 'http://localhost:18123/api'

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

function ModelManager({ onNavigate }) {
  const [models, setModels] = useState([])
  const [loading, setLoading] = useState(true)
  const [showModal, setShowModal] = useState(false)
  const [editingModel, setEditingModel] = useState(null)
  const [testingModel, setTestingModel] = useState(null)
  
  const [formData, setFormData] = useState({
    name: '',
    provider: 'openai',
    api_key: '',
    api_base: '',
    is_active: false
  })

  useEffect(() => {
    fetchModels()
  }, [])

  const fetchModels = async () => {
    try {
      const response = await fetch(`${API_BASE}/models`, { credentials: 'include' })
      const data = await response.json()
      setModels(data.models || [])
    } catch (err) {
      console.error('获取模型列表失败:', err)
    } finally {
      setLoading(false)
    }
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    
    const url = editingModel 
      ? `${API_BASE}/models/${editingModel.id}` 
      : `${API_BASE}/models`
    const method = editingModel ? 'PUT' : 'POST'
    
    try {
      const response = await fetch(url, {
        method,
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify(formData)
      })
      
      const data = await response.json()
      
      if (response.ok) {
        setShowModal(false)
        fetchModels()
        resetForm()
      } else {
        alert(data.error || '操作失败')
      }
    } catch (err) {
      console.error('保存模型失败:', err)
      alert('保存失败，请重试')
    }
  }

  const handleDelete = async (id) => {
    if (!confirm('确定要删除这个模型吗？相关的聊天历史也会被删除。')) return
    
    try {
      const response = await fetch(`${API_BASE}/models/${id}`, {
        method: 'DELETE',
        credentials: 'include'
      })
      
      if (response.ok) {
        fetchModels()
      } else {
        const data = await response.json()
        alert(data.error || '删除失败')
      }
    } catch (err) {
      console.error('删除模型失败:', err)
      alert('删除失败，请重试')
    }
  }

  const handleActivate = async (id) => {
    try {
      const response = await fetch(`${API_BASE}/models/${id}/activate`, {
        method: 'POST',
        credentials: 'include'
      })
      
      if (response.ok) {
        fetchModels()
      }
    } catch (err) {
      console.error('激活模型失败:', err)
    }
  }

  const handleTest = async (model) => {
    setTestingModel(model.id)
    try {
      const response = await fetch(`${API_BASE}/models/${model.id}/test`, {
        method: 'POST',
        credentials: 'include'
      })
      
      const data = await response.json()
      if (data.success) {
        alert('✅ 连接测试成功！')
      } else {
        alert(`❌ ${data.message}`)
      }
    } catch (err) {
      console.error('测试模型失败:', err)
      alert('测试失败，请检查网络')
    } finally {
      setTestingModel(null)
    }
  }

  const resetForm = () => {
    setFormData({
      name: '',
      provider: 'openai',
      api_key: '',
      api_base: '',
      is_active: false
    })
    setEditingModel(null)
  }

  const openEditModal = (model) => {
    setEditingModel(model)
    setFormData({
      name: model.name,
      provider: model.provider,
      api_key: '',
      api_base: model.api_base || '',
      is_active: model.is_active
    })
    setShowModal(true)
  }

  const openAddModal = () => {
    resetForm()
    setShowModal(true)
  }

  const handleProviderChange = (provider) => {
    setFormData(prev => ({
      ...prev,
      provider,
      name: MODEL_PRESETS[provider]?.[0] || ''
    }))
  }

  return (
    <div className="model-manager-container">
      <div className="model-header">
        <div>
          <h2>AI 模型配置</h2>
          <p>管理您的 AI 模型配置，添加或切换模型</p>
        </div>
        <button className="btn-primary" onClick={openAddModal}>
          + 添加模型
        </button>
      </div>

      {loading ? (
        <div className="loading-state">加载中...</div>
      ) : models.length === 0 ? (
        <div className="empty-state">
          <p>暂无模型配置</p>
          <button className="btn-primary" onClick={openAddModal}>
            添加第一个模型
          </button>
        </div>
      ) : (
        <div className="models-grid">
          {models.map(model => (
            <div 
              key={model.id} 
              className={`model-card ${model.is_active ? 'active' : ''}`}
            >
              <div className="model-card-header">
                <div className="model-info">
                  <h3>{model.name}</h3>
                  <span className="provider-badge">{model.provider}</span>
                </div>
                {model.is_active && (
                  <span className="active-badge">当前使用</span>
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
                  <button 
                    className="btn-secondary" 
                    onClick={() => handleActivate(model.id)}
                  >
                    设为当前
                  </button>
                )}
                <button 
                  className="btn-secondary" 
                  onClick={() => handleTest(model)}
                  disabled={testingModel === model.id}
                >
                  {testingModel === model.id ? '测试中...' : '测试连接'}
                </button>
                <button 
                  className="btn-secondary" 
                  onClick={() => openEditModal(model)}
                >
                  编辑
                </button>
                <button 
                  className="btn-danger" 
                  onClick={() => handleDelete(model.id)}
                >
                  删除
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {showModal && (
        <div className="modal-overlay" onClick={() => setShowModal(false)}>
          <div className="modal-content" onClick={e => e.stopPropagation()}>
            <div className="modal-header">
              <h3>{editingModel ? '编辑模型' : '添加模型'}</h3>
              <button className="modal-close" onClick={() => setShowModal(false)}>×</button>
            </div>
            
            <form onSubmit={handleSubmit}>
              <div className="form-group">
                <label>提供商</label>
                <select 
                  value={formData.provider} 
                  onChange={e => handleProviderChange(e.target.value)}
                  required
                >
                  {PROVIDER_OPTIONS.map(opt => (
                    <option key={opt.value} value={opt.value}>{opt.label}</option>
                  ))}
                </select>
              </div>
              
              <div className="form-group">
                <label>模型名称</label>
                <input
                  type="text"
                  value={formData.name}
                  onChange={e => setFormData(prev => ({ ...prev, name: e.target.value }))}
                  placeholder="如：gpt-4"
                  list="model-suggestions"
                  required
                />
                <datalist id="model-suggestions">
                  {MODEL_PRESETS[formData.provider]?.map(name => (
                    <option key={name} value={name} />
                  ))}
                </datalist>
              </div>
              
              <div className="form-group">
                <label>API Key <span className="required">*</span></label>
                <input
                  type="password"
                  value={formData.api_key}
                  onChange={e => setFormData(prev => ({ ...prev, api_key: e.target.value }))}
                  placeholder="sk-..."
                  required={editingModel ? false : true}
                />
                {editingModel && <small>留空则不修改</small>}
              </div>
              
              <div className="form-group">
                <label>API Base URL <span className="optional">（可选）</span></label>
                <input
                  type="url"
                  value={formData.api_base}
                  onChange={e => setFormData(prev => ({ ...prev, api_base: e.target.value }))}
                  placeholder="https://api.openai.com/v1"
                />
                <small>留空使用默认地址</small>
              </div>
              
              <div className="form-group checkbox-group">
                <label>
                  <input
                    type="checkbox"
                    checked={formData.is_active}
                    onChange={e => setFormData(prev => ({ ...prev, is_active: e.target.checked }))}
                  />
                  添加后立即启用
                </label>
              </div>
              
              <div className="modal-actions">
                <button type="button" className="btn-secondary" onClick={() => setShowModal(false)}>
                  取消
                </button>
                <button type="submit" className="btn-primary">
                  {editingModel ? '保存修改' : '添加模型'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}

export default ModelManager
