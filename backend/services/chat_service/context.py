"""上下文构建相关"""
from utils.logger import logger


def get_current_time_str() -> str:
    """获取当前北京时间字符串，优先从网络 API 获取，确保即使服务器时间错误也能传正确时间给 AI"""
    from utils.datetime_utils import now_beijing_for_display
    return now_beijing_for_display().strftime('%Y-%m-%d %H:%M:%S')


def get_system_context() -> str:
    """获取系统上下文信息"""
    try:
        from app.models.system_context import SystemContext
        contexts = SystemContext.query.filter_by(is_active=True).all()
        if not contexts:
            return "## 系统上下文\n\n### 运行环境\n- 应用名称：NAS AI\n- 运行位置：NAS 设备\n- 主要功能：帮助用户管理和使用 NAS 设备"

        context_str = "## 系统上下文\n\n### 运行环境\n- 应用名称：NAS AI\n- 运行位置：NAS 设备\n- 主要功能：帮助用户管理和使用 NAS 设备\n\n### 系统配置\n"
        for ctx in contexts:
            context_str += f"- {ctx.name}：{ctx.value}\n"
        return context_str
    except Exception as e:
        logger.error(f"获取系统上下文失败：{e}")
        return "## 系统上下文\n\n### 运行环境\n- 应用名称：NAS AI\n- 运行位置：NAS 设备\n- 主要功能：帮助用户管理和使用 NAS 设备"
