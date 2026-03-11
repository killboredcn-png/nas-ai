import React, { useState, useEffect, useRef } from 'react';
import { Modal, Button } from 'antd';
import { LeftOutlined, RightOutlined, CloseOutlined } from '@ant-design/icons';
import './SkillManager.css';
import { getSkills } from '../../api';

const SkillManager = () => {
  const [skills, setSkills] = useState([]);
  const [loading, setLoading] = useState(true);
  const [bookModalOpen, setBookModalOpen] = useState(false);
  const [selectedSkill, setSelectedSkill] = useState(null);
  const [currentPage, setCurrentPage] = useState(0);
  const contentScrollRef = useRef(null);

  useEffect(() => {
    const fetchSkills = async () => {
      try {
        setLoading(true);
        const response = await getSkills();
        if (response.success) {
          setSkills(response.data || []);
        }
      } catch (error) {
        console.error('获取技能列表失败:', error);
      } finally {
        setLoading(false);
      }
    };

    fetchSkills();
  }, []);

  const openBook = (skill) => {
    setSelectedSkill(skill);
    setCurrentPage(0);
    setBookModalOpen(true);
  };

  const closeBook = () => {
    setBookModalOpen(false);
    setSelectedSkill(null);
    setCurrentPage(0);
  };

  const nextPage = () => {
    const total = selectedSkill?.tools?.length || 0;
    if (currentPage < total - 1) setCurrentPage((p) => p + 1);
  };

  const prevPage = () => {
    if (currentPage > 0) setCurrentPage((p) => p - 1);
  };

  // 翻页时滚动到顶部，避免内容位置跳动
  useEffect(() => {
    if (contentScrollRef.current) {
      contentScrollRef.current.scrollTop = 0;
    }
  }, [currentPage]);

  const renderToolPage = (tool) => {
    const parameters = tool.parameters;
    const hasParams = parameters?.properties && Object.keys(parameters.properties).length > 0;
    const required = parameters?.required || [];

    return (
      <div className="book-page-content">
        <h3 className="book-page-tool-name">{tool.name}</h3>
        <p className="book-page-tool-desc">{tool.description}</p>
        {hasParams && (
          <div className="book-page-params">
            <h4 className="book-page-params-title">参数说明</h4>
            <table className="book-params-table">
              <thead>
                <tr>
                  <th>参数</th>
                  <th>类型</th>
                  <th>描述</th>
                  <th>必填</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(parameters.properties).map(([name, prop]) => (
                  <tr key={name}>
                    <td><code>{name}</code></td>
                    <td>{prop.type}</td>
                    <td>{prop.description || '-'}</td>
                    <td>{required.includes(name) ? '是' : '否'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    );
  };

  const totalPages = selectedSkill?.tools?.length || 0;
  const currentTool = selectedSkill?.tools?.[currentPage];
  const canPrev = currentPage > 0;
  const canNext = currentPage < totalPages - 1;

  if (loading) {
    return (
      <div className="skill-manager-container">
        <div className="skill-manager-header">
          <h1 className="skill-manager-title">技能管理</h1>
        </div>
        <div className="empty-state">
          <div className="empty-state-icon">⏳</div>
          <div className="empty-state-text">加载中...</div>
        </div>
      </div>
    );
  }

  if (skills.length === 0) {
    return (
      <div className="skill-manager-container">
        <div className="skill-manager-header">
          <h1 className="skill-manager-title">技能管理</h1>
        </div>
        <div className="empty-state">
          <div className="empty-state-icon">🎯</div>
          <div className="empty-state-text">暂无技能</div>
          <div className="empty-state-subtext">技能是工具的分组，AI 在聊天中通过技能调用工具</div>
        </div>
      </div>
    );
  }

  return (
    <div className="skill-manager-container">
      <div className="skill-manager-header">
        <h1 className="skill-manager-title">技能管理</h1>
        <p className="skill-manager-subtitle">点击技能卡片，分页查看下属工具</p>
      </div>

      <div className="bookshelf">
        {skills.map((skill) => (
          <div
            key={skill.id}
            className="book-card"
            onClick={() => openBook(skill)}
          >
            <div className="book-spine"></div>
            <div className="book-cover">
              <h3 className="book-title">{skill.name}</h3>
              <p className="book-desc">{skill.description}</p>
              <span className="book-badge">{skill.tools?.length || 0} 个工具</span>
            </div>
          </div>
        ))}
      </div>

      <Modal
        open={bookModalOpen}
        onCancel={closeBook}
        footer={null}
        width={680}
        centered
        closable={false}
        className="skill-book-modal"
        styles={{ body: { padding: 0 } }}
      >
        <div className="book-modal-inner">
          <div className="book-modal-header">
            <h2 className="book-modal-title">{selectedSkill?.name}</h2>
            <Button
              type="text"
              icon={<CloseOutlined />}
              onClick={closeBook}
              className="book-modal-close"
            />
          </div>

          <div className="book-pages-container">
            <div className="book-page-paper" ref={contentScrollRef}>
              {currentTool ? (
                <>
                  <div className="book-page-number">
                    第 {currentPage + 1} 页 / 共 {totalPages} 页
                  </div>
                  {renderToolPage(currentTool)}
                </>
              ) : (
                <div className="book-page-empty">
                  <p>该技能暂无工具</p>
                </div>
              )}
            </div>
          </div>

          <div className="book-modal-nav">
            <Button
              icon={<LeftOutlined />}
              onClick={prevPage}
              disabled={!canPrev}
              className="book-nav-btn"
            >
              上一页
            </Button>
            <span className="book-page-indicator">
              {currentPage + 1} / {totalPages || 1}
            </span>
            <Button
              icon={<RightOutlined />}
              iconPosition="end"
              onClick={nextPage}
              disabled={!canNext}
              className="book-nav-btn"
            >
              下一页
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
};

export default SkillManager;
