"""
日期时间工具模块
统一使用北京时间（CST/Asia/Shanghai）存储和比较
所有保存到数据库的时间必须为 CST
"""
from datetime import datetime, timedelta
from typing import Optional

try:
    import pytz
    # CST = China Standard Time = Asia/Shanghai = UTC+8
    BEIJING_TZ = pytz.timezone('Asia/Shanghai')
    HAS_PYTZ = True
except ImportError:
    BEIJING_TZ = None
    HAS_PYTZ = False


def now_beijing() -> datetime:
    """获取当前北京时间（CST，naive，用于数据库存储和展示）"""
    if HAS_PYTZ:
        return datetime.now(BEIJING_TZ).replace(tzinfo=None)
    # 无 pytz 时：假设系统为 UTC，加 8 小时得 CST
    return datetime.utcnow() + timedelta(hours=8)


def to_cst(dt: Optional[datetime]) -> Optional[datetime]:
    """将任意时间转为 CST（naive），保存到数据库前必须使用"""
    if dt is None:
        return None
    return utc_to_beijing(dt) if dt.tzinfo else dt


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
