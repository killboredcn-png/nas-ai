"""简单聊天（非流式，无记忆无工具）"""
import requests

from utils.logger import logger
from utils.http_client import post_with_retry

from .context import get_current_time_str


def chat_simple(model_id: int, message: str) -> dict:
    """简单聊天函数"""
    try:
        from app.models.ai_model import AIModel
        model = AIModel.query.get(model_id)
        if not model:
            return {'success': False, 'error': '模型不存在'}

        messages = [
            {'role': 'system', 'content': f"You are a helpful assistant. 【当前时间】{get_current_time_str()} 北京时间。当用户询问时间时，必须直接使用此时间回答，切勿使用训练数据或其他推测。"},
            {'role': 'user', 'content': message}
        ]

        api_base = model.api_base
        headers = {
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {model.api_key}'
        }
        payload = {
            'model': model.name,
            'messages': messages,
            'max_tokens': 2048,
            'temperature': 0.7,
            'stream': False
        }

        logger.info(f"简单聊天请求 - 模型：{model.name}")

        response = post_with_retry(
            f'{api_base}/chat/completions',
            headers=headers,
            json=payload,
            timeout=60
        )

        if response.status_code == 200:
            result = response.json()
            ai_response = result['choices'][0]['message']['content']
            return {'success': True, 'response': ai_response}
        else:
            try:
                error_data = response.json()
                error_msg = error_data.get('error', {}).get('message', '未知错误')
            except Exception:
                error_msg = f'HTTP {response.status_code}'
            return {'success': False, 'error': error_msg}

    except requests.exceptions.Timeout:
        return {'success': False, 'error': '请求超时，请重试'}
    except requests.exceptions.RequestException as e:
        return {'success': False, 'error': f'请求失败：{str(e)}'}
    except Exception as e:
        logger.error(f"简单聊天发生异常 - 错误：{str(e)}", exc_info=True)
        return {'success': False, 'error': f'处理失败：{str(e)}'}
