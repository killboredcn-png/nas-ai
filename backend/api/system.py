"""
系统资源监控 API
"""
from flask import Blueprint, jsonify
from utils.decorators import login_required

system_bp = Blueprint('system', __name__, url_prefix='/api/system')


@system_bp.route('/stats', methods=['GET'])
@login_required
def get_stats():
    """
    获取系统资源占用情况（内存、CPU）
    Returns:
        系统内存、CPU 及当前进程占用
    """
    try:
        import psutil
    except ImportError:
        return jsonify({
            'error': 'psutil 未安装，请运行 pip install psutil'
        }), 500

    try:
        # 系统内存
        mem = psutil.virtual_memory()
        mem_info = {
            'total': mem.total,
            'used': mem.used,
            'available': mem.available,
            'percent': mem.percent,
        }

        # 系统 CPU
        cpu_percent = psutil.cpu_percent(interval=0.5)

        # 当前进程（本项目）占用
        process = psutil.Process()
        proc_mem = process.memory_info()
        proc_cpu = process.cpu_percent(interval=0.3)

        return jsonify({
            'memory': {
                'total': mem_info['total'],
                'used': mem_info['used'],
                'available': mem_info['available'],
                'percent': round(mem_info['percent'], 1),
            },
            'cpu': {
                'system_percent': round(cpu_percent, 1),
            },
            'process': {
                'memory_rss': proc_mem.rss,
                'cpu_percent': round(proc_cpu, 1),
            },
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500
