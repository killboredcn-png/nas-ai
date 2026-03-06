"""
测试优化后的工具调用行为
验证 content 和 tool_calls 同时存在时的正确处理
"""

import json
import requests
import sys
import os
from typing import Dict, Any, List

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app
from app.models.base import db
from app.models.ai_model import AIModel
from app.tools.system_tools import get_all_tools
from services.chat_service import chat_stream_advanced

app = create_app()


def test_optimized_tool_call():
    """测试优化后的工具调用流"""
    
    with app.app_context():
        # 获取模型
        model = AIModel.query.first()
        if not model:
            print("❌ 没有找到可用的模型")
            return
        
        print("=" * 80)
        print("优化后的工具调用测试")
        print("=" * 80)
        print(f"模型：{model.name}")
        print(f"测试消息：请执行命令 'echo hello' 并告诉我结果")
        print("=" * 80)
        
        # 读取 soul.md
        try:
            with open('/Volumes/PortableSSD/vscode_project/nas_ai/backend/ai_memories/soul.md', 'r', encoding='utf-8') as f:
                soul_memory = f.read()
            print("\n✅ 已加载 soul.md")
        except:
            soul_memory = ""
            print("\n❌ 未加载 soul.md")
        
        # 使用 chat_stream_advanced 函数测试
        events = []
        
        for event in chat_stream_advanced(
            model_id=model.id,
            message="请执行命令 'echo hello' 并告诉我结果",
            chat_mode='chat',
            session_id=None,
            enable_tools=True,
            enable_memory=True
        ):
            events.append(event)
            
            event_type = event.get('type', 'unknown')
            
            if event_type == 'chunk':
                content = event.get('content', '')
                print(f"📝 Chunk: {repr(content)}")
            
            elif event_type == 'tool_call':
                tool_name = event.get('tool_name', '')
                print(f"🔧 工具调用：{tool_name}")
            
            elif event_type == 'tool_result':
                tool_name = event.get('tool_name', '')
                success = event.get('success', False)
                print(f"✅ 工具结果：{tool_name}, 成功：{success}")
            
            elif event_type == 'complete':
                content = event.get('content', '')
                print(f"\n【完整响应】")
                print(f"内容长度：{len(content)}")
                print(f"内容预览：{content[:200]}...")
            
            elif event_type == 'error':
                error = event.get('error', '')
                print(f"❌ 错误：{error}")
        
        print("\n" + "=" * 80)
        print("事件统计")
        print("=" * 80)
        
        # 统计事件类型
        event_counts = {}
        for event in events:
            event_type = event.get('type', 'unknown')
            event_counts[event_type] = event_counts.get(event_type, 0) + 1
        
        print(f"总事件数：{len(events)}")
        for event_type, count in event_counts.items():
            print(f"  {event_type}: {count}")
        
        # 检查是否有 content 在 tool_call 之前
        first_tool_call_idx = None
        chunks_before_tool = []
        chunks_after_tool = []
        
        for i, event in enumerate(events):
            if event.get('type') == 'tool_call' and first_tool_call_idx is None:
                first_tool_call_idx = i
            elif event.get('type') == 'chunk':
                if first_tool_call_idx is None:
                    chunks_before_tool.append(event.get('content', ''))
                else:
                    chunks_after_tool.append(event.get('content', ''))
        
        print("\n【Content 分布】")
        print(f"工具调用前的 chunk 数：{len(chunks_before_tool)}")
        print(f"工具调用后的 chunk 数：{len(chunks_after_tool)}")
        
        if chunks_before_tool:
            print(f"工具调用前的内容：{''.join(chunks_before_tool)[:100]}...")
        
        if chunks_after_tool:
            print(f"工具调用后的内容：{''.join(chunks_after_tool)[:100]}...")
        
        # 验证优化效果
        print("\n【优化验证】")
        has_pre_tool_content = len(chunks_before_tool) > 0 and any(chunks_before_tool)
        has_post_tool_content = len(chunks_after_tool) > 0 and any(chunks_after_tool)
        
        if has_pre_tool_content:
            print("✅ 工具调用前有 content")
        else:
            print("❌ 工具调用前没有 content")
        
        if has_post_tool_content:
            print("✅ 工具调用后有 content")
        else:
            print("❌ 工具调用后没有 content")
        
        if has_pre_tool_content and has_post_tool_content:
            print("✅ 优化成功：content 和 tool_calls 都被正确处理")
        elif has_pre_tool_content:
            print("⚠️  只有工具调用前的 content")
        elif has_post_tool_content:
            print("⚠️  只有工具调用后的 content")
        else:
            print("❌ 优化失败：content 丢失")


if __name__ == "__main__":
    test_optimized_tool_call()
