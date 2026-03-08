import os
from datetime import datetime
from .base import ToolRegistry


@ToolRegistry.register(
    name='list_directory',
    description='列举指定目录下的文件和子目录，返回名称、类型（文件/目录）、大小等信息',
    parameters={
        'type': 'object',
        'properties': {
            'path': {
                'type': 'string',
                'description': '要列举的目录的完整路径，例如：/home/user/documents 或 /tmp'
            },
            'include_hidden': {
                'type': 'boolean',
                'description': '是否显示隐藏文件（以.开头的文件），默认为 false',
                'default': False
            }
        },
        'required': ['path']
    }
)
def list_directory(path: str, include_hidden: bool = False) -> dict:
    """
    列举目录内容
    
    Args:
        path: 目录路径
        show_hidden: 是否显示隐藏文件
        
    Returns:
        包含文件和目录列表的字典
    """
    # # 安全检查：限制访问范围
    # allowed_prefixes = ['/volume1', '/volume2', '/share', '/tmp', '/home', '/Volumes/PortableSSD']
    # is_allowed = any(path.startswith(prefix) for prefix in allowed_prefixes)
    # is_allowed = True
    # if not is_allowed and not path.startswith('/'):
    #     # 相对路径，基于当前工作目录
    #     path = os.path.abspath(path)
    #     is_allowed = any(path.startswith(prefix) for prefix in allowed_prefixes)

    # if not is_allowed:
    #     return {
    #         'error': f'不允许访问该路径：{path}',
    #         'allowed_prefixes': allowed_prefixes
    #     }

    if not os.path.exists(path):
        return {'error': f'目录不存在：{path}'}

    if not os.path.isdir(path):
        return {'error': f'不是目录：{path}'}

    try:
        items = []
        for entry in os.scandir(path):
            # 跳过隐藏文件
            if not include_hidden and entry.name.startswith('.'):
                continue

            try:
                stat = entry.stat()
                item = {
                    'name': entry.name,
                    'path': entry.path,
                    'is_file': entry.is_file(),
                    'is_dir': entry.is_dir(),
                    'size': stat.st_size if entry.is_file() else None,
                    'modified_time': datetime.fromtimestamp(stat.st_mtime).isoformat(),
                    'is_hidden': entry.name.startswith('.')
                }
                items.append(item)
            except (PermissionError, OSError) as e:
                items.append({
                    'name': entry.name,
                    'path': entry.path,
                    'error': str(e)
                })

        # 排序：目录在前，文件在后
        items.sort(key=lambda x: (not x.get('is_dir', False), x['name'].lower()))

        return {
            'path': path,
            'total': len(items),
            'items': items
        }
    except PermissionError as e:
        return {'error': f'没有权限访问该目录：{str(e)}'}
    except OSError as e:
        return {'error': f'访问目录失败：{str(e)}'}
