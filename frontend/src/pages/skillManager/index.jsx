import React, { useState, useEffect, useRef } from 'react';
import { Modal, Button, Input, message, Tooltip, Switch } from 'antd';
import { LeftOutlined, RightOutlined, CloseOutlined, SettingOutlined, QuestionCircleOutlined, FileTextOutlined, AppstoreOutlined, UnorderedListOutlined } from '@ant-design/icons';
import MarkdownRenderer from '../../components/MarkdownRenderer';
import './SkillManager.css';
import { getSkills, skillsAPI, toolsAPI } from '../../api';

const SKILL_DOC_PATHS = {
  docker: '/docs/skills/docker.md',
};

const SKILL_ICONS = {
  time: '/images/skills/time.svg',
  chat_tool: '/images/skills/chat_tool.svg',
  file: '/images/skills/file.svg',
  emby: '/images/skills/emby.svg',
  tmdb: '/images/skills/tmdb.svg',
  moviepilot: '/images/skills/moviepilot.svg',
  plan_task: '/images/skills/plan_task.svg',
  docker: '/images/skills/docker.svg',
  memory: '/images/skills/memory.svg',
  postgres: '/images/skills/postgres.png',
  certificate: '/images/skills/certificate.svg',
};

const SkillManager = () => {
  const [skills, setSkills] = useState([]);
  const [loading, setLoading] = useState(true);
  const [bookModalOpen, setBookModalOpen] = useState(false);
  const [selectedSkill, setSelectedSkill] = useState(null);
  const [currentPage, setCurrentPage] = useState(0);
  const [configForm, setConfigForm] = useState({});
  const [configSaving, setConfigSaving] = useState(false);
  const [showConfigPanel, setShowConfigPanel] = useState(false);
  const [docPanelOpen, setDocPanelOpen] = useState(false);
  const [docContent, setDocContent] = useState('');
  const [docLoading, setDocLoading] = useState(false);
  const [layoutMode, setLayoutMode] = useState('grid'); // 'grid' | 'list'，默认表格/卡片布局
  const contentScrollRef = useRef(null);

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

  useEffect(() => {
    fetchSkills();
  }, []);

  const openBook = (skill) => {
    setSelectedSkill(skill);
    setCurrentPage(0);
    setConfigForm(skill?.config || {});
    const schema = skill?.config_schema?.properties ? skill.config_schema : (skill?.slug && knownConfigSchemas[skill.slug]) || null;
    const hasSchema = schema?.properties && Object.keys(schema.properties).length > 0;
    setShowConfigPanel(!!(skill?.is_configured === false && hasSchema));
    setBookModalOpen(true);
  };

  const closeBook = () => {
    setBookModalOpen(false);
    setSelectedSkill(null);
    setCurrentPage(0);
    setDocPanelOpen(false);
  };

  const openDocPanel = async (slug) => {
    const path = SKILL_DOC_PATHS[slug];
    if (!path) return;
    setDocPanelOpen(true);
    setDocContent('');
    setDocLoading(true);
    try {
      const res = await fetch(path);
      const text = await res.text();
      setDocContent(text || '文档加载失败');
    } catch {
      setDocContent('文档加载失败，请稍后重试');
    } finally {
      setDocLoading(false);
    }
  };

  // 第一页为目录，后续每页为工具详情；总页数 = 1 + 工具数
  const totalTools = selectedSkill?.tools?.length || 0;
  const totalPages = totalTools + 1;

  const nextPage = () => {
    if (currentPage < totalPages - 1) setCurrentPage((p) => p + 1);
  };

  const prevPage = () => {
    if (currentPage > 0) setCurrentPage((p) => p - 1);
  };

  const goToToolPage = (index) => {
    setCurrentPage(index + 1); // 目录后第一页对应 tools[0]
  };

  // 技能配置：优先用 API 返回的 config_schema，Emby 等已知技能有 fallback
  const knownConfigSchemas = {
    emby: {
      properties: {
        server_url: { type: 'string', description: 'Emby 服务器地址，如 http://192.168.1.100:8096' },
        api_key: { type: 'string', description: 'Emby API 密钥' },
        user_id: { type: 'string', description: '可选，用于媒体库、最近添加等。不填则自动获取首个用户' },
      },
      required: ['server_url', 'api_key'],
    },
    file: {
      properties: {
        allowed_dirs: {
          type: 'string',
          description: '允许操作的目录或文件列表，一行一个，格式：路径 权限。权限 r=只读，rw=读写。目录允许其下所有子路径；文件仅允许该文件本身',
          format: 'textarea',
        },
      },
    },
  };
  const configSchema = selectedSkill?.config_schema?.properties
    ? selectedSkill.config_schema
    : selectedSkill?.slug && knownConfigSchemas[selectedSkill.slug]
      ? knownConfigSchemas[selectedSkill.slug]
      : null;
  const hasConfigSchema = configSchema?.properties && Object.keys(configSchema.properties).length > 0;

  const handleSaveConfig = async () => {
    if (!selectedSkill?.id) return;
    setConfigSaving(true);
    try {
      const res = await skillsAPI.update(selectedSkill.id, { config: configForm });
      if (res.success) {
        message.success('配置已保存');
        setSelectedSkill(res.data);
        setSkills((prev) => prev.map((s) => (s.id === res.data.id ? res.data : s)));
      }
    } catch (err) {
      message.error(err.message || '保存失败');
    } finally {
      setConfigSaving(false);
    }
  };

  const handleSkillToggle = async (skill, checked, e) => {
    e?.stopPropagation?.();
    // 若启用但未配置关键参数，提示用户需先配置
    if (checked && skill.is_configured === false) {
      message.warning('需要配置参数才能启用该技能，请先完成技能参数配置');
      return;
    }
    try {
      const res = await skillsAPI.update(skill.id, { is_active: checked });
      if (res.success) {
        message.success(checked ? '技能已启用' : '技能已停用');
        setSkills((prev) => prev.map((s) => (s.id === res.data.id ? res.data : s)));
        if (selectedSkill?.id === skill.id) setSelectedSkill(res.data);
      }
    } catch (err) {
      message.error(err.message || '操作失败');
    }
  };

  const handleToolToggle = async (tool, checked, e) => {
    e?.stopPropagation?.();
    try {
      const res = await toolsAPI.update(tool.id, { is_active: checked });
      if (res.success) {
        message.success(checked ? '工具已启用' : '工具已停用');
        const updatedTool = res.data;
        setSelectedSkill((prev) => {
          if (!prev) return prev;
          const tools = prev.tools.map((t) => (t.id === updatedTool.id ? updatedTool : t));
          return { ...prev, tools };
        });
        setSkills((prev) =>
          prev.map((s) =>
            s.id === selectedSkill?.id
              ? { ...s, tools: s.tools.map((t) => (t.id === updatedTool.id ? updatedTool : t)) }
              : s
          )
        );
      }
    } catch (err) {
      message.error(err.message || '操作失败');
    }
  };

  const updateConfigField = (key, value) => {
    setConfigForm((prev) => ({ ...prev, [key]: value }));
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

  const currentTool = currentPage > 0 ? selectedSkill?.tools?.[currentPage - 1] : null;
  const isDirectoryPage = currentPage === 0;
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

  const renderSkillCard = (skill) => {
    const hasRequiredConfig = (skill.config_schema?.required?.length || 0) > 0;
    const isEffectivelyDisabled = !skill.is_active || (hasRequiredConfig && !skill.is_configured);
    return (
      <div
        key={skill.id}
        className={`book-card ${isEffectivelyDisabled ? 'book-card-disabled' : ''}`}
        onClick={() => openBook(skill)}
      >
        <div className="book-spine"></div>
        <div className="book-cover">
          <div className="book-title-row">
            {SKILL_ICONS[skill.slug] && (
              <img src={SKILL_ICONS[skill.slug]} alt="" className="book-skill-icon" />
            )}
            <h3 className="book-title">{skill.name}</h3>
          </div>
          <p className="book-desc">{skill.description}</p>
          <div className="book-badges">
            <span
              className={`book-status-dot ${skill.is_active && skill.is_configured !== false ? 'book-status-dot-active' : 'book-status-dot-inactive'}`}
              title={hasRequiredConfig && !skill.is_configured ? '未配置参数' : skill.is_active ? '已启用' : '已停用'}
            />
            <span className="book-badge">{skill.tools?.length || 0} 个工具</span>
            {(skill.config_schema?.properties || (skill.slug && knownConfigSchemas[skill.slug])) && skill.is_configured !== false && (
              <span className="book-badge book-badge-config" title="可配置参数">⚙</span>
            )}
          </div>
        </div>
      </div>
    );
  };

  const renderSkillListItem = (skill) => {
    const hasRequiredConfig = (skill.config_schema?.required?.length || 0) > 0;
    const isEffectivelyDisabled = !skill.is_active || (hasRequiredConfig && !skill.is_configured);
    return (
      <div
        key={skill.id}
        className={`skill-list-item ${isEffectivelyDisabled ? 'skill-list-item-disabled' : ''}`}
        onClick={() => openBook(skill)}
      >
        <div className="skill-list-item-icon">
          {SKILL_ICONS[skill.slug] ? (
            <img src={SKILL_ICONS[skill.slug]} alt="" />
          ) : (
            <span className="skill-list-item-icon-placeholder">?</span>
          )}
        </div>
        <div className="skill-list-item-main">
          <div className="skill-list-item-title-row">
            <h3 className="skill-list-item-title">{skill.name}</h3>
            <span
              className={`skill-list-item-dot ${skill.is_active && skill.is_configured !== false ? 'skill-list-item-dot-active' : 'skill-list-item-dot-inactive'}`}
              title={hasRequiredConfig && !skill.is_configured ? '未配置参数' : skill.is_active ? '已启用' : '已停用'}
            />
          </div>
          <p className="skill-list-item-desc">{skill.description}</p>
          <div className="skill-list-item-badges">
            <span className="skill-list-item-badge">{skill.tools?.length || 0} 个工具</span>
            {(skill.config_schema?.properties || (skill.slug && knownConfigSchemas[skill.slug])) && skill.is_configured !== false && (
              <span className="skill-list-item-badge skill-list-item-badge-config" title="可配置参数">⚙</span>
            )}
          </div>
        </div>
        <div className="skill-list-item-actions" onClick={(e) => e.stopPropagation()}>
          <Tooltip title={skill.is_configured === false ? '需要配置参数才能启用该技能' : undefined}>
            <span>
              <Switch
                size="small"
                checked={skill.is_configured !== false ? skill.is_active : false}
                disabled={skill.is_configured === false}
                onChange={(checked) => handleSkillToggle(skill, checked)}
              />
            </span>
          </Tooltip>
        </div>
      </div>
    );
  };

  return (
    <div className="skill-manager-container">
      <div className="skill-manager-header">
        <div className="skill-manager-header-row">
          <div>
            <h1 className="skill-manager-title">技能管理</h1>
            <p className="skill-manager-subtitle">点击技能卡片，先看目录再查看各工具详情</p>
          </div>
          <div className="skill-manager-layout-toggle">
            <Tooltip title="卡片布局">
              <Button
                type={layoutMode === 'grid' ? 'primary' : 'default'}
                icon={<AppstoreOutlined />}
                onClick={() => setLayoutMode('grid')}
                size="middle"
              />
            </Tooltip>
            <Tooltip title="列表布局">
              <Button
                type={layoutMode === 'list' ? 'primary' : 'default'}
                icon={<UnorderedListOutlined />}
                onClick={() => setLayoutMode('list')}
                size="middle"
              />
            </Tooltip>
          </div>
        </div>
      </div>

      <div className={layoutMode === 'list' ? 'skill-list' : 'bookshelf'}>
        {skills.map((skill) =>
          layoutMode === 'list' ? renderSkillListItem(skill) : renderSkillCard(skill)
        )}
      </div>

      <Modal
        open={bookModalOpen}
        onCancel={closeBook}
        footer={null}
        width={docPanelOpen ? 1000 : 680}
        centered
        closable={false}
        className={`skill-book-modal ${docPanelOpen ? 'skill-book-modal-with-doc' : ''}`}
        styles={{ body: { padding: 0 } }}
      >
        <div className={`skill-book-modal-body ${docPanelOpen ? 'with-doc' : ''}`}>
        <div className="book-modal-inner">
          <div className="book-modal-header">
            <div className="book-modal-title-row">
              <h2 className="book-modal-title">{selectedSkill?.name}</h2>
              <span className="book-modal-header-label">启用</span>
              <Tooltip title={selectedSkill?.is_configured === false ? '需要配置参数才能启用该技能' : undefined}>
                <span>
                  <Switch
                    size="small"
                    checked={selectedSkill?.is_configured !== false ? selectedSkill?.is_active : false}
                    disabled={selectedSkill?.is_configured === false}
                    onChange={(checked) => handleSkillToggle(selectedSkill, checked)}
                  />
                </span>
              </Tooltip>
            </div>
            <div className="book-modal-header-actions">
              {SKILL_DOC_PATHS[selectedSkill?.slug] && (
                <Button
                  type={docPanelOpen ? 'primary' : 'default'}
                  icon={<FileTextOutlined />}
                  onClick={() => (docPanelOpen ? setDocPanelOpen(false) : openDocPanel(selectedSkill.slug))}
                  size="small"
                >
                  查看文档
                </Button>
              )}
              {hasConfigSchema && (
                <Button
                  type={showConfigPanel ? 'primary' : 'default'}
                  icon={<SettingOutlined />}
                  onClick={() => setShowConfigPanel((v) => !v)}
                  size="small"
                >
                  配置
                </Button>
              )}
              <Button
                type="text"
                icon={<CloseOutlined />}
                onClick={closeBook}
                className="book-modal-close"
              />
            </div>
          </div>

          {showConfigPanel && hasConfigSchema && (
            <div className="skill-config-panel">
              <h4 className="skill-config-title">技能参数配置</h4>
              <div className="skill-config-form-scroll">
                <div className="skill-config-form">
                  {Object.entries(configSchema.properties).map(([key, schema]) => (
                    <div key={key} className="skill-config-field">
                      <label>
                        {key}
                        {configSchema.required?.includes(key) && <span className="required">*</span>}
                        {schema.description && (
                          <Tooltip title={schema.description} placement="top">
                            <QuestionCircleOutlined className="skill-config-help-icon" />
                          </Tooltip>
                        )}
                      </label>
                      {schema.format === 'textarea' ? (
                        <Input.TextArea
                          placeholder={schema.description || key}
                          value={configForm[key] ?? ''}
                          onChange={(e) => updateConfigField(key, e.target.value)}
                          rows={6}
                          style={{ fontFamily: 'monospace' }}
                        />
                      ) : (
                        <Input
                          type={key.toLowerCase().includes('key') || key.toLowerCase().includes('password') ? 'password' : 'text'}
                          placeholder={schema.description || key}
                          value={configForm[key] ?? ''}
                          onChange={(e) => updateConfigField(key, e.target.value)}
                        />
                      )}
                    </div>
                  ))}
                </div>
              </div>
              <div className="skill-config-footer">
                <Button type="primary" onClick={handleSaveConfig} loading={configSaving}>
                  保存配置
                </Button>
              </div>
            </div>
          )}

          <div className="book-pages-container">
            <div className="book-page-paper" ref={contentScrollRef}>
              {isDirectoryPage ? (
                <>
                  <div className="book-page-number">目录</div>
                  <div className="book-page-content">
                    <p className="book-page-tool-desc">
                      共 {totalTools} 个工具，点击可查看详情
                    </p>
                    {totalTools > 0 ? (
                      <ul className="book-tool-directory">
                        {selectedSkill.tools.map((tool, idx) => (
                          <li
                            key={tool.id || tool.name}
                            className={`book-tool-directory-item ${!tool.is_active ? 'book-tool-directory-item-disabled' : ''}`}
                            onClick={() => goToToolPage(idx)}
                          >
                            <span className="book-tool-directory-num">{idx + 1}</span>
                            <div className="book-tool-directory-text">
                              <span className="book-tool-directory-name">{tool.name}</span>
                              {tool.description && (
                                <span className="book-tool-directory-desc">{tool.description}</span>
                              )}
                            </div>
                            <Switch
                              size="small"
                              checked={tool.is_active}
                              onChange={(checked, e) => handleToolToggle(tool, checked, e)}
                              onClick={(e) => e.stopPropagation()}
                              title={tool.is_active ? '启用' : '停用'}
                            />
                            <RightOutlined className="book-tool-directory-arrow" />
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <div className="book-page-empty">
                        <p>该技能暂无工具</p>
                      </div>
                    )}
                  </div>
                </>
              ) : currentTool ? (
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
              {currentPage === 0 ? '目录' : `${currentPage + 1}/${totalPages}`}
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
        {docPanelOpen && (
          <div className="skill-doc-section">
            <div className="skill-doc-header">
              <span>使用文档</span>
              <Button type="text" size="small" onClick={() => setDocPanelOpen(false)}>
                关闭
              </Button>
            </div>
            <div className="skill-doc-content">
              {docLoading ? (
                <div className="skill-doc-loading">加载中...</div>
              ) : (
                <MarkdownRenderer content={docContent} />
              )}
            </div>
          </div>
        )}
        </div>
      </Modal>
    </div>
  );
};

export default SkillManager;
