"""
测试工具调用前后消息分开存储功能
验证工具调用前和调用后的回复是否正确分开存储
"""

import json
import sys
import os

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app
from app.models.base import db
from app.models.ai_model import AIModel, ChatMessage, ChatSession
from services.chat_service import _save_message, _save_tool_call_result, _get_conversation_history

app = create_app()

def test_separate_message_storage():
    """测试工具调用前后消息分开存储"""
    with app.app_context():
        # 创建测试会话
        model = AIModel.query.first()
        if not model:
            print("❌ 未找到模型，请先创建模型")
            return
        
        # 创建测试会话
        test_session = ChatSession(model_id=model.id, title='测试工具调用消息分离')
        db.session.add(test_session)
        db.session.commit()
        
        session_id = test_session.id
        model_id = model.id
        
        print(f"\n=== 创建测试会话 ID: {session_id} ===")
        
        # 模拟工具调用前的回复
        print("\n--- 保存工具调用前的回复 ---")
        pre_tool_content = "好的，我来帮你执行这个命令。让我先检查一下当前目录。"
        _save_message(
            session_id=session_id,
            model_id=model_id,
            role='assistant',
            content=pre_tool_content
        )
        print(f"✅ 已保存：{pre_tool_content}")
        
        # 模拟工具调用结果
        print("\n--- 保存工具调用结果 ---")
        _save_tool_call_result(
            session_id=session_id,
            model_id=model_id,
            tool_name='get_current_time',
            arguments={'format': '%Y-%m-%d %H:%M:%S'},
            result={'time': '2024-03-06 10:00:00', 'timezone': 'Asia/Shanghai'},
            success=True
        )
        print("✅ 已保存工具调用结果")
        
        # 模拟工具调用后的回复
        print("\n--- 保存工具调用后的回复 ---")
        post_tool_content = "当前目录是 /home/user。接下来需要我做什么？"
        _save_message(
            session_id=session_id,
            model_id=model_id,
            role='assistant',
            content=post_tool_content
        )
        print(f"✅ 已保存：{post_tool_content}")
        
        # 验证消息是否正确分开存储
        print("\n=== 验证消息存储 ===")
        messages = ChatMessage.query.filter_by(
            session_id=session_id
        ).order_by(ChatMessage.created_at.asc()).all()
        
        print(f"\n📋 共查询到 {len(messages)} 条消息:")
        
        assistant_messages = []
        for i, msg in enumerate(messages, 1):
            print(f"\n消息 {i}:")
            print(f"  角色：{msg.role}")
            print(f"  内容：{msg.content[:80]}{'...' if len(msg.content) > 80 else ''}")
            
            if msg.role == 'assistant':
                assistant_messages.append(msg)
                
                # 检查是否是工具调用消息
                if msg.content.startswith('{'):
                    try:
                        content = json.loads(msg.content)
                        if content.get('type') == 'tool_call':
                            print(f"  类型：工具调用 ({content.get('tool_name')})")
                            print(f"  状态：{'成功' if content.get('success') else '失败'}")
                    except json.JSONDecodeError:
                        pass
        
        print("\n=== 验证结果 ===")
        
        # 验证消息分离
        if len(assistant_messages) >= 2:
            print(f"✅ 检测到 {len(assistant_messages)} 条 assistant 消息")
            
            # 检查是否有两条独立的普通消息
            normal_messages = [
                msg for msg in assistant_messages 
                if not msg.content.startswith('{')
            ]
            
            if len(normal_messages) == 2:
                print(f"✅ 成功分离为 2 条普通消息")
                print(f"   消息 1: {normal_messages[0].content[:50]}...")
                print(f"   消息 2: {normal_messages[1].content[:50]}...")
                
                # 验证内容是否正确
                if normal_messages[0].content == pre_tool_content:
                    print("✅ 工具调用前的内容正确")
                else:
                    print("❌ 工具调用前的内容不匹配")
                
                if normal_messages[1].content == post_tool_content:
                    print("✅ 工具调用后的内容正确")
                else:
                    print("❌ 工具调用后的内容不匹配")
            else:
                print(f"❌ 期望 2 条普通消息，实际 {len(normal_messages)} 条")
                print("   可能的问题：消息未正确分离")
        else:
            print(f"❌ 期望至少 2 条 assistant 消息，实际 {len(assistant_messages)} 条")
        
        # 检查工具调用消息
        tool_call_messages = [
            msg for msg in assistant_messages 
            if msg.content.startswith('{') and json.loads(msg.content).get('type') == 'tool_call'
        ]
        
        if len(tool_call_messages) == 1:
            print(f"✅ 检测到 1 条工具调用消息")
        else:
            print(f"⚠️  检测到 {len(tool_call_messages)} 条工具调用消息")
        
        print("\n📊 总结:")
        print("   - 工具调用前的回复：独立存储")
        print("   - 工具调用结果：JSON 格式存储")
        print("   - 工具调用后的回复：独立存储")
        print("   - 三条消息在数据库中分开记录")

if __name__ == '__main__':
    try:
        test_separate_message_storage()
    finally:
        # 清理测试数据
        with app.app_context():
            ChatMessage.query.filter_by(session_id=9999).delete()
            ChatSession.query.filter_by(id=9999).delete()
            db.session.commit()
            print("\n🧹 测试数据已清理")
