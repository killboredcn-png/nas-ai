"""
Emby 媒体服务器工具
需要技能配置：server_url、api_key
可选：user_id（用于媒体库、最近添加等，不填则尝试获取首个用户）
"""
import requests
from .base import ToolRegistry


def _get_emby_config(skill_config):
    """获取并校验 Emby 配置"""
    config = skill_config or {}
    server_url = (config.get('server_url') or '').rstrip('/')
    api_key = config.get('api_key') or ''
    if not server_url:
        return None, {'error': '未配置 Emby 地址，请在技能管理中设置 server_url'}
    if not api_key:
        return None, {'error': '未配置 Emby API 密钥，请在技能管理中设置 api_key'}
    return {'server_url': server_url, 'api_key': api_key, 'user_id': config.get('user_id')}, None


def _emby_request(server_url, api_key, method='GET', path='', params=None):
    """发起 Emby API 请求，成功返回 (data, None)，失败返回 (None, err_msg)"""
    url = f'{server_url}{path}' if path.startswith('/') else f'{server_url}/{path}'
    headers = {'X-Emby-Token': api_key}
    try:
        resp = requests.request(method, url, headers=headers, params=params or {}, timeout=15)
        resp.raise_for_status()
        return (resp.json() if resp.content else {}, None)
    except requests.exceptions.Timeout:
        return None, f'连接超时：{server_url}'
    except requests.exceptions.ConnectionError:
        return None, f'无法连接 Emby 服务器：{server_url}'
    except requests.exceptions.HTTPError as e:
        if e.response is not None and e.response.status_code == 401:
            return None, 'API 密钥无效或已过期'
        return None, str(e)
    except Exception as e:
        return None, str(e)


def _get_user_id(server_url, api_key, config_user_id):
    """获取 UserId：优先用配置，否则从 /Users/Public 取首个用户"""
    if config_user_id:
        return config_user_id, None
    data, err = _emby_request(server_url, api_key, 'GET', '/Users/Public')
    if err:
        return None, err
    users = data if isinstance(data, list) else (data.get('Items') or data.get('items') or [])
    if not users:
        return None, '未找到用户，请在技能配置中设置 user_id'
    first = users[0] if isinstance(users[0], dict) else users[0]
    uid = first.get('Id') or first.get('id')
    if not uid:
        return None, '无法解析用户 ID，请在技能配置中设置 user_id'
    return uid, None


def _emby_result_to_string(result, success):
    if not success or result is None:
        return result.get('error', '请求失败') if isinstance(result, dict) else str(result)
    err = result.get('error')
    if err:
        return err
    name = result.get('ServerName', '')
    version = result.get('Version', '')
    return f'Emby 服务器：{name}，版本 {version}'


@ToolRegistry.register(
    name='emby_get_server_info',
    description='获取 Emby 媒体服务器信息，包括服务器名称、版本等',
    result_to_string=_emby_result_to_string,
    parameters={
        'type': 'object',
        'properties': {},
        'required': []
    }
)
def emby_get_server_info(skill_config=None, **kwargs) -> dict:
    """
    获取 Emby 服务器信息
    依赖技能配置：server_url（Emby 地址）、api_key（API 密钥）
    """
    config = skill_config or {}
    server_url = (config.get('server_url') or '').rstrip('/')
    api_key = config.get('api_key') or ''

    if not server_url:
        return {'error': '未配置 Emby 地址，请在技能管理中设置 server_url'}
    if not api_key:
        return {'error': '未配置 Emby API 密钥，请在技能管理中设置 api_key'}

    url = f'{server_url}/System/Info'
    headers = {'X-Emby-Token': api_key}

    try:
        resp = requests.get(url, headers=headers, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        return {
            'ServerName': data.get('ServerName', ''),
            'Version': data.get('Version', ''),
            'Id': data.get('Id', ''),
            'LocalAddress': data.get('LocalAddress', ''),
            'OperatingSystem': data.get('OperatingSystem', ''),
        }
    except requests.exceptions.Timeout:
        return {'error': f'连接超时：{server_url}'}
    except requests.exceptions.ConnectionError:
        return {'error': f'无法连接 Emby 服务器：{server_url}'}
    except requests.exceptions.HTTPError as e:
        if e.response is not None and e.response.status_code == 401:
            return {'error': 'API 密钥无效或已过期'}
        return {'error': f'请求失败：{str(e)}'}
    except Exception as e:
        return {'error': str(e)}


def _search_result_to_string(result, success):
    if not success or result is None:
        return result.get('error', '搜索失败') if isinstance(result, dict) else str(result)
    err = result.get('error')
    if err:
        return err
    items = result.get('Items') or result.get('items') or []
    # 有些情况下 TotalRecordCount 可能为 0，但实际有返回项，这里以实际返回数量为准
    total = result.get('TotalRecordCount')
    if not total:
        total = len(items)
    lines = [f'搜索到 {total} 项结果']
    for i, x in enumerate(items[:10]):
        name = x.get('Name') or x.get('name') or '?'
        itype = x.get('Type') or x.get('type') or ''
        year = x.get('ProductionYear') or x.get('PremiereDate', '')[:4] if x.get('PremiereDate') else ''
        lines.append(f'  {i + 1}. {name}' + (f' ({itype})' if itype else '') + (f' {year}' if year else ''))
    if len(items) > 10:
        lines.append(f'  ... 还有 {len(items) - 10} 项')
    return '\n'.join(lines)


@ToolRegistry.register(
    name='emby_search_media',
    description='在 Emby 媒体库中搜索电影、剧集、音乐等，支持按关键词搜索',
    result_to_string=_search_result_to_string,
    parameters={
        'type': 'object',
        'properties': {
            'search_term': {
                'type': 'string',
                'description': '搜索关键词，如电影名、剧集名、演员名等'
            },
            'include_item_types': {
                'type': 'string',
                'description': '媒体类型过滤，如 Movie、Series、Episode、MusicVideo，多个用逗号分隔，不填则搜索全部'
            },
            'limit': {
                'type': 'integer',
                'description': '返回结果数量上限，默认 20',
                'default': 20
            }
        },
        'required': ['search_term']
    }
)
def emby_search_media(skill_config=None, search_term='', include_item_types=None, limit=20, **kwargs) -> dict:
    """搜索 Emby 媒体库"""
    cfg, err = _get_emby_config(skill_config)
    if err:
        return err
    params = {'SearchTerm': search_term, 'Limit': min(limit, 50), 'Recursive': 'true'}
    if include_item_types:
        params['IncludeItemTypes'] = include_item_types.replace(' ', '')
    data, err = _emby_request(cfg['server_url'], cfg['api_key'], 'GET', '/Items', params)
    if err:
        return {'error': err}
    items = data.get('Items') or data.get('items') or []
    total = data.get('TotalRecordCount', len(items))
    return {'TotalRecordCount': total, 'Items': items}


def _libraries_result_to_string(result, success):
    if not success or result is None:
        return result.get('error', '获取失败') if isinstance(result, dict) else str(result)
    err = result.get('error')
    if err:
        return err
    items = result.get('Items') or result.get('items') or []
    lines = [f'共 {len(items)} 个媒体库']
    for x in items:
        name = x.get('Name') or x.get('name') or '?'
        ctype = x.get('CollectionType') or x.get('type') or ''
        lines.append(f'  - {name}' + (f' ({ctype})' if ctype else ''))
    return '\n'.join(lines)


@ToolRegistry.register(
    name='emby_list_libraries',
    description='列出 Emby 所有媒体库（电影、剧集、音乐等）',
    result_to_string=_libraries_result_to_string,
    parameters={
        'type': 'object',
        'properties': {},
        'required': []
    }
)
def emby_list_libraries(skill_config=None, **kwargs) -> dict:
    """列出 Emby 媒体库"""
    cfg, err = _get_emby_config(skill_config)
    if err:
        return err
    uid, err = _get_user_id(cfg['server_url'], cfg['api_key'], cfg.get('user_id'))
    if err:
        return {'error': err}
    data, err = _emby_request(cfg['server_url'], cfg['api_key'], 'GET', f'/Users/{uid}/Views')
    if err:
        return {'error': err}
    items = data if isinstance(data, list) else (data.get('Items') or data.get('items') or [])
    return {'Items': items}


def _recently_added_result_to_string(result, success):
    if not success or result is None:
        return result.get('error', '获取失败') if isinstance(result, dict) else str(result)
    err = result.get('error')
    if err:
        return err
    items = result.get('Items') or result.get('items') or []
    lines = [f'最近添加 {len(items)} 项']
    for i, x in enumerate(items[:15]):
        name = x.get('Name') or x.get('name') or '?'
        itype = x.get('Type') or x.get('type') or ''
        date = (x.get('DateCreated') or x.get('PremiereDate') or '')[:10]
        lines.append(f'  {i + 1}. {name}' + (f' ({itype})' if itype else '') + (f' {date}' if date else ''))
    if len(items) > 15:
        lines.append(f'  ... 还有 {len(items) - 15} 项')
    return '\n'.join(lines)


@ToolRegistry.register(
    name='emby_get_recently_added',
    description='获取 Emby 最近添加的媒体',
    result_to_string=_recently_added_result_to_string,
    parameters={
        'type': 'object',
        'properties': {
            'include_item_types': {
                'type': 'string',
                'description': '媒体类型过滤，如 Movie、Series、Episode，不填则返回全部类型'
            },
            'limit': {
                'type': 'integer',
                'description': '返回数量上限，默认 20',
                'default': 20
            }
        },
        'required': []
    }
)
def emby_get_recently_added(skill_config=None, include_item_types=None, limit=20, **kwargs) -> dict:
    """获取最近添加的媒体"""
    cfg, err = _get_emby_config(skill_config)
    if err:
        return err
    uid, err = _get_user_id(cfg['server_url'], cfg['api_key'], cfg.get('user_id'))
    if err:
        return {'error': err}
    params = {'Limit': min(limit, 50)}
    if include_item_types:
        params['IncludeItemTypes'] = include_item_types.replace(' ', '')
    data, err = _emby_request(cfg['server_url'], cfg['api_key'], 'GET', f'/Users/{uid}/Items/Latest', params)
    if err:
        return {'error': err}
    items = data if isinstance(data, list) else (data.get('Items') or data.get('items') or [])
    return {'Items': items}


def _item_detail_result_to_string(result, success):
    if not success or result is None:
        return result.get('error', '获取失败') if isinstance(result, dict) else str(result)
    err = result.get('error')
    if err:
        return err
    name = result.get('Name') or result.get('name') or '?'
    overview = result.get('Overview') or ''
    year = result.get('ProductionYear') or (result.get('PremiereDate', '')[:4] if result.get('PremiereDate') else '')
    runtime = result.get('RunTimeTicks')
    if runtime:
        mins = int(runtime) // 600000000
        runtime_str = f'{mins} 分钟' if mins < 60 else f'{mins // 60} 小时 {mins % 60} 分钟'
    else:
        runtime_str = ''
    lines = [name]
    if year:
        lines.append(f'年份：{year}')
    if runtime_str:
        lines.append(f'时长：{runtime_str}')
    if overview:
        lines.append(f'简介：{overview[:200]}...' if len(overview) > 200 else f'简介：{overview}')
    return '\n'.join(lines)


@ToolRegistry.register(
    name='emby_get_item_detail',
    description='获取 Emby 中指定媒体项的详细信息（电影、剧集、单集等）',
    result_to_string=_item_detail_result_to_string,
    parameters={
        'type': 'object',
        'properties': {
            'item_id': {
                'type': 'string',
                'description': '媒体项的 ID，如从搜索结果或最近添加中获取的 Id'
            }
        },
        'required': ['item_id']
    }
)
def emby_get_item_detail(skill_config=None, item_id='', **kwargs) -> dict:
    """获取媒体项详情，需通过 /Users/{UserId}/Items/{Id} 接口"""
    cfg, err = _get_emby_config(skill_config)
    if err:
        return err
    if not item_id:
        return {'error': '请提供 item_id'}
    uid, err = _get_user_id(cfg['server_url'], cfg['api_key'], cfg.get('user_id'))
    if err:
        return {'error': err}
    data, err = _emby_request(cfg['server_url'], cfg['api_key'], 'GET', f'/Users/{uid}/Items/{item_id}')
    if err:
        return {'error': err}
    return data
