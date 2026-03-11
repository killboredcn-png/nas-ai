import os
from datetime import datetime
from .base import ToolRegistry


def _list_dir_result_to_string(result, success):
    if not success or result is None:
        return result.get('error', '列举失败') if isinstance(result, dict) else str(result)
    err = result.get('error')
    if err:
        return err
    total = result.get('total', 0)
    path = result.get('path', '')
    items = result.get('items', [])
    dirs = sum(1 for x in items if x.get('is_dir'))
    files = total - dirs
    lines = [f'目录 {path}：共 {total} 项（{dirs} 个文件夹，{files} 个文件）']
    for i, x in enumerate(items[:15]):
        name = x.get('name', '?')
        size = x.get('size')
        typ = '📁' if x.get('is_dir') else '📄'
        sz = f' ({size} B)' if size is not None and not x.get('is_dir') else ''
        lines.append(f'  {typ} {name}{sz}')
    if len(items) > 15:
        lines.append(f'  ... 还有 {len(items) - 15} 项')
    return '\n'.join(lines)


@ToolRegistry.register(
    name='list_directory',
    description='列举指定目录下的文件和子目录，返回名称、类型（文件/目录）、大小等信息',
    result_to_string=_list_dir_result_to_string,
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


def _read_file_result_to_string(result, success):
    if not success or result is None:
        return result.get('error', '读取失败') if isinstance(result, dict) else str(result)
    err = result.get('error')
    if err:
        return err
    content = result.get('content', '')
    path = result.get('path', '')
    if len(content) > 500:
        return f'文件 {path} 内容（前500字符）：\n{content[:500]}...'
    return f'文件 {path} 内容：\n{content}'


@ToolRegistry.register(
    name='read_file',
    description='读取指定文件的文本内容',
    result_to_string=_read_file_result_to_string,
    parameters={
        'type': 'object',
        'properties': {
            'path': {
                'type': 'string',
                'description': '要读取的文件的完整路径'
            },
            'encoding': {
                'type': 'string',
                'description': '文件编码，默认为 utf-8',
                'default': 'utf-8'
            }
        },
        'required': ['path']
    }
)
def read_file(path: str, encoding: str = 'utf-8') -> dict:
    """读取文件内容"""
    if not os.path.exists(path):
        return {'error': f'文件不存在：{path}'}
    if not os.path.isfile(path):
        return {'error': f'不是文件：{path}'}
    try:
        with open(path, 'r', encoding=encoding) as f:
            content = f.read()
        return {'path': path, 'content': content}
    except UnicodeDecodeError as e:
        return {'error': f'解码失败（尝试指定 encoding）：{str(e)}'}
    except PermissionError as e:
        return {'error': f'没有权限读取：{str(e)}'}
    except OSError as e:
        return {'error': f'读取失败：{str(e)}'}


def _write_file_result_to_string(result, success):
    if not success or result is None:
        return result.get('error', '写入失败') if isinstance(result, dict) else str(result)
    err = result.get('error')
    if err:
        return err
    return f"已写入文件：{result.get('path', '')}"


@ToolRegistry.register(
    name='write_file',
    description='向指定文件写入内容，若文件存在则覆盖',
    result_to_string=_write_file_result_to_string,
    parameters={
        'type': 'object',
        'properties': {
            'path': {
                'type': 'string',
                'description': '要写入的文件的完整路径'
            },
            'content': {
                'type': 'string',
                'description': '要写入的文本内容'
            },
            'encoding': {
                'type': 'string',
                'description': '文件编码，默认为 utf-8',
                'default': 'utf-8'
            }
        },
        'required': ['path', 'content']
    }
)
def write_file(path: str, content: str, encoding: str = 'utf-8') -> dict:
    """写入文件内容"""
    try:
        dir_path = os.path.dirname(path)
        if dir_path and not os.path.exists(dir_path):
            os.makedirs(dir_path, exist_ok=True)
        with open(path, 'w', encoding=encoding) as f:
            f.write(content)
        return {'path': path, 'success': True}
    except PermissionError as e:
        return {'error': f'没有权限写入：{str(e)}'}
    except OSError as e:
        return {'error': f'写入失败：{str(e)}'}


def _move_file_result_to_string(result, success):
    if not success or result is None:
        return result.get('error', '移动失败') if isinstance(result, dict) else str(result)
    err = result.get('error')
    if err:
        return err
    done = result.get('done', [])
    if len(done) == 1:
        return f"已移动：{done[0].get('source', '')} -> {done[0].get('destination', '')}"
    if len(done) > 1:
        return f"已批量移动 {len(done)} 个文件/目录"
    return f"已移动：{result.get('source', '')} -> {result.get('destination', '')}"


@ToolRegistry.register(
    name='move_file',
    description='移动或重命名文件/目录。支持批量：传入 operations 数组；或单次：传入 source 和 destination',
    result_to_string=_move_file_result_to_string,
    parameters={
        'type': 'object',
        'properties': {
            'source': {
                'type': 'string',
                'description': '单次移动时的源路径'
            },
            'destination': {
                'type': 'string',
                'description': '单次移动时的目标路径'
            },
            'operations': {
                'type': 'array',
                'description': '批量移动：每项为 {source, destination}',
                'items': {
                    'type': 'object',
                    'properties': {
                        'source': {'type': 'string'},
                        'destination': {'type': 'string'}
                    },
                    'required': ['source', 'destination']
                }
            }
        }
    }
)
def move_file(source: str = None, destination: str = None, operations: list = None) -> dict:
    """移动或重命名文件/目录，支持批量"""
    import shutil

    if operations:
        done, failed = [], []
        for op in operations:
            if not isinstance(op, dict):
                failed.append({'source': '?', 'error': '无效参数'})
                continue
            src = op.get('source') or op.get('source_path')
            dst = op.get('destination') or op.get('dest')
            if not src or not dst:
                failed.append({'source': str(op), 'error': '缺少 source 或 destination'})
                continue
            if not os.path.exists(src):
                failed.append({'source': src, 'error': f'源不存在：{src}'})
                continue
            try:
                shutil.move(src, dst)
                done.append({'source': src, 'destination': dst})
            except PermissionError as e:
                failed.append({'source': src, 'error': f'没有权限：{str(e)}'})
            except OSError as e:
                failed.append({'source': src, 'error': f'移动失败：{str(e)}'})
        if failed and not done:
            return {'error': failed[0].get('error', '移动失败'), 'done': done, 'failed': failed}
        return {'done': done, 'failed': failed if failed else None}

    if not source or not destination:
        return {'error': '请提供 source 和 destination，或 operations 数组'}
    if not os.path.exists(source):
        return {'error': f'源不存在：{source}'}
    try:
        shutil.move(source, destination)
        return {'source': source, 'destination': destination, 'success': True}
    except PermissionError as e:
        return {'error': f'没有权限：{str(e)}'}
    except OSError as e:
        return {'error': f'移动失败：{str(e)}'}


def _create_file_result_to_string(result, success):
    if not success or result is None:
        return result.get('error', '创建失败') if isinstance(result, dict) else str(result)
    err = result.get('error')
    if err:
        return err
    typ = '目录' if result.get('is_directory') else '文件'
    return f"已创建{typ}：{result.get('path', '')}"


@ToolRegistry.register(
    name='create_file',
    description='创建新文件或空目录',
    result_to_string=_create_file_result_to_string,
    parameters={
        'type': 'object',
        'properties': {
            'path': {
                'type': 'string',
                'description': '要创建的文件或目录的完整路径'
            },
            'is_directory': {
                'type': 'boolean',
                'description': '是否创建目录',
                'default': False
            }
        },
        'required': ['path']
    }
)
def create_file(path: str, is_directory: bool = False) -> dict:
    """创建新文件或空目录"""
    if os.path.exists(path):
        return {'error': f'路径已存在：{path}'}
    try:
        if is_directory:
            os.makedirs(path, exist_ok=True)
        else:
            dir_path = os.path.dirname(path)
            if dir_path and not os.path.exists(dir_path):
                os.makedirs(dir_path, exist_ok=True)
            open(path, 'a').close()
        return {'path': path, 'is_directory': is_directory, 'success': True}
    except PermissionError as e:
        return {'error': f'没有权限创建：{str(e)}'}
    except OSError as e:
        return {'error': f'创建失败：{str(e)}'}
