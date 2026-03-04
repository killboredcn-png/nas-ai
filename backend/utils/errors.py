"""
统一错误处理模块
提供 API 错误处理和异常捕获
"""
from flask import jsonify
from utils.logger import logger


class APIError(Exception):
    """API 基础异常类"""
    
    def __init__(self, message: str, status_code: int = 400):
        self.message = message
        self.status_code = status_code
        super().__init__(self.message)
    
    def to_dict(self):
        return {'error': self.message}


class NotFoundError(APIError):
    """资源未找到异常"""
    
    def __init__(self, message: str = '资源不存在'):
        super().__init__(message, status_code=404)


class UnauthorizedError(APIError):
    """未授权异常"""
    
    def __init__(self, message: str = '请先登录'):
        super().__init__(message, status_code=401)


class ValidationError(APIError):
    """数据验证异常"""
    
    def __init__(self, message: str):
        super().__init__(message, status_code=400)


def handle_api_error(error: APIError):
    """处理 API 错误"""
    logger.warning(f"API 错误：{error.message}")
    response = jsonify(error.to_dict())
    response.status_code = error.status_code
    return response


def handle_exception(error: Exception):
    """处理通用异常"""
    logger.error(f"未处理异常：{str(error)}", exc_info=True)
    return jsonify({'error': '服务器内部错误'}), 500
