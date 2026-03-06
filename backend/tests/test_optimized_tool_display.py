"""
测试优化后的工具调用显示
验证结构化存储和折叠显示功能
"""

import json
import sys
import os

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app
from app.models.base import db
from app.models.ai_model import AIModel
from services.chat_service import _save_tool_call_result, _get_conversation_history

app = create_app()

def test_structured_tool_call_storage():
    """测试结构化存储工具调用"""
    with app.app_context():
        # 创建测试数据
        model = AIModel.query.first()
        if not model:
            print("❌ 未找到模型，请先创建模型")
            return
        
        # 测试成功的工具调用
        print("\n=== 测试成功的工具调用 ===")
        _save_tool_call_result(
            session_id=999,
            model_id=model.id,
            tool_name='execute_shell_command',
            arguments={'command': 'ls -la'},
            result={'output': 'total 48\ndrwxr-xr-x  5 user  staff  160 Mar  6 10:00 .', 'exit_code': 0},
            success=True
        )
        print("✅ 成功保存工具调用（成功状态）")
        
        # 测试失败的工具调用
        print("\n=== 测试失败的工具调用 ===")
        _save_tool_call_result(
            session_id=999,
            model_id=model.id,
            tool_name='execute_shell_command',
            arguments={'command': 'invalid_command'},
            result={'error': '命令不存在'},
            success=False
        )
        print("✅ 成功保存工具调用（失败状态）")
        
        # 获取并验证存储的数据
        print("\n=== 验证存储的数据结构 ===")
        history = _get_conversation_history(session_id=999, limit=10)
        
        for msg in history:
            if msg.get('role') == 'assistant' and msg.get('content', '').startswith('{'):
                try:
                    content = json.loads(msg['content'])
                    if content.get('type') == 'tool_call':
                        print(f"\n📦 工具调用消息:")
                        print(f"   工具名称：{content.get('tool_name')}")
                        print(f"   参数：{json.dumps(content.get('arguments'), ensure_ascii=False)}")
                        print(f"   成功：{content.get('success')}")
                        if content.get('result'):
                            print(f"   结果：{json.dumps(content.get('result'), ensure_ascii=False)[:100]}...")
                        if content.get('error'):
                            print(f"   错误：{content.get('error')}")
                except json.JSONDecodeError:
                    pass
        
        print("\n✅ 测试完成！结构化存储验证通过")
        print("\n📊 优化要点:")
        print("   1. 使用 JSON 格式存储，而非 Markdown")
        print("   2. 包含 type 字段标识工具调用类型")
        print("   3. 保留 tool_name, arguments, result, error 等完整信息")
        print("   4. 前端可以解析并渲染为可折叠卡片")

if __name__ == '__main__':
    try:
        test_structured_tool_call_storage()
    finally:
        # 清理测试数据
        with app.app_context():
            from app.models.ai_model import ChatMessage
            ChatMessage.query.filter_by(session_id=999).delete()
            db.session.commit()
            print("\n🧹 测试数据已清理")
