import { useState, useEffect } from 'react'
import { Button, Input, Modal, message, Form, Switch, Popconfirm, Card, Space, Select } from 'antd'
import { PlusOutlined, EditOutlined, DeleteOutlined, PlayCircleOutlined, ClockCircleOutlined, CheckCircleOutlined, CloseCircleOutlined } from '@ant-design/icons'
import { planTasksAPI } from '../../api'
import './TaskConfig.css'

const TASK_TYPES = [
  { value: 'message', label: '向 AI 发送消息' },
  { value: 'notify_user', label: '向用户发送消息' },
]

/** 表单内执行时间预览（调用后端解析 cron） */
function SchedulePreview({ getFieldValue }) {
  const [display, setDisplay] = useState('')
  const cronExpr = getFieldValue('cron_expression')?.trim()
  const runOnce = getFieldValue('run_once') ?? false

  useEffect(() => {
    if (!cronExpr) {
      setDisplay('')
      return
    }
    let cancelled = false
    planTasksAPI
      .parseSchedule(cronExpr, runOnce)
      .then((res) => {
        if (!cancelled && res?.success && res?.schedule_display) setDisplay(res.schedule_display)
        else if (!cancelled) setDisplay('')
      })
      .catch(() => {
        if (!cancelled) setDisplay('')
      })
    return () => { cancelled = true }
  }, [cronExpr, runOnce])

  if (!display) return null
  return (
    <div style={{ marginBottom: 16, color: 'var(--color-text-secondary)', fontSize: 12 }}>
      执行说明：{display}
    </div>
  )
}

function TaskConfig() {
  const [tasks, setTasks] = useState([])
  const [loading, setLoading] = useState(true)
  const [showModal, setShowModal] = useState(false)
  const [editingTask, setEditingTask] = useState(null)
  const [runLoading, setRunLoading] = useState(null)
  const [form] = Form.useForm()

  useEffect(() => {
    fetchData()
  }, [])

  const fetchData = async () => {
    try {
      setLoading(true)
      const tasksRes = await planTasksAPI.getAll()
      setTasks(tasksRes.data || [])
    } catch (err) {
      console.error('加载失败:', err)
      message.error(err.message || '加载失败')
    } finally {
      setLoading(false)
    }
  }

  const handleSubmit = async (values) => {
    const payload = {
      title: values.title?.trim(),
      task_type: values.task_type || 'message',
      message_content: values.message_content?.trim(),
      cron_expression: values.cron_expression?.trim(),
      run_once: values.run_once ?? false,
      is_active: values.is_active ?? true,
    }

    try {
      if (editingTask) {
        await planTasksAPI.update(editingTask.id, payload)
        message.success('已更新')
      } else {
        await planTasksAPI.create(payload)
        message.success('已添加')
      }
      setShowModal(false)
      form.resetFields()
      setEditingTask(null)
      fetchData()
    } catch (err) {
      message.error(err.message || '保存失败')
    }
  }

  const handleDelete = async (id) => {
    try {
      await planTasksAPI.delete(id)
      message.success('已删除')
      fetchData()
    } catch (err) {
      message.error(err.message || '删除失败')
    }
  }

  const handleRun = async (task) => {
    try {
      setRunLoading(task.id)
      await planTasksAPI.run(task.id)
      message.success('执行成功')
      fetchData()
    } catch (err) {
      message.error(err.message || '执行失败')
    } finally {
      setRunLoading(null)
    }
  }

  const openAddModal = () => {
    setEditingTask(null)
    form.resetFields()
    form.setFieldsValue({
      title: '',
      task_type: 'message',
      message_content: '',
      cron_expression: '0 9 * * *',
      run_once: false,
      is_active: true,
    })
    setShowModal(true)
  }

  const openEditModal = (task) => {
    setEditingTask(task)
    form.setFieldsValue({
      title: task.title || '',
      task_type: task.task_type || 'message',
      message_content: task.message_content,
      cron_expression: task.cron_expression || '0 9 * * *',
      run_once: task.run_once ?? false,
      is_active: task.is_active ?? true,
    })
    setShowModal(true)
  }

  if (loading) {
    return (
      <div className="task-config-container">
        <div className="task-config-header">
          <h1 className="task-config-title">任务配置</h1>
        </div>
        <div className="task-config-loading">加载中...</div>
      </div>
    )
  }

  return (
    <div className="task-config-container">
      <div className="task-config-header">
        <h1 className="task-config-title">计划任务</h1>
        <p className="task-config-subtitle">
          支持两种类型：向 AI 发送消息（由 AI 处理）或向用户发送消息（通过飞书/企业微信推送）。
        </p>
        <Button type="primary" icon={<PlusOutlined />} onClick={openAddModal}>
          新增计划任务
        </Button>
      </div>

      <div className="task-config-list">
        {tasks.length === 0 ? (
          <div className="task-config-empty">
            <ClockCircleOutlined className="task-config-empty-icon" />
            <p>暂无计划任务</p>
            <p className="task-config-empty-desc">点击「新增计划任务」添加定时消息，如每日提醒、定时汇报等</p>
          </div>
        ) : (
          tasks.map((task) => (
            <Card key={task.id} className="task-config-card" size="small">
              <div className="task-config-card-header">
                <div className="task-config-card-title">
                  <span className="task-config-card-type">
                    {task.title || '未命名'}
                  </span>
                  <span className="task-config-card-badge">
                    {TASK_TYPES.find((t) => t.value === task.task_type)?.label || '向 AI 发送'}
                  </span>
                  <span className="task-config-card-time">
                    {task.schedule_display || task.cron_expression || '未设置'}
                  </span>
                  {!task.is_active && <span className="task-config-card-disabled">已停用</span>}
                </div>
                <div className="task-config-card-actions">
                  <Button
                    type="text"
                    size="small"
                    icon={<PlayCircleOutlined />}
                    onClick={() => handleRun(task)}
                    loading={runLoading === task.id}
                    title="立即执行一次"
                  >
                    执行
                  </Button>
                  <Button type="text" size="small" icon={<EditOutlined />} onClick={() => openEditModal(task)}>
                    编辑
                  </Button>
                  <Popconfirm
                    title="确定删除此计划任务？"
                    onConfirm={() => handleDelete(task.id)}
                  >
                    <Button type="text" size="small" danger icon={<DeleteOutlined />}>
                      删除
                    </Button>
                  </Popconfirm>
                </div>
              </div>
              <div className="task-config-card-content">
                {task.message_content}
              </div>
              <div className="task-config-card-footer task-config-execution-status">
                {task.last_run_at ? (
                  <>
                    <span className="task-config-last-run">
                      {task.last_run_status === 'success' ? (
                        <CheckCircleOutlined className="task-config-status-success" title="上次执行成功" />
                      ) : task.last_run_status === 'failed' ? (
                        <CloseCircleOutlined className="task-config-status-failed" title="上次执行失败" />
                      ) : null}
                      上次执行：{new Date(task.last_run_at).toLocaleString('zh-CN')}
                    </span>
                    {task.last_run_status === 'failed' && task.last_run_error && (
                      <span className="task-config-run-error" title={task.last_run_error}>
                        失败原因：{task.last_run_error}
                      </span>
                    )}
                  </>
                ) : (
                  <span className="task-config-never-run">尚未执行</span>
                )}
              </div>
            </Card>
          ))
        )}
      </div>

      <Modal
        title={editingTask ? '编辑计划任务' : '新增计划任务'}
        open={showModal}
        onCancel={() => {
          setShowModal(false)
          setEditingTask(null)
        }}
        footer={null}
        width={520}
      >
        <Form form={form} layout="vertical" onFinish={handleSubmit}>
          <Form.Item
            name="title"
            label="任务标题"
            rules={[{ required: true, message: '请输入任务标题' }]}
          >
            <Input placeholder="如：每日早报、定时提醒" />
          </Form.Item>
          <Form.Item name="task_type" label="任务类型" rules={[{ required: true }]}>
            <Select options={TASK_TYPES} />
          </Form.Item>
          <Form.Item
            name="cron_expression"
            label="Cron 表达式"
            extra="5 段格式：分 时 日 月 周。例：0 9 * * * 每天 9:00，0 9 * * 1-5 工作日 9:00"
            rules={[{ required: true, message: '请输入 cron 表达式' }]}
          >
            <Input placeholder="0 9 * * *" />
          </Form.Item>
          <Form.Item
            noStyle
            shouldUpdate={(prev, curr) =>
              prev.cron_expression !== curr.cron_expression || prev.run_once !== curr.run_once
            }
          >
            {({ getFieldValue }) => <SchedulePreview getFieldValue={getFieldValue} />}
          </Form.Item>
          <Form.Item name="run_once" label="仅执行一次" valuePropName="checked">
            <Switch checkedChildren="是" unCheckedChildren="否" />
          </Form.Item>
          <Form.Item
            noStyle
            shouldUpdate={(prev, curr) => prev.task_type !== curr.task_type}
          >
            {({ getFieldValue }) => {
              const isNotifyUser = getFieldValue('task_type') === 'notify_user'
              return (
                <Form.Item
                  name="message_content"
                  label="消息内容"
                  rules={[{ required: true, message: '请输入消息内容' }]}
                >
                  <Input.TextArea
                    rows={4}
                    placeholder={
                      isNotifyUser
                        ? '到达指定时间后，将以此内容通过飞书/企业微信推送给可通知的用户'
                        : '到达指定时间后，将以此内容作为用户消息发送给 AI，由 AI 处理'
                    }
                  />
                </Form.Item>
              )
            }}
          </Form.Item>
          <Form.Item name="is_active" label="启用" valuePropName="checked">
            <Switch />
          </Form.Item>
          <Form.Item>
            <Space>
              <Button type="primary" htmlType="submit">
                {editingTask ? '保存' : '添加'}
              </Button>
              <Button onClick={() => setShowModal(false)}>取消</Button>
            </Space>
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}

export default TaskConfig
