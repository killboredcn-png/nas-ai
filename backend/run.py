from app import create_app
import os
from utils.logger import info

# 创建Flask应用
app = create_app()

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5001))
    info(f"应用启动，监听端口: {port}")
    app.run(debug=False, host='0.0.0.0', port=port)