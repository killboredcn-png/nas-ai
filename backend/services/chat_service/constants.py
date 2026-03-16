"""聊天服务常量"""
import os

# chat_service 在 services/chat_service/ 下，需四级 dirname 到项目根
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
WORKSPACE_DIR = os.path.join(PROJECT_ROOT, 'workspace')
SOUL_MEMORY_PATH = os.path.join(WORKSPACE_DIR, 'soul.md')
RULES_MEMORY_PATH = os.path.join(WORKSPACE_DIR, 'rules.md')
# 短期记忆目录（长期记忆已迁移至数据库）
MEMORY_DAILY_DIR = os.path.join(WORKSPACE_DIR, 'memory')

SESSION_TITLE_MSG_THRESHOLD = 5
SESSION_TITLE_MAX_LEN = 10
