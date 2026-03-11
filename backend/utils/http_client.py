"""
HTTP 客户端工具
提供带重试的请求方法，应对 DNS 解析失败、连接超时等瞬时错误
"""
import time
import requests

from .logger import logger

# 显式捕获 DNS 解析错误（urllib3 2.x+）
try:
    from urllib3.exceptions import NameResolutionError as _NameResolutionError
    _RETRY_EXCEPTIONS = (
        requests.exceptions.ConnectionError,
        requests.exceptions.Timeout,
        OSError,
        _NameResolutionError,
    )
except ImportError:
    _RETRY_EXCEPTIONS = (
        requests.exceptions.ConnectionError,
        requests.exceptions.Timeout,
        OSError,
    )


def post_with_retry(url: str, max_retries: int = 3, backoff_base: float = 1.0, **kwargs):
    """
    带重试的 HTTP POST 请求。
    对 ConnectionError（含 DNS 解析失败）、Timeout 等瞬时错误自动重试。

    Args:
        url: 请求 URL
        max_retries: 最大重试次数（不含首次请求）
        backoff_base: 退避基数（秒），每次重试等待 backoff_base * 2^attempt
        **kwargs: 传递给 requests.post 的其他参数

    Returns:
        requests.Response

    Raises:
        最后一次尝试的异常
    """
    last_error = None
    for attempt in range(max_retries + 1):
        try:
            return requests.post(url, **kwargs)
        except _RETRY_EXCEPTIONS as e:
            last_error = e
            if attempt < max_retries:
                wait = backoff_base * (2**attempt)
                logger.warning(
                    f"API 请求失败 (尝试 {attempt + 1}/{max_retries + 1})，"
                    f"{wait:.1f}s 后重试: {type(e).__name__}: {e}"
                )
                time.sleep(wait)
            else:
                raise
    if last_error:
        raise last_error
