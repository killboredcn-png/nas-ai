import os
from datetime import datetime
from .base import ToolRegistry


def _parse_allowed_dirs(config_str):
    """
    解析 allowed_dirs 配置，格式：每行 "路径 权限"，权限 r=只读，rw=读写
    路径可为目录或文件：目录允许其下所有子路径；文件仅允许该文件本身
    返回 [(normalized_path, 'r'|'rw'), ...]
    """
    if not config_str or not isinstance(config_str, str):
        return []
    result = []
    for line in config_str.strip().splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        idx = line.rfind(' ')
        if idx < 0:
            continue
        path_part, perm_part = line[:idx].strip(), line[idx:].strip().lower()
        if not path_part or perm_part not in ('r', 'rw'):
            continue
        try:
            abs_path = os.path.abspath(os.path.expanduser(path_part))
            result.append((abs_path, perm_part))
        except (OSError, ValueError):
            continue
    return result


def _is_path_allowed(path: str, need_write: bool, allowed_dirs: list) -> tuple:
    """
    检查路径是否在允许列表中。允许项可为目录（含子路径）或文件（仅精确匹配）
    allowed_dirs: [(abs_path, 'r'|'rw'), ...]
    返回 (allowed: bool, error_msg: str|None)
    """
    if not allowed_dirs:
        return True, None
    try:
        expanded = os.path.expanduser(path)
        if os.path.exists(expanded):
            real_path = os.path.normpath(os.path.abspath(os.path.realpath(expanded)))
        else:
            real_path = os.path.normpath(os.path.abspath(expanded))
    except (OSError, ValueError):
        return False, f'路径无效：{path}'
    required = 'rw' if need_write else 'r'
    for allowed_path, perm in allowed_dirs:
        if real_path == allowed_path or real_path.startswith(allowed_path + os.sep):
            if required == 'r' and perm in ('r', 'rw'):
                return True, None
            if required == 'rw' and perm == 'rw':
                return True, None
            return False, f'路径 {path} 权限不足（需要 {required}，当前为 {perm}）'
    return False, f'路径 {path} 不在允许的路径列表中'


def _resolve_allowed_dirs(skill_config: dict) -> tuple:
    """
    从技能配置中解析 allowed_dirs
    返回 (allowed_list, need_check)
    need_check=True 表示需要校验（配置了 allowed_dirs），此时若 list 为空则拒绝所有
    """
    if not skill_config or not isinstance(skill_config, dict):
        return [], False
    raw = skill_config.get('allowed_dirs')
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return [], False
    parsed = _parse_allowed_dirs(raw)
    return parsed, True


def _list_dir_result_to_string(result, success):
    """前端展示用：仅显示数量，AI 仍会收到完整 items"""
    if not success or result is None:
        return result.get('error', '列举失败') if isinstance(result, dict) else str(result)
    err = result.get('error')
    if err:
        return err
    total = result.get('total', 0)
    path = result.get('path', '')
    return f'目录 {path}：共 {total} 项'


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
def list_directory(path: str, include_hidden: bool = False, skill_config: dict = None) -> dict:
    """
    列举目录内容

    Args:
        path: 目录路径
        include_hidden: 是否显示隐藏文件
        skill_config: 技能配置，含 allowed_dirs 时进行路径校验

    Returns:
        包含文件和目录列表的字典
    """
    allowed, need_check = _resolve_allowed_dirs(skill_config)
    if need_check:
        if not allowed:
            return {'error': '已配置路径白名单但未解析到有效条目，请检查 allowed_dirs 格式'}
        ok, err = _is_path_allowed(path, need_write=False, allowed_dirs=allowed)
        if not ok:
            return {'error': err}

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
    """前端展示用：仅显示「读取了xxx文件」，不展示文件内容。AI 仍会收到完整 content。"""
    if not success or result is None:
        return result.get('error', '读取失败') if isinstance(result, dict) else str(result)
    err = result.get('error')
    if err:
        return err
    path = result.get('path', '')
    return f'读取了 {path} 文件'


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
def read_file(path: str, encoding: str = 'utf-8', skill_config: dict = None) -> dict:
    """读取文件内容"""
    allowed, need_check = _resolve_allowed_dirs(skill_config)
    if need_check:
        if not allowed:
            return {'error': '已配置路径白名单但未解析到有效条目，请检查 allowed_dirs 格式'}
        ok, err = _is_path_allowed(path, need_write=False, allowed_dirs=allowed)
        if not ok:
            return {'error': err}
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
    description='向指定文件写入内容。mode: overwrite=覆盖（默认），append=追加',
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
            'mode': {
                'type': 'string',
                'description': '写入模式：overwrite=覆盖已有内容，append=追加到文件末尾',
                'enum': ['overwrite', 'append'],
                'default': 'overwrite'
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
def write_file(path: str, content: str, mode: str = 'overwrite', encoding: str = 'utf-8', skill_config: dict = None) -> dict:
    """写入文件内容，支持覆盖或追加"""
    allowed, need_check = _resolve_allowed_dirs(skill_config)
    if need_check:
        if not allowed:
            return {'error': '已配置路径白名单但未解析到有效条目，请检查 allowed_dirs 格式'}
        ok, err = _is_path_allowed(path, need_write=True, allowed_dirs=allowed)
        if not ok:
            return {'error': err}
    if mode not in ('overwrite', 'append'):
        return {'error': f'无效的 mode：{mode}，应为 overwrite 或 append'}
    try:
        dir_path = os.path.dirname(path)
        if dir_path and not os.path.exists(dir_path):
            os.makedirs(dir_path, exist_ok=True)
        file_mode = 'a' if mode == 'append' else 'w'
        with open(path, file_mode, encoding=encoding) as f:
            f.write(content)
        return {'path': path, 'mode': mode, 'success': True}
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
    description='移动或重命名文件（仅支持文件，不支持目录）。支持批量：传入 operations 数组；或单次：传入 source 和 destination',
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
def move_file(source: str = None, destination: str = None, operations: list = None, skill_config: dict = None) -> dict:
    """移动或重命名文件（仅支持文件），支持批量"""
    import shutil

    allowed, need_check = _resolve_allowed_dirs(skill_config)

    def _check_move_paths(src, dst):
        if not need_check:
            return None
        if not allowed:
            return '已配置路径白名单但未解析到有效条目，请检查 allowed_dirs 格式'
        ok1, err1 = _is_path_allowed(src, need_write=True, allowed_dirs=allowed)
        if not ok1:
            return err1
        ok2, err2 = _is_path_allowed(dst, need_write=True, allowed_dirs=allowed)
        if not ok2:
            return err2
        return None

    def _do_move(src, dst):
        if os.path.isdir(src):
            return f'仅支持移动文件，不支持目录：{src}'
        path_err = _check_move_paths(src, dst)
        if path_err:
            return path_err
        try:
            shutil.move(src, dst)
            return None
        except PermissionError as e:
            return f'没有权限：{str(e)}'
        except OSError as e:
            return f'移动失败：{str(e)}'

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
            err = _do_move(src, dst)
            if err:
                failed.append({'source': src, 'error': err})
            else:
                done.append({'source': src, 'destination': dst})
        if failed and not done:
            return {'error': failed[0].get('error', '移动失败'), 'done': done, 'failed': failed}
        return {'done': done, 'failed': failed if failed else None}

    if not source or not destination:
        return {'error': '请提供 source 和 destination，或 operations 数组'}
    if not os.path.exists(source):
        return {'error': f'源不存在：{source}'}
    err = _do_move(source, destination)
    if err:
        return {'error': err}
    return {'source': source, 'destination': destination, 'success': True}


def _create_file_result_to_string(result, success):
    if not success or result is None:
        return result.get('error', '创建失败') if isinstance(result, dict) else str(result)
    err = result.get('error')
    if err:
        return err
    return f"已创建文件：{result.get('path', '')}"


@ToolRegistry.register(
    name='create_file',
    description='创建新文件（仅创建文件，不创建目录）。可选 content 参数，创建时直接写入内容',
    result_to_string=_create_file_result_to_string,
    parameters={
        'type': 'object',
        'properties': {
            'path': {
                'type': 'string',
                'description': '要创建的文件的完整路径'
            },
            'content': {
                'type': 'string',
                'description': '可选，创建时写入的文本内容。不传则创建空文件',
                'default': ''
            },
            'encoding': {
                'type': 'string',
                'description': '文件编码（仅当有 content 时生效），默认为 utf-8',
                'default': 'utf-8'
            }
        },
        'required': ['path']
    }
)
def create_file(path: str, content: str = '', encoding: str = 'utf-8', skill_config: dict = None) -> dict:
    """创建新文件，可选创建时写入内容"""
    allowed, need_check = _resolve_allowed_dirs(skill_config)
    if need_check:
        if not allowed:
            return {'error': '已配置路径白名单但未解析到有效条目，请检查 allowed_dirs 格式'}
        ok, err = _is_path_allowed(path, need_write=True, allowed_dirs=allowed)
        if not ok:
            return {'error': err}
    if os.path.exists(path):
        return {'error': f'路径已存在：{path}'}
    try:
        dir_path = os.path.dirname(path)
        if dir_path and not os.path.exists(dir_path):
            return {'error': f'父目录不存在：{dir_path}，create_file 不创建目录，请先用 create_directory 创建'}
        with open(path, 'w', encoding=encoding) as f:
            f.write(content or '')
        return {'path': path, 'success': True}
    except PermissionError as e:
        return {'error': f'没有权限创建：{str(e)}'}
    except OSError as e:
        return {'error': f'创建失败：{str(e)}'}


def _create_directory_result_to_string(result, success):
    if not success or result is None:
        return result.get('error', '创建失败') if isinstance(result, dict) else str(result)
    err = result.get('error')
    if err:
        return err
    return f"已创建目录：{result.get('path', '')}"


@ToolRegistry.register(
    name='create_directory',
    description='创建目录（含多级父目录）',
    result_to_string=_create_directory_result_to_string,
    parameters={
        'type': 'object',
        'properties': {
            'path': {
                'type': 'string',
                'description': '要创建的目录的完整路径'
            }
        },
        'required': ['path']
    }
)
def create_directory(path: str, skill_config: dict = None) -> dict:
    """创建目录"""
    allowed, need_check = _resolve_allowed_dirs(skill_config)
    if need_check:
        if not allowed:
            return {'error': '已配置路径白名单但未解析到有效条目，请检查 allowed_dirs 格式'}
        ok, err = _is_path_allowed(path, need_write=True, allowed_dirs=allowed)
        if not ok:
            return {'error': err}
    if os.path.exists(path):
        if os.path.isdir(path):
            return {'path': path, 'success': True, 'existed': True}
        return {'error': f'路径已存在且为文件：{path}'}
    try:
        os.makedirs(path, exist_ok=True)
        return {'path': path, 'success': True}
    except PermissionError as e:
        return {'error': f'没有权限创建：{str(e)}'}
    except OSError as e:
        return {'error': f'创建失败：{str(e)}'}


def _delete_file_result_to_string(result, success):
    if not success or result is None:
        return result.get('error', '删除失败') if isinstance(result, dict) else str(result)
    err = result.get('error')
    if err:
        return err
    return f"已删除文件：{result.get('path', '')}"


@ToolRegistry.register(
    name='delete_file',
    description='删除指定文件（仅支持删除文件，不支持删除目录）',
    result_to_string=_delete_file_result_to_string,
    parameters={
        'type': 'object',
        'properties': {
            'path': {
                'type': 'string',
                'description': '要删除的文件的完整路径'
            }
        },
        'required': ['path']
    }
)
def delete_file(path: str, skill_config: dict = None) -> dict:
    """删除文件（仅支持文件）"""
    allowed, need_check = _resolve_allowed_dirs(skill_config)
    if need_check:
        if not allowed:
            return {'error': '已配置路径白名单但未解析到有效条目，请检查 allowed_dirs 格式'}
        ok, err = _is_path_allowed(path, need_write=True, allowed_dirs=allowed)
        if not ok:
            return {'error': err}
    if not os.path.exists(path):
        return {'error': f'路径不存在：{path}'}
    if os.path.isdir(path):
        return {'error': f'仅支持删除文件，不支持删除目录。请使用 delete_directory 删除空目录：{path}'}
    try:
        os.remove(path)
        return {'path': path, 'success': True}
    except PermissionError as e:
        return {'error': f'没有权限删除：{str(e)}'}
    except OSError as e:
        return {'error': f'删除失败：{str(e)}'}


def _delete_directory_result_to_string(result, success):
    if not success or result is None:
        return result.get('error', '删除失败') if isinstance(result, dict) else str(result)
    err = result.get('error')
    if err:
        return err
    return f"已删除目录：{result.get('path', '')}"


@ToolRegistry.register(
    name='delete_directory',
    description='删除空目录。仅当目录为空时可删除，有文件或子目录时不可删除',
    result_to_string=_delete_directory_result_to_string,
    parameters={
        'type': 'object',
        'properties': {
            'path': {
                'type': 'string',
                'description': '要删除的目录的完整路径'
            }
        },
        'required': ['path']
    }
)
def delete_directory(path: str, skill_config: dict = None) -> dict:
    """删除空目录"""
    allowed, need_check = _resolve_allowed_dirs(skill_config)
    if need_check:
        if not allowed:
            return {'error': '已配置路径白名单但未解析到有效条目，请检查 allowed_dirs 格式'}
        ok, err = _is_path_allowed(path, need_write=True, allowed_dirs=allowed)
        if not ok:
            return {'error': err}
    if not os.path.exists(path):
        return {'error': f'路径不存在：{path}'}
    if os.path.isfile(path):
        return {'error': f'路径是文件，delete_directory 仅删除目录。请使用 delete_file 删除文件：{path}'}
    try:
        os.rmdir(path)
        return {'path': path, 'success': True}
    except OSError as e:
        import errno
        if getattr(e, 'errno', None) == errno.ENOTEMPTY:
            return {'error': f'目录非空，无法删除。请先删除目录内的文件和子目录：{path}'}
        return {'error': f'删除失败：{str(e)}'}
