import os
from .base import ToolRegistry


@ToolRegistry.register(
    name='list_directory',
    description='列举指定目录下的文件和文件夹',
    parameters={
        'type': 'object',
        'properties': {
            'path': {
                'type': 'string',
                'description': '要列举的目录路径'
            },
            'include_hidden': {
                'type': 'boolean',
                'description': '是否包含隐藏文件（以.开头的文件）',
                'default': False
            }
        },
        'required': ['path']
    }
)
def list_directory(path: str, include_hidden: bool = False) -> dict:
    """
    列举指定目录下的文件和文件夹
    
    Args:
        path: 要列举的目录路径
        include_hidden: 是否包含隐藏文件，默认 False
        
    Returns:
        包含文件和文件夹列表的字典
    """
    # 检查必需参数
    if not path:
        return {'error': '缺少必需参数：path。请提供要列举的目录的完整路径'}
    
    if not os.path.exists(path):
        return {'error': f'路径不存在：{path}'}
    
    if not os.path.isdir(path):
        return {'error': f'路径不是目录：{path}'}
    
    try:
        items = os.listdir(path)
    except PermissionError:
        return {'error': f'没有权限访问目录：{path}'}
    
    # 过滤隐藏文件
    if not include_hidden:
        items = [item for item in items if not item.startswith('.')]
    
    files = []
    directories = []
    
    for item in items:
        item_path = os.path.join(path, item)
        if os.path.isfile(item_path):
            files.append({
                'name': item,
                'size': os.path.getsize(item_path),
                'is_hidden': item.startswith('.')
            })
        elif os.path.isdir(item_path):
            directories.append({
                'name': item,
                'is_hidden': item.startswith('.')
            })
    
    return {
        'path': path,
        'directories': directories,
        'files': files,
        'total_count': len(items)
    }
