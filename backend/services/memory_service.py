"""
记忆服务模块
- 短期记忆：memory/yyyy-mm-dd.md 文件
- 长期记忆：数据库存储，按关键字和相似度加载
"""
import os
import re
from typing import List, Optional, Tuple
from datetime import datetime, timedelta

from app.models.long_term_memory import LongTermMemory
from app.models.base import db
from utils.logger import logger

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
WORKSPACE_DIR = os.path.join(PROJECT_ROOT, 'workspace')
MEMORY_DAILY_DIR = os.path.join(WORKSPACE_DIR, 'memory')

# 相似度阈值：低于此值不加入对话
SIMILARITY_THRESHOLD = 0.25
# 关键字匹配时最少匹配数（当无 RAG 时）
MIN_KEYWORD_MATCH = 1

# 简单中文停用词（用于提取关键字）
STOP_WORDS = {
    '的', '了', '在', '是', '我', '有', '和', '就', '不', '人', '都', '一', '一个',
    '上', '也', '很', '到', '说', '要', '去', '你', '会', '着', '没有', '看', '好',
    '自己', '这', '那', '什么', '怎么', '为什么', '吗', '呢', '啊', '吧', '哦',
    '请', '帮', '能', '可以', '想', '要', '给', '把', '被', '让', '对', '从',
}


def _extract_keywords(text: str, max_words: int = 10) -> List[str]:
    """从文本中提取关键字（简单分词 + 去停用词）"""
    if not text or not isinstance(text, str):
        return []
    # 移除标点，按空白和常见分隔符分割
    cleaned = re.sub(r'[^\w\u4e00-\u9fff]+', ' ', text)
    words = [w.strip() for w in cleaned.split() if len(w.strip()) >= 2]
    # 去停用词，去重，限制数量
    seen = set()
    result = []
    for w in words:
        w_lower = w.lower() if w.isascii() else w
        if w_lower not in STOP_WORDS and w_lower not in seen:
            seen.add(w_lower)
            result.append(w)
            if len(result) >= max_words:
                break
    return result


def _word_overlap_similarity(text1: str, text2: str) -> float:
    """
    简单的词重叠相似度（0~1）
    用于无 embedding 时的相似度估算
    """
    w1 = set(_extract_keywords(text1, 50))
    w2 = set(_extract_keywords(text2, 50))
    if not w1 or not w2:
        return 0.0
    intersection = len(w1 & w2)
    union = len(w1 | w2)
    return intersection / union if union > 0 else 0.0


def _keyword_match_score(keywords: List[str], memory: LongTermMemory) -> int:
    """计算记忆与关键字的匹配数"""
    if not keywords:
        return 0
    content = (memory.content or '').lower()
    mem_keywords = memory.keywords or []
    mem_keywords_lower = [str(k).lower() for k in mem_keywords]
    score = 0
    for kw in keywords:
        kw_lower = kw.lower()
        if kw_lower in content:
            score += 1
        elif any(kw_lower in mk for mk in mem_keywords_lower):
            score += 1
        elif any(kw_lower in mk or mk in kw_lower for mk in mem_keywords_lower):
            score += 1
    return score


def load_short_term_memories() -> str:
    """
    加载所有短期记忆（今天 + 昨天）
    短期记忆全部加载
    """
    try:
        if not os.path.isdir(MEMORY_DAILY_DIR):
            return ""
        from utils.datetime_utils import now_beijing
        now = now_beijing()
        today = now.strftime('%Y-%m-%d')
        yesterday = (now - timedelta(days=1)).strftime('%Y-%m-%d')
        parts = []
        for date_str in [yesterday, today]:
            path = os.path.join(MEMORY_DAILY_DIR, f'{date_str}.md')
            if os.path.exists(path):
                with open(path, 'r', encoding='utf-8') as f:
                    content = f.read().strip()
                    if content:
                        parts.append(f"### {date_str}\n{content}")
        if parts:
            return "\n\n".join(parts)
    except Exception as e:
        logger.warning(f"加载短期记忆失败：{e}")
    return ""


def load_long_term_memories_for_chat(
    user_message: str,
    max_count: int = 10,
    similarity_threshold: float = SIMILARITY_THRESHOLD,
) -> str:
    """
    根据用户消息，按关键字和相似度加载相关长期记忆
    必须满足：关键字匹配 >= 1 或 相似度 >= threshold
    否则不加入对话
    """
    if not user_message or not user_message.strip():
        return ""

    keywords = _extract_keywords(user_message, 15)
    # 获取所有长期记忆（按时间倒序，限制数量以控制性能）
    all_memories = LongTermMemory.query.order_by(
        LongTermMemory.created_at.desc()
    ).limit(100).all()

    if not all_memories:
        return ""

    selected = []
    for mem in all_memories:
        kw_score = _keyword_match_score(keywords, mem)
        similarity = _word_overlap_similarity(user_message, mem.content or "")

        # 必须：关键字匹配 >= 1 或 相似度 >= 阈值
        if kw_score >= MIN_KEYWORD_MATCH or similarity >= similarity_threshold:
            selected.append((mem, kw_score, similarity))

    # 按匹配度排序：优先关键字匹配多的，其次相似度高的
    selected.sort(key=lambda x: (x[1], x[2]), reverse=True)
    # 取前 max_count 条
    memories = [m[0] for m in selected[:max_count]]

    if not memories:
        return ""

    return _memories_to_markdown(memories)


def get_recent_long_term_memories(limit: int = 10) -> List[dict]:
    """获取最近几条长期记忆（用于前端展示）"""
    memories = LongTermMemory.query.order_by(
        LongTermMemory.created_at.desc()
    ).limit(limit).all()
    return [m.to_dict() for m in memories]


def _memories_to_markdown(memories: List[LongTermMemory]) -> str:
    """
    将记忆片段组合成 markdown 文档
    按 title 分组，同 title 的多个片段合并展示
    """
    if not memories:
        return ""
    # 按 title 分组（title 可重复，同 title 的连续输出）
    groups = []
    current_title = None
    current_parts = []
    for m in memories:
        t = m.title or "未分类"
        if t != current_title:
            if current_parts:
                groups.append((current_title, "\n\n".join(current_parts)))
            current_title = t
            current_parts = [m.content or ""]
        else:
            current_parts.append(m.content or "")
    if current_parts:
        groups.append((current_title, "\n\n".join(current_parts)))
    parts = []
    for title, content in groups:
        parts.append(f"## {title}\n\n{content.strip()}")
    return "\n\n".join(parts)


def get_long_term_memories_as_markdown(limit: int = 10) -> str:
    """获取最近几条长期记忆，组合成 markdown 文档返回"""
    memories = LongTermMemory.query.order_by(
        LongTermMemory.created_at.desc()
    ).limit(limit).all()
    return _memories_to_markdown(memories)


def search_long_term_memories_as_markdown(
    keyword: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    limit: int = 50,
) -> str:
    """
    根据查询条件搜索长期记忆，组合成 markdown 文档返回
    """
    q = LongTermMemory.query
    if start_date:
        try:
            dt = datetime.strptime(start_date, '%Y-%m-%d')
            q = q.filter(LongTermMemory.created_at >= dt)
        except ValueError:
            pass
    if end_date:
        try:
            dt = datetime.strptime(end_date, '%Y-%m-%d')
            dt = dt.replace(hour=23, minute=59, second=59, microsecond=999999)
            q = q.filter(LongTermMemory.created_at <= dt)
        except ValueError:
            pass
    memories = q.order_by(LongTermMemory.created_at.desc()).limit(limit * 2).all()
    if keyword and keyword.strip():
        kw = keyword.strip().lower()
        keywords = _extract_keywords(keyword, 20)
        filtered = []
        for m in memories:
            content_lower = (m.content or '').lower()
            kw_in_content = kw in content_lower or any(k.lower() in content_lower for k in keywords)
            mem_kw = m.keywords or []
            kw_in_mem = any(kw in str(k).lower() or str(k).lower() in kw for k in mem_kw)
            similarity = _word_overlap_similarity(keyword, m.content or "")
            if kw_in_content or kw_in_mem or similarity >= SIMILARITY_THRESHOLD:
                filtered.append(m)
        memories = filtered[:limit]
    else:
        memories = memories[:limit]
    return _memories_to_markdown(memories)


def search_long_term_memories(
    keyword: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    limit: int = 50,
) -> List[dict]:
    """
    搜索长期记忆
    满足其一即展示：关键字匹配 或 RAG 相似度
    支持按时间范围搜索
    """
    q = LongTermMemory.query
    if start_date:
        try:
            dt = datetime.strptime(start_date, '%Y-%m-%d')
            q = q.filter(LongTermMemory.created_at >= dt)
        except ValueError:
            pass
    if end_date:
        try:
            dt = datetime.strptime(end_date, '%Y-%m-%d')
            dt = dt.replace(hour=23, minute=59, second=59, microsecond=999999)
            q = q.filter(LongTermMemory.created_at <= dt)
        except ValueError:
            pass
    memories = q.order_by(LongTermMemory.created_at.desc()).limit(limit * 2).all()

    if keyword and keyword.strip():
        kw = keyword.strip().lower()
        keywords = _extract_keywords(keyword, 20)
        filtered = []
        for m in memories:
            content_lower = (m.content or '').lower()
            kw_in_content = kw in content_lower or any(
                k.lower() in content_lower for k in keywords
            )
            mem_kw = m.keywords or []
            kw_in_mem = any(kw in str(k).lower() or str(k).lower() in kw for k in mem_kw)
            similarity = _word_overlap_similarity(keyword, m.content or "")
            if kw_in_content or kw_in_mem or similarity >= SIMILARITY_THRESHOLD:
                filtered.append(m)
        memories = filtered[:limit]
    else:
        memories = memories[:limit]

    return [m.to_dict() for m in memories]


def add_long_term_memory(
    content: str,
    keywords: Optional[List[str]] = None,
    title: Optional[str] = None,
) -> dict:
    """新增长期记忆"""
    title_str = (title or '').strip()
    if not title_str:
        return {'success': False, 'error': '分类标题不能为空'}
    content = (content or '').strip()
    if not content:
        return {'success': False, 'error': '记忆内容不能为空'}
    kw = keywords if keywords is not None else _extract_keywords(content, 10)
    mem = LongTermMemory(title=title_str, content=content, keywords=kw)
    db.session.add(mem)
    db.session.commit()
    return {'success': True, 'memory': mem.to_dict()}


def update_long_term_memory(
    memory_id: int,
    content: Optional[str] = None,
    title: Optional[str] = None,
    keywords: Optional[List[str]] = None,
) -> dict:
    """更新长期记忆，可部分更新。至少需提供 content、title、keywords 之一"""
    mem = LongTermMemory.query.get(memory_id)
    if not mem:
        return {'success': False, 'error': '记忆不存在'}
    if content is None and title is None and keywords is None:
        return {'success': False, 'error': '至少需提供 content、title、keywords 之一进行更新'}
    if content is not None:
        content = (content or '').strip()
        if not content:
            return {'success': False, 'error': '记忆内容不能为空'}
        mem.content = content
    if title is not None:
        mem.title = (title or '').strip() or None
    if keywords is not None:
        mem.keywords = keywords if keywords else _extract_keywords(mem.content or '', 10)
    db.session.commit()
    return {'success': True, 'memory': mem.to_dict(), 'action': 'update'}


def delete_long_term_memory(memory_id: int) -> dict:
    """删除长期记忆"""
    mem = LongTermMemory.query.get(memory_id)
    if not mem:
        return {'success': False, 'error': '记忆不存在'}
    db.session.delete(mem)
    db.session.commit()
    return {'success': True, 'message': '已删除'}


def get_long_term_memory(memory_id: int) -> Optional[dict]:
    """获取单条长期记忆"""
    mem = LongTermMemory.query.get(memory_id)
    return mem.to_dict() if mem else None


def get_all_titles() -> List[dict]:
    """
    查询所有标题（去重），返回标题及其对应记忆数量
    用于快速浏览记忆分类
    """
    from sqlalchemy import func
    rows = db.session.query(
        LongTermMemory.title,
        func.count(LongTermMemory.id).label('count')
    ).group_by(LongTermMemory.title).order_by(func.count(LongTermMemory.id).desc()).all()
    return [
        {'title': (r.title or '未分类').strip() or '未分类', 'count': r.count}
        for r in rows
    ]


def init_long_term_memory_from_defaults() -> int:
    """
    项目初始化时，将 backend/defaults/MEMORY.md 中的内容解析并写入长期记忆数据库
    ## 为分类标题（可被多个片段共用），### 开始一个记忆片段
    仅当长期记忆表为空时执行，避免重复导入
    Returns:
        导入的记忆条数，0 表示未执行或表非空
    """
    try:
        if LongTermMemory.query.count() > 0:
            return 0
        backend_dir = os.path.dirname(os.path.dirname(__file__))
        defaults_path = os.path.join(backend_dir, 'defaults', 'MEMORY.md')
        if not os.path.isfile(defaults_path):
            return 0
        with open(defaults_path, 'r', encoding='utf-8') as f:
            content = f.read()
        if not content.strip():
            return 0
        lines = content.split('\n')
        current_title = None
        current_block = []
        count = 0
        for line in lines:
            stripped = line.strip()
            if stripped.startswith('# 长期记忆') or stripped == '---':
                continue
            if stripped.startswith('## '):
                if current_block and current_title:
                    body = '\n'.join(current_block).strip()
                    if len(body) >= 3:
                        kw = _extract_keywords(current_title + ' ' + body, 10)
                        if current_title:
                            kw.insert(0, current_title)
                        mem = LongTermMemory(title=current_title, content=body, keywords=kw[:10])
                        db.session.add(mem)
                        count += 1
                current_title = stripped[3:].strip()
                current_block = []
            elif stripped.startswith('### '):
                if current_block and current_title:
                    body = '\n'.join(current_block).strip()
                    if len(body) >= 3:
                        kw = _extract_keywords(current_title + ' ' + body, 10)
                        if current_title:
                            kw.insert(0, current_title)
                        mem = LongTermMemory(title=current_title, content=body, keywords=kw[:10])
                        db.session.add(mem)
                        count += 1
                current_block = [line]
            elif current_block is not None:
                if stripped.startswith('_') and ('更新' in stripped or '持续' in stripped):
                    continue
                current_block.append(line)
        if current_block and current_title:
            body = '\n'.join(current_block).strip()
            if len(body) >= 3:
                kw = _extract_keywords(current_title + ' ' + body, 10)
                if current_title:
                    kw.insert(0, current_title)
                mem = LongTermMemory(title=current_title, content=body, keywords=kw[:10])
                db.session.add(mem)
                count += 1
        if count > 0:
            db.session.commit()
            logger.info(f"已从 defaults/MEMORY.md 导入 {count} 条长期记忆")
        return count
    except Exception as e:
        logger.warning(f"从 defaults/MEMORY.md 导入长期记忆失败：{e}")
        try:
            db.session.rollback()
        except Exception:
            pass
        return 0
