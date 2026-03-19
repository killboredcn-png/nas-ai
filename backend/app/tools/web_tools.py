"""
网络技能下的工具
网页抓取：传入 url 地址，抓取网页内容，解析清洗，并提取主要内容并返回
"""
import re
import random
from app.tools.base import ToolRegistry


# 多个 User-Agent 池，随机选择避免被识别
USER_AGENTS = [
    # Chrome on macOS
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
    # Chrome on Windows
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
    # Firefox on macOS
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:122.0) Gecko/20100101 Firefox/122.0',
    # Firefox on Windows
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:122.0) Gecko/20100101 Firefox/122.0',
    # Safari on macOS
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2.1 Safari/605.1.15',
    # Edge on Windows
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36 Edg/122.0.0.0',
]


def _get_headers(url: str) -> dict:
    """
    生成完整的浏览器请求头，模拟真实浏览器
    """
    parsed_url = re.match(r'(https?://)([^/]+)', url)
    host = parsed_url.group(2) if parsed_url else ''

    return {
        'User-Agent': random.choice(USER_AGENTS),
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6',
        'Accept-Encoding': 'gzip, deflate, br',
        'Cache-Control': 'max-age=0',
        'Connection': 'keep-alive',
        'Host': host,
        'Sec-Ch-Ua': '"Chromium";v="122", "Not(A:Brand";v="24", "Google Chrome";v="122"',
        'Sec-Ch-Ua-Mobile': '?0',
        'Sec-Ch-Ua-Platform': '"macOS"',
        'Sec-Fetch-Dest': 'document',
        'Sec-Fetch-Mode': 'navigate',
        'Sec-Fetch-Site': 'none',
        'Sec-Fetch-User': '?1',
        'Upgrade-Insecure-Requests': '1',
    }


def _fetch_url(url: str, timeout: int = 30) -> tuple:
    """
    抓取网页内容
    返回 (success, result) 元组
    """
    import requests
    from requests.exceptions import RequestException

    # 验证 URL 格式
    if not url:
        return False, 'URL 不能为空'

    # 规范化 URL
    url = url.strip()
    if not url.startswith(('http://', 'https://')):
        url = 'https://' + url

    # 处理 URL 中的 hash（某些网站会检查）
    # 对于 DNSChecker 这类网站，hash 不会影响服务端响应

    # 创建 Session 以保持 cookies
    session = requests.Session()
    headers = _get_headers(url)

    try:
        response = session.get(
            url,
            headers=headers,
            timeout=timeout,
            allow_redirects=True,
        )
        response.raise_for_status()

        # 检测编码
        if response.encoding is None or response.encoding.lower() == 'iso-8859-1':
            # 尝试从内容中检测编码
            content_type = response.headers.get('Content-Type', '')
            charset_match = re.search(r'charset=([^\s;]+)', content_type, re.I)
            if charset_match:
                response.encoding = charset_match.group(1)
            else:
                # 尝试从 HTML meta 标签中检测编码
                content = response.content
                meta_charset = re.search(rb'<meta[^>]+charset=["\']?([^"\'\s>]+)', content, re.I)
                if meta_charset:
                    response.encoding = meta_charset.group(1).decode('utf-8', errors='ignore')
                else:
                    # 默认使用 UTF-8
                    response.encoding = 'utf-8'

        html_content = response.text
        final_url = response.url

        return True, {
            'html': html_content,
            'url': final_url,
            'status_code': response.status_code,
        }

    except RequestException as e:
        error_msg = str(e)
        # 如果是 403，尝试使用 curl_cffi 绕过反爬虫
        if '403' in error_msg:
            # 尝试使用 curl_cffi（模拟浏览器 TLS 指纹）
            cffi_result = _fetch_with_curl_cffi(url, timeout)
            if cffi_result[0]:
                return cffi_result
            return False, f'请求被拒绝(403)：网站可能有高级反爬虫保护（如 Cloudflare）。URL: {url}'
        elif '404' in error_msg:
            return False, f'页面不存在(404)：{url}'
        elif 'timeout' in error_msg.lower():
            return False, f'请求超时：{url}'
        elif 'connection' in error_msg.lower():
            return False, f'连接失败：无法访问 {url}'
        return False, f'请求失败: {error_msg}'
    except Exception as e:
        return False, f'抓取失败: {str(e)}'


def _fetch_with_curl_cffi(url: str, timeout: int = 30) -> tuple:
    """
    使用 curl_cffi 抓取网页（模拟浏览器 TLS 指纹，绕过部分反爬虫）
    仅在普通请求失败时作为备用方案
    """
    try:
        from curl_cffi import requests as cffi_requests

        # 使用 Chrome 浏览器指纹
        response = cffi_requests.get(
            url,
            impersonate='chrome',
            timeout=timeout,
            allow_redirects=True,
        )

        if response.status_code == 200:
            return True, {
                'html': response.text,
                'url': str(response.url),
                'status_code': response.status_code,
            }
        else:
            return False, f'curl_cffi 请求失败，状态码: {response.status_code}'

    except ImportError:
        return False, 'curl_cffi 未安装'
    except Exception as e:
        return False, f'curl_cffi 请求失败: {str(e)}'


def _extract_content(html: str, url: str = '') -> tuple:
    """
    从 HTML 中提取主要内容
    使用 trafilatura 库提取正文
    返回 (success, result) 元组
    """
    try:
        import trafilatura

        # 使用 trafilatura 提取主要内容
        # include_comments=False 排除注释
        # include_tables=True 包含表格
        # no_fallback=False 使用备用提取方法
        extracted = trafilatura.extract(
            html,
            include_comments=False,
            include_tables=True,
            no_fallback=False,
            output_format='txt',
            url=url,
        )

        if not extracted or not extracted.strip():
            # 如果 trafilatura 无法提取，尝试简单提取
            return _simple_extract(html)

        # 清理多余空白
        content = extracted.strip()
        # 移除过多的空行
        content = re.sub(r'\n{3,}', '\n\n', content)

        return True, {
            'content': content,
            'method': 'trafilatura',
        }

    except ImportError:
        # trafilatura 未安装，使用简单提取
        return _simple_extract(html)
    except Exception as e:
        return False, f'内容提取失败: {str(e)}'


def _simple_extract(html: str) -> tuple:
    """
    简单的 HTML 内容提取
    当 trafilatura 不可用时使用
    """
    from html.parser import HTMLParser

    class TextExtractor(HTMLParser):
        def __init__(self):
            super().__init__()
            self.text_parts = []
            self.skip_tags = {'script', 'style', 'head', 'meta', 'link', 'noscript'}
            self.current_tag = None

        def handle_starttag(self, tag, attrs):
            self.current_tag = tag.lower()

        def handle_endtag(self, tag):
            if tag.lower() in ('p', 'div', 'br', 'li', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6'):
                self.text_parts.append('\n')
            self.current_tag = None

        def handle_data(self, data):
            if self.current_tag not in self.skip_tags:
                text = data.strip()
                if text:
                    self.text_parts.append(text)

    try:
        extractor = TextExtractor()
        extractor.feed(html)
        content = ' '.join(extractor.text_parts)
        # 清理多余空白
        content = re.sub(r'\s+', ' ', content)
        content = re.sub(r'\n\s*\n', '\n\n', content)

        return True, {
            'content': content.strip(),
            'method': 'simple',
        }
    except Exception as e:
        return False, f'简单提取失败: {str(e)}'


def _web_fetch_result_to_string(result, success):
    """前端展示用：仅显示标题、URL 和内容长度，AI 仍会收到完整内容"""
    if not success or result is None:
        return result if isinstance(result, str) else str(result)
    if isinstance(result, str):
        return result
    title = result.get('title', '无标题')
    url = result.get('url', '')
    content_length = result.get('content_length', 0)
    # 显示标题、URL 和内容长度
    return f'标题: {title}\nURL: {url}\n内容长度: {content_length} 字符'


@ToolRegistry.register(
    name='web_fetch',
    description='抓取网页内容并提取主要正文。传入 URL 地址，返回清洗后的主要内容。支持自动识别编码、跟随重定向、提取正文内容。',
    result_to_string=_web_fetch_result_to_string,
    parameters={
        'type': 'object',
        'properties': {
            'url': {
                'type': 'string',
                'description': '要抓取的网页 URL 地址，如 https://example.com/article'
            },
            'timeout': {
                'type': 'integer',
                'description': '请求超时时间（秒），默认 30',
                'default': 30
            }
        },
        'required': ['url']
    },
)
def web_fetch(url: str, timeout: int = 30) -> tuple:
    """
    抓取网页内容并提取主要正文

    Args:
        url: 网页 URL 地址
        timeout: 请求超时时间（秒）

    Returns:
        (success, result) 元组
        success=True 时，result 包含 content（正文内容）、title（标题）、url（最终 URL）
        success=False 时，result 为错误信息字符串
    """
    # 验证 URL
    if not url or not url.strip():
        return False, 'URL 不能为空'

    url = url.strip()

    # 抓取网页
    fetch_success, fetch_result = _fetch_url(url, timeout)
    if not fetch_success:
        return False, fetch_result

    html = fetch_result['html']
    final_url = fetch_result['url']

    # 提取标题
    title = ''
    title_match = re.search(r'<title[^>]*>([^<]+)</title>', html, re.I | re.S)
    if title_match:
        title = title_match.group(1).strip()

    # 提取主要内容
    extract_success, extract_result = _extract_content(html, final_url)
    if not extract_success:
        return False, extract_result

    content = extract_result.get('content', '')
    method = extract_result.get('method', 'unknown')

    # 计算内容长度
    content_length = len(content)

    return True, {
        'title': title,
        'content': content,
        'url': final_url,
        'content_length': content_length,
        'extract_method': method,
    }


def _web_request_result_to_string(result, success):
    """前端展示用：仅显示状态码和响应大小"""
    if not success or result is None:
        return result if isinstance(result, str) else str(result)
    if isinstance(result, str):
        return result
    status_code = result.get('status_code', 'N/A')
    url = result.get('url', '')
    response_size = result.get('response_size', 0)
    return f'URL: {url}\n状态码: {status_code}\n响应大小: {response_size} 字节'


@ToolRegistry.register(
    name='web_request',
    description='发送 HTTP 请求获取接口数据。支持 GET/POST 方法，可自定义请求头、查询参数、请求体。适用于调用 REST API、获取 JSON 数据等场景。',
    result_to_string=_web_request_result_to_string,
    parameters={
        'type': 'object',
        'properties': {
            'url': {
                'type': 'string',
                'description': '请求的 URL 地址'
            },
            'method': {
                'type': 'string',
                'description': '请求方法：GET 或 POST，默认 GET',
                'enum': ['GET', 'POST'],
                'default': 'GET'
            },
            'headers': {
                'type': 'object',
                'description': '自定义请求头，如 {"Authorization": "Bearer xxx", "Content-Type": "application/json"}'
            },
            'params': {
                'type': 'object',
                'description': 'GET 请求的查询参数，如 {"page": 1, "limit": 10}'
            },
            'body': {
                'type': 'object',
                'description': 'POST 请求的请求体（JSON 格式）'
            },
            'timeout': {
                'type': 'integer',
                'description': '请求超时时间（秒），默认 30',
                'default': 30
            }
        },
        'required': ['url']
    },
)
def web_request(url: str, method: str = 'GET', headers: dict = None,
                params: dict = None, body: dict = None, timeout: int = 30) -> tuple:
    """
    发送 HTTP 请求获取接口数据

    Args:
        url: 请求的 URL 地址
        method: 请求方法 GET 或 POST
        headers: 自定义请求头
        params: GET 查询参数
        body: POST 请求体
        timeout: 超时时间

    Returns:
        (success, result) 元组
    """
    import requests
    import json
    from requests.exceptions import RequestException

    # 验证 URL
    if not url or not url.strip():
        return False, 'URL 不能为空'

    url = url.strip()
    if not url.startswith(('http://', 'https://')):
        url = 'https://' + url

    # 规范化请求方法
    method = (method or 'GET').upper()

    # 合并请求头
    request_headers = {
        'User-Agent': random.choice(USER_AGENTS),
        'Accept': 'application/json, text/plain, */*',
        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
    }
    if headers and isinstance(headers, dict):
        request_headers.update(headers)

    try:
        session = requests.Session()

        if method == 'GET':
            response = session.get(
                url,
                headers=request_headers,
                params=params,
                timeout=timeout,
                allow_redirects=True,
            )
        else:  # POST
            # 如果有 body 且 Content-Type 未设置，默认为 JSON
            if body and 'Content-Type' not in request_headers:
                request_headers['Content-Type'] = 'application/json'

            response = session.post(
                url,
                headers=request_headers,
                params=params,
                json=body if body else None,
                timeout=timeout,
                allow_redirects=True,
            )

        # 获取响应内容
        response_text = response.text
        response_size = len(response.content)

        # 尝试解析 JSON
        response_data = None
        content_type = response.headers.get('Content-Type', '')
        if 'application/json' in content_type:
            try:
                response_data = response.json()
            except json.JSONDecodeError:
                pass

        return True, {
            'url': str(response.url),
            'status_code': response.status_code,
            'headers': dict(response.headers),
            'response_size': response_size,
            'response_text': response_text,
            'response_json': response_data,
        }

    except RequestException as e:
        error_msg = str(e)
        if 'timeout' in error_msg.lower():
            return False, f'请求超时：{url}'
        elif 'connection' in error_msg.lower():
            return False, f'连接失败：无法访问 {url}'
        return False, f'请求失败: {error_msg}'
    except Exception as e:
        return False, f'请求失败: {str(e)}'