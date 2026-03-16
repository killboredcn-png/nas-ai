#!/usr/bin/env python3
"""
清空旧的、没有标题的长期记忆
运行：cd backend && python clear_old_memories.py
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import create_app
from app.models.long_term_memory import LongTermMemory
from app.models.base import db

app = create_app()
with app.app_context():
    # 删除 title 为空或 None 的记录
    deleted = LongTermMemory.query.filter(
        db.or_(LongTermMemory.title.is_(None), LongTermMemory.title == '')
    ).delete()
    db.session.commit()
    print(f"已删除 {deleted} 条无标题的长期记忆")
