"""
日期时间工具模块
统一使用北京时间（Asia/Shanghai）存储和比较
"""
from datetime import datetime, timedelta
from typing import Optional

try:
    import pytz
    BEIJING_TZ = pytz.timezone('Asia/Shanghai')
    HAS_PYTZ = True
except ImportError:
    BEIJING_TZ = None
    HAS_PYTZ = False

# 网络时间 API，用于在服务器时间错误时仍能获取正确北京时间（传给 AI 用）
_BEIJING_TIME_API_URLS = [
    'https://worldtimeapi.org/api/timezone/Asia/Shanghai',
    'https://timeapi.io/api/Time/current/zone?timeZone=Asia/Shanghai',
]


def _fetch_beijing_time_from_network() -> Optional[datetime]:
    """从网络 API 获取北京时间，不依赖服务器系统时钟。失败返回 None"""
    try:
        import requests
        for url in _BEIJING_TIME_API_URLS:
            try:
                r = requests.get(url, timeout=3)
                if r.status_code != 200:
                    continue
                data = r.json()
                # worldtimeapi: {"datetime":"2026-03-17T19:30:48.123456+08:00",...}
                # timeapi.io: {"dateTime":"2026-03-17T19:32:17.9785116",...} 已是北京时间
                dt_str = data.get('datetime') or data.get('dateTime')
                if not dt_str:
                    continue
                s = str(dt_str).strip().split('+')[0].split('Z')[0].strip()
                # 取前19位解析 YYYY-MM-DD HH:MM:SS 或 YYYY-MM-DDTHH:MM:SS
                s = s.replace('T', ' ')[:19]
                dt = datetime.strptime(s, '%Y-%m-%d %H:%M:%S')
                return dt
            except Exception:
                continue
    except Exception:
        pass
    return None


def now_beijing_for_display() -> datetime:
    """
    获取当前北京时间，优先从网络 API 获取，确保即使服务器时间错误也能得到正确时间。
    用于传给 AI 的「当前时间」展示。网络失败时回退到本地时间。
    """
    dt = _fetch_beijing_time_from_network()
    if dt is not None:
        return dt
    return now_beijing()


def now_beijing() -> datetime:
    """获取当前北京时间（naive，无时区信息，用于数据库存储）"""
    if HAS_PYTZ:
        return datetime.now(BEIJING_TZ).replace(tzinfo=None)
    # 无 pytz 时使用 UTC+8 偏移
    return datetime.utcnow() + timedelta(hours=8)


def utc_to_beijing(dt: Optional[datetime]) -> Optional[datetime]:
    """将 UTC 时间转为北京时间（naive）"""
    if dt is None:
        return None
    if HAS_PYTZ:
        if dt.tzinfo is None:
            dt = pytz.UTC.localize(dt)
        return dt.astimezone(BEIJING_TZ).replace(tzinfo=None)
    if dt.tzinfo:
        dt = dt.replace(tzinfo=None) - timedelta(hours=8)
    return dt + timedelta(hours=8)


def is_same_day(dt1: Optional[datetime], dt2: Optional[datetime]) -> bool:
    """判断两个时间是否同一天（按北京时间）"""
    if dt1 is None or dt2 is None:
        return False
    d1 = utc_to_beijing(dt1) if dt1.tzinfo else dt1
    d2 = utc_to_beijing(dt2) if dt2.tzinfo else dt2
    return d1.date() == d2.date()


def hours_between(dt1: Optional[datetime], dt2: Optional[datetime]) -> float:
    """计算两个时间之间的小时差（绝对值）"""
    if dt1 is None or dt2 is None:
        return float('inf')
    d1 = utc_to_beijing(dt1) if dt1.tzinfo else dt1
    d2 = utc_to_beijing(dt2) if dt2.tzinfo else dt2
    delta = abs((d2 - d1).total_seconds())
    return delta / 3600.0
