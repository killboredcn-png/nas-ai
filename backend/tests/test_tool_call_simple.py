"""
测试 AI 工具调用的流式输出行为（简化版）

使用实际的模型配置进行测试
"""

import json
import requests
from typing import Dict, Any, List
from datetime import datetime
import sys
import os

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 初始化 Flask app 和数据库
from app import create_app
from app.models.base import db
from app.models.ai_model import AIModel
from app.tools.system_tools import get_all_tools

app = create_app()

def test_with_real_model(include_soul_memory: bool = False):
    """使用真实模型配置测试"""
    
    with app.app_context():
        # 获取第一个可用的模型
        model = AIModel.query.first()
        
        if not model:
            print("❌ 没有找到可用的模型，请先在系统中添加模型")
            return
        
        print("=" * 80)
        print(f"测试开始时间：{datetime.now().isoformat()}")
        print(f"模型 ID: {model.id}")
        print(f"模型名称：{model.name}")
        print(f"API Base: {model.api_base}")
        print(f"API Key: {'*' * 20}{model.api_key[-4:] if len(model.api_key) > 4 else model.api_key}")
        print("=" * 80)
        
        # 构建工具 schema
        tools_dict = get_all_tools()
        tools = []
        for tool_name, tool_info in tools_dict.items():
            tool = {
                "type": "function",
                "function": {
                    "name": tool_info.get('name', ''),
                    "description": tool_info.get('description', ''),
                    "parameters": tool_info.get('parameters', {
                        "type": "object",
                        "properties": {},
                        "required": []
                    })
                }
            }
            tools.append(tool)
        
        print(f"\n可用工具数量：{len(tools)}")
        print("工具列表:", [t['function']['name'] for t in tools])
        
        # 读取 soul.md 内容
        soul_memory = ""
        if include_soul_memory:
            try:
                with open('/Volumes/PortableSSD/vscode_project/nas_ai/backend/ai_memories/soul.md', 'r', encoding='utf-8') as f:
                    soul_memory = f.read()
                print(f"\n✅ 已加载 soul.md 内容")
                print(f"soul.md 内容预览：{soul_memory[:200]}...")
            except Exception as e:
                print(f"\n❌ 读取 soul.md 失败：{e}")
                include_soul_memory = False
        
        # 测试消息
        test_messages = [
            "请执行命令 'echo hello world' 并告诉我结果",
            "现在几点了？",
            "查看当前目录",
        ]
        
        for i, message in enumerate(test_messages, 1):
            print(f"\n\n{'='*80}")
            print(f"测试 {i}: {message}")
            print(f"{'='*80}\n")
            
            # 构建 system prompt
            system_content = "你是一个智能助手。当用户需要执行系统命令或查询时间时，请使用提供的工具。"
            
            if include_soul_memory and soul_memory:
                system_content = f"# AI 灵魂记忆\n\n{soul_memory}\n\n{system_content}"
            
            messages = [
                {
                    "role": "system",
                    "content": system_content
                },
                {
                    "role": "user",
                    "content": message
                }
            ]
            
            payload = {
                "model": model.name,
                "messages": messages,
                "max_tokens": 4096,
                "temperature": 0.7,
                "stream": True,
                "stream_options": {"include_usage": False}
            }
            
            # 添加工具
            if tools:
                payload["tools"] = tools
                payload["tool_choice"] = "auto"
            
            headers = {
                'Content-Type': 'application/json',
                'Authorization': f'Bearer {model.api_key}'
            }
            
            api_base = model.api_base or 'https://api.openai.com/v1'
            
            print("【流式响应详情】\n")
            
            try:
                response = requests.post(
                    f'{api_base}/chat/completions',
                    headers=headers,
                    json=payload,
                    timeout=120,
                    stream=True
                )
                
                if response.status_code != 200:
                    print(f"❌ 请求失败：{response.status_code}")
                    print(f"响应内容：{response.text}")
                    continue
                
                # 解析流式响应
                full_response = ""
                tool_calls = []
                chunk_count = 0
                has_tool_calls = False
                
                for line in response.iter_lines():
                    if line:
                        line = line.decode('utf-8')
                        
                        if not line.startswith('data: '):
                            continue
                        
                        data_str = line[6:]
                        
                        if data_str.strip() == '[DONE]':
                            print("\n[DONE] 响应结束")
                            break
                        
                        try:
                            chunk = json.loads(data_str)
                            
                            if 'usage' in chunk and chunk['usage']:
                                continue
                            
                            choices = chunk.get('choices', [])
                            if not choices:
                                continue
                            
                            delta = choices[0].get('delta', {})
                            chunk_count += 1
                            
                            # 打印关键信息
                            print(f"Chunk #{chunk_count}:")
                            
                            # 检测工具调用
                            if 'tool_calls' in delta and delta['tool_calls']:
                                has_tool_calls = True
                                print(f"  ⚡ 检测到 tool_calls!")
                                
                                for tc in delta['tool_calls']:
                                    index = tc.get('index')
                                    if index is not None:
                                        if len(tool_calls) <= index:
                                            tool_calls.append({
                                                'id': '',
                                                'type': 'function',
                                                'function': {
                                                    'name': '',
                                                    'arguments': ''
                                                }
                                            })
                                        
                                        if 'id' in tc and tc['id']:
                                            tool_calls[index]['id'] = tc['id']
                                        if 'type' in tc and tc['type']:
                                            tool_calls[index]['type'] = tc['type']
                                        if 'function' in tc:
                                            if 'name' in tc['function'] and tc['function']['name']:
                                                tool_calls[index]['function']['name'] = tc['function']['name']
                                            if 'arguments' in tc['function'] and tc['function']['arguments']:
                                                tool_calls[index]['function']['arguments'] += tc['function']['arguments']
                                
                                print(f"  当前 tool_calls: {json.dumps(tool_calls, ensure_ascii=False)[:200]}...")
                            
                            # 检测文本内容
                            content = delta.get('content', '')
                            if content:
                                full_response += content
                                print(f"  📝 content: '{content}'")
                            else:
                                print(f"  📝 content: None")
                            
                        except json.JSONDecodeError as e:
                            print(f"  ❌ JSON 解析失败：{e}")
                            continue
                        except Exception as e:
                            print(f"  ❌ 处理失败：{e}")
                            continue
                
                # 打印总结
                print(f"\n{'='*80}")
                print("【测试总结】")
                print(f"{'='*80}")
                print(f"总 chunk 数：{chunk_count}")
                print(f"是否检测到 tool_calls: {has_tool_calls}")
                print(f"tool_calls 数量：{len(tool_calls)}")
                print(f"完整 content: '{full_response[:200]}...' if len(full_response) > 200 else full_response")
                
                if tool_calls:
                    print(f"\n【工具调用详情】")
                    for i, tc in enumerate(tool_calls, 1):
                        print(f"\n工具 #{i}:")
                        print(f"  ID: {tc['id']}")
                        print(f"  名称：{tc['function']['name']}")
                        print(f"  参数：{tc['function']['arguments'][:200]}...")
                        
                        try:
                            args = json.loads(tc['function']['arguments'])
                            print(f"  解析后的参数：{json.dumps(args, indent=2, ensure_ascii=False)}")
                        except:
                            print(f"  参数解析失败")
                
            except Exception as e:
                print(f"❌ 测试失败：{e}")
                import traceback
                traceback.print_exc()


if __name__ == "__main__":
    print("\n" + "🚀" * 40)
    print("AI 工具调用流式输出测试（真实模型）")
    print("🚀" * 40 + "\n")
    
    # 测试 1：不传入 soul.md
    print("\n\n" + "📌" * 40)
    print("第一轮测试：不传入 soul.md")
    print("📌" * 40 + "\n")
    test_with_real_model(include_soul_memory=False)
    
    import time
    time.sleep(2)
    
    # 测试 2：传入 soul.md
    print("\n\n" + "📌" * 40)
    print("第二轮测试：传入 soul.md（包含工具调用前告知的规则）")
    print("📌" * 40 + "\n")
    test_with_real_model(include_soul_memory=True)
    
    print("\n" + "=" * 80)
    print("测试完成")
    print("=" * 80)
