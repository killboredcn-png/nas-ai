import React, { useState, useEffect } from 'react';
import './ToolManager.css';
import { getTools } from '../../api';

const ToolManager = () => {
  const [activeTab, setActiveTab] = useState('system'); // 'system' 或 'user'
  const [systemTools, setSystemTools] = useState([]);
  const [loading, setLoading] = useState(true);

  // 获取系统工具列表
  useEffect(() => {
    const fetchTools = async () => {
      try {
        setLoading(true);
        const response = await getTools();
        if (response.success) {
          setSystemTools(response.data);
        }
      } catch (error) {
        console.error('获取工具列表失败:', error);
      } finally {
        setLoading(false);
      }
    };

    fetchTools();
  }, []);

  // 渲染工具参数表格
  const renderParameters = (parameters) => {
    if (!parameters || !parameters.properties) {
      return <p className="tool-category">无参数</p>;
    }

    const required = parameters.required || [];

    return (
      <div className="parameters-section">
        <h4 className="parameters-title">参数</h4>
        <table className="parameters-table">
          <thead>
            <tr>
              <th>参数名</th>
              <th>类型</th>
              <th>描述</th>
              <th>必填</th>
              <th>默认值</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(parameters.properties).map(([name, prop]) => (
              <tr key={name}>
                <td>{name}</td>
                <td>{prop.type}</td>
                <td>{prop.description || '-'}</td>
                <td>{required.includes(name) ? '是' : '否'}</td>
                <td>{prop.default !== undefined ? prop.default : '-'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  };

  // 渲染工具卡片
  const renderToolCard = (tool) => {
    return (
      <div key={tool.id} className="tool-card">
        <div className="tool-card-header">
          <h3 className="tool-name">{tool.name}</h3>
          <span className={`tool-type-badge ${tool.tool_type}`}>
            {tool.tool_type === 'chat' ? '聊天工具' : '通用工具'}
          </span>
        </div>
        <p className="tool-description">{tool.description}</p>
        <p className="tool-category">分类: {tool.category}</p>
      </div>
    );
  };

  // 渲染系统工具页面
  const renderSystemTools = () => {
    if (loading) {
      return (
        <div className="empty-state">
          <div className="empty-state-icon">⏳</div>
          <div className="empty-state-text">加载中...</div>
        </div>
      );
    }

    if (systemTools.length === 0) {
      return (
        <div className="empty-state">
          <div className="empty-state-icon">🔧</div>
          <div className="empty-state-text">暂无系统工具</div>
        </div>
      );
    }

    return (
      <div className="tool-list">
        {systemTools.map(tool => renderToolCard(tool))}
      </div>
    );
  };

  // 渲染用户工具页面（留空）
  const renderUserTools = () => {
    return (
      <div className="empty-state">
        <div className="empty-state-icon">👤</div>
        <div className="empty-state-text">暂无用户工具</div>
        <div className="empty-state-subtext">用户工具功能即将上线</div>
      </div>
    );
  };

  return (
    <div className="tool-manager-container">
      <div className="tool-manager-header">
        <h1 className="tool-manager-title">工具管理</h1>
      </div>

      <div className="tool-tabs">
        <div
          className={`tool-tab ${activeTab === 'system' ? 'active' : ''}`}
          onClick={() => setActiveTab('system')}
        >
          系统工具
        </div>
        <div
          className={`tool-tab ${activeTab === 'user' ? 'active' : ''}`}
          onClick={() => setActiveTab('user')}
        >
          用户工具
        </div>
      </div>

      <div className="tool-content">
        {activeTab === 'system' ? renderSystemTools() : renderUserTools()}
      </div>
    </div>
  );
};

export default ToolManager;