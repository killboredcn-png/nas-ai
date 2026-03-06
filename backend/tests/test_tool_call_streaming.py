"""
测试 AI 工具调用的流式输出行为

这个测试类用于观察 AI 在调用工具时的流式返回行为：
1. content 字段在工具调用时是否有值
2. tool_calls 内容是什么时候出现的
3. 流式响应中各个事件的顺序
"""

import json
import requests
from typing import Dict, Any, List, Optional
from datetime import datetime


class AIToolCallTester:
    """AI 工具调用测试器"""
    
    def __init__(self, api_key: str, model: str, api_base: str = "https://api.openai.com/v1"):
        """
        初始化测试器
        
        Args:
            api_key: API Key
            model: 模型名称
            api_base: API 基础 URL
        """
        self.api_key = api_key
        self.model = model
        self.api_base = api_base
        self.headers = {
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {api_key}'
        }
    
    def _build_tools_schema(self) -> List[Dict[str, Any]]:
        """构建工具 schema"""
        return [
            {
                "type": "function",
                "function": {
                    "name": "execute_shell_command",
                    "description": "在本地系统执行 shell 命令，返回命令的输出结果",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "command": {
                                "type": "string",
                                "description": "要执行的 shell 命令，例如：\"ls -la\"、\"pwd\"、\"echo hello\""
                            },
                            "timeout": {
                                "type": "integer",
                                "description": "命令执行的超时时间（秒），默认为 30 秒",
                                "default": 30
                            }
                        },
                        "required": ["command"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "get_current_time",
                    "description": "获取当前北京时间（Asia/Shanghai 时区）",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "format": {
                                "type": "string",
                                "description": "时间格式，例如：%Y-%m-%d %H:%M:%S",
                                "default": "%Y-%m-%d %H:%M:%S"
                            }
                        }
                    }
                }
            }
        ]
    
    def test_streaming_tool_call(self, message: str, show_tool_schema: bool = False):
        """
        测试流式工具调用的完整过程
        
        Args:
            message: 用户消息
            show_tool_schema: 是否显示工具 schema
        """
        print("=" * 80)
        print(f"测试开始时间：{datetime.now().isoformat()}")
        print(f"模型：{self.model}")
        print(f"消息：{message}")
        print("=" * 80)
        
        if show_tool_schema:
            print("\n【工具 Schema】")
            tools = self._build_tools_schema()
            print(json.dumps(tools, indent=2, ensure_ascii=False))
        
        # 构建请求
        messages = [
            {
                "role": "system",
                "content": "你是一个智能助手。当用户需要执行系统命令或查询时间时，请使用提供的工具。"
            },
            {
                "role": "user",
                "content": message
            }
        ]
        
        payload = {
            "model": self.model,
            "messages": messages,
            "max_tokens": 4096,
            "temperature": 0.7,
            "stream": True,
            "stream_options": {"include_usage": False}
        }
        
        # 添加工具
        tools = self._build_tools_schema()
        payload["tools"] = tools
        payload["tool_choice"] = "auto"
        
        print("\n【开始流式请求】\n")
        
        # 发送请求
        response = requests.post(
            f"{self.api_base}/chat/completions",
            headers=self.headers,
            json=payload,
            timeout=120,
            stream=True
        )
        
        if response.status_code != 200:
            print(f"❌ 请求失败：{response.status_code}")
            print(f"响应内容：{response.text}")
            return
        
        # 解析流式响应
        full_response = ""
        tool_calls = []
        chunk_count = 0
        has_tool_calls = False
        
        print("【流式响应详情】\n")
        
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
                    chunk_count += 1
                    
                    # 跳过 usage 信息
                    if 'usage' in chunk and chunk['usage']:
                        continue
                    
                    choices = chunk.get('choices', [])
                    if not choices:
                        continue
                    
                    delta = choices[0].get('delta', {})
                    
                    # 打印原始 chunk 信息
                    print(f"Chunk #{chunk_count}:")
                    print(f"  原始数据：{json.dumps(delta, ensure_ascii=False)}")
                    
                    # 检测工具调用
                    if 'tool_calls' in delta and delta['tool_calls']:
                        has_tool_calls = True
                        print(f"  ⚡ 检测到 tool_calls!")
                        
                        # 流式累积 tool_calls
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
                        
                        print(f"  当前累积的 tool_calls: {json.dumps(tool_calls, ensure_ascii=False)}")
                    
                    # 检测文本内容
                    content = delta.get('content', '')
                    if content:
                        full_response += content
                        print(f"  📝 content 字段有值：'{content}'")
                        print(f"  当前累积的 content: '{full_response}'")
                    else:
                        print(f"  📝 content 字段：None")
                    
                    print()
                    
                except json.JSONDecodeError as e:
                    print(f"  ❌ JSON 解析失败：{e}")
                    continue
                except Exception as e:
                    print(f"  ❌ 处理失败：{e}")
                    continue
        
        # 打印总结
        print("\n" + "=" * 80)
        print("【测试总结】")
        print("=" * 80)
        print(f"总 chunk 数：{chunk_count}")
        print(f"是否检测到 tool_calls: {has_tool_calls}")
        print(f"tool_calls 数量：{len(tool_calls)}")
        print(f"完整 content: '{full_response}'")
        
        if tool_calls:
            print(f"\n【工具调用详情】")
            for i, tc in enumerate(tool_calls, 1):
                print(f"\n工具 #{i}:")
                print(f"  ID: {tc['id']}")
                print(f"  名称：{tc['function']['name']}")
                print(f"  参数：{tc['function']['arguments']}")
                
                # 尝试解析参数
                try:
                    args = json.loads(tc['function']['arguments'])
                    print(f"  解析后的参数：{json.dumps(args, indent=2, ensure_ascii=False)}")
                except:
                    print(f"  参数解析失败（原始字符串）: {tc['function']['arguments']}")
        
        print("\n" + "=" * 80)
        print("测试完成")
        print("=" * 80)
    
    def test_content_only(self, message: str):
        """
        测试纯文本响应（不使用工具）
        
        Args:
            message: 用户消息
        """
        print("\n" + "=" * 80)
        print("【纯文本响应测试】")
        print("=" * 80)
        print(f"消息：{message}")
        print("=" * 80)
        
        messages = [
            {
                "role": "system",
                "content": "你是一个智能助手。请直接回答用户的问题，不要使用任何工具。"
            },
            {
                "role": "user",
                "content": message
            }
        ]
        
        payload = {
            "model": self.model,
            "messages": messages,
            "max_tokens": 4096,
            "temperature": 0.7,
            "stream": True,
            "stream_options": {"include_usage": False}
        }
        
        print("\n【开始流式请求】\n")
        
        response = requests.post(
            f"{self.api_base}/chat/completions",
            headers=self.headers,
            json=payload,
            timeout=120,
            stream=True
        )
        
        if response.status_code != 200:
            print(f"❌ 请求失败：{response.status_code}")
            return
        
        full_response = ""
        chunk_count = 0
        
        for line in response.iter_lines():
            if line:
                line = line.decode('utf-8')
                
                if not line.startswith('data: '):
                    continue
                
                data_str = line[6:]
                
                if data_str.strip() == '[DONE]':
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
                    
                    content = delta.get('content', '')
                    if content:
                        full_response += content
                        print(content, end='', flush=True)
                    
                except:
                    continue
        
        print(f"\n\n总 chunk 数：{chunk_count}")
        print(f"完整响应：{full_response}")


def main():
    """主测试函数"""
    import os
    from dotenv import load_dotenv
    
    # 加载环境变量
    load_dotenv()
    
    # 从环境获取配置
    api_key = os.getenv('API_KEY', 'your-api-key')
    api_base = os.getenv('API_BASE', 'https://api.openai.com/v1')
    model = os.getenv('MODEL_NAME', 'gpt-3.5-turbo')
    
    print("\n" + "🚀" * 40)
    print("AI 工具调用流式输出测试")
    print("🚀" * 40 + "\n")
    
    # 创建测试器
    tester = AIToolCallTester(
        api_key=api_key,
        model=model,
        api_base=api_base
    )
    
    # 测试 1：触发工具调用（执行 shell 命令）
    print("\n\n" + "🔧" * 40)
    print("测试 1: 触发工具调用 - 执行 shell 命令")
    print("🔧" * 40 + "\n")
    tester.test_streaming_tool_call("请执行命令 'echo hello world' 并告诉我结果", show_tool_schema=True)
    
    # 等待一下
    import time
    time.sleep(2)
    
    # 测试 2：触发工具调用（查询时间）
    print("\n\n" + "⏰" * 40)
    print("测试 2: 触发工具调用 - 查询时间")
    print("⏰" * 40 + "\n")
    tester.test_streaming_tool_call("现在几点了？", show_tool_schema=False)
    
    # 等待一下
    time.sleep(2)
    
    # 测试 3：纯文本响应
    print("\n\n" + "💬" * 40)
    print("测试 3: 纯文本响应 - 不使用工具")
    print("💬" * 40 + "\n")
    tester.test_content_only("你好，请介绍一下你自己")
    
    # 等待一下
    time.sleep(2)
    
    # 测试 4：混合场景
    print("\n\n" + "🎯" * 40)
    print("测试 4: 混合场景 - 先说话再调用工具")
    print("🎯" * 40 + "\n")
    tester.test_streaming_tool_call("你好！能帮我查看一下当前目录下有哪些文件吗？", show_tool_schema=False)


if __name__ == "__main__":
    main()
