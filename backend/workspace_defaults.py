"""
workspace 默认文件内容
首次运行时若 workspace 下文件不存在，则创建
默认内容从 backend/defaults/ 目录下的 soul.md、rules.md、MEMORY.md 读取，便于编辑
"""

import os

# 默认模板文件所在目录（与 workspace_defaults.py 同级的 defaults/）
_DEFAULTS_DIR = os.path.join(os.path.dirname(__file__), 'defaults')


def _read_default_file(filename: str) -> str:
    """从 defaults 目录读取默认文件内容，若文件不存在则返回空字符串"""
    path = os.path.join(_DEFAULTS_DIR, filename)
    if os.path.exists(path):
        with open(path, 'r', encoding='utf-8') as f:
            return f.read()
    return ''


def get_default_soul() -> str:
    """获取默认 soul.md 内容"""
    content = _read_default_file('soul.md')
    if content:
        return content
    # 兜底：文件缺失时返回最小可用内容
    return '# NAS AI - 你是谁\n\n_请编辑 backend/defaults/soul.md 设置默认身份。_\n'


def get_default_rules() -> str:
    """获取默认 rules.md 内容"""
    content = _read_default_file('rules.md')
    if content:
        return content
    # 兜底：文件缺失时返回最小可用内容
    return '# AI 沟通规则\n\n_请编辑 backend/defaults/rules.md 设置默认规则。_\n'


def get_default_memory() -> str:
    """获取默认 MEMORY.md 内容，若 defaults 中不存在则返回空字符串"""
    return _read_default_file('MEMORY.md')


def init_workspace_if_needed(workspace_dir: str) -> None:
    """
    若 workspace 下 soul.md、rules.md 或 MEMORY.md 不存在，则创建默认文件
    """
    os.makedirs(workspace_dir, exist_ok=True)
    soul_path = os.path.join(workspace_dir, 'soul.md')
    rules_path = os.path.join(workspace_dir, 'rules.md')
    memory_path = os.path.join(workspace_dir, 'MEMORY.md')
    if not os.path.exists(soul_path):
        with open(soul_path, 'w', encoding='utf-8') as f:
            f.write(get_default_soul())
    if not os.path.exists(rules_path):
        with open(rules_path, 'w', encoding='utf-8') as f:
            f.write(get_default_rules())
    if not os.path.exists(memory_path):
        content = get_default_memory()
        if content:
            with open(memory_path, 'w', encoding='utf-8') as f:
                f.write(content)


def reset_soul_and_rules(workspace_dir: str) -> None:
    """
    将 workspace 下的 soul.md、rules.md 重置为 defaults 中的默认内容
    会覆盖现有文件
    """
    os.makedirs(workspace_dir, exist_ok=True)
    soul_path = os.path.join(workspace_dir, 'soul.md')
    rules_path = os.path.join(workspace_dir, 'rules.md')
    with open(soul_path, 'w', encoding='utf-8') as f:
        f.write(get_default_soul())
    with open(rules_path, 'w', encoding='utf-8') as f:
        f.write(get_default_rules())
