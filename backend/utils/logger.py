import logging
import os
from datetime import datetime

# 确保日志目录存在
log_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'logs')
os.makedirs(log_dir, exist_ok=True)

# 创建logger实例
logger = logging.getLogger('nas_ai')
logger.setLevel(logging.DEBUG)

# 创建formatter
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')

# 创建文件handler（每天一个日志文件）
log_filename = os.path.join(log_dir, f'nas_ai_{datetime.now().strftime("%Y-%m-%d")}.log')
file_handler = logging.FileHandler(log_filename, encoding='utf-8')
file_handler.setLevel(logging.DEBUG)
file_handler.setFormatter(formatter)

# 创建console handler
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO)
console_handler.setFormatter(formatter)

# 添加handler到logger
logger.addHandler(file_handler)
logger.addHandler(console_handler)

# 导出常用的日志方法
info = logger.info
debug = logger.debug
warning = logger.warning
error = logger.error
critical = logger.critical