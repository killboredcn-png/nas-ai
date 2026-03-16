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


def _search_result_to_string(result, success):
    """前端展示用：仅显示数量，AI 仍会收到完整 Items"""
    if not success or result is None:
        return result.get('error', '搜索失败') if isinstance(result, dict) else str(result)
    err = result.get('error')
    if err:
        return err
    items = result.get('Items') or result.get('items') or []
    total = result.get('TotalRecordCount') or len(items)
    return f'搜索到 {total} 项结果'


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
    """前端展示用：仅显示数量，AI 仍会收到完整 Items"""
    if not success or result is None:
        return result.get('error', '获取失败') if isinstance(result, dict) else str(result)
    err = result.get('error')
    if err:
        return err
    items = result.get('Items') or result.get('items') or []
    return f'共 {len(items)} 个媒体库'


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
    """前端展示用：仅显示数量，AI 仍会收到完整 Items"""
    if not success or result is None:
        return result.get('error', '获取失败') if isinstance(result, dict) else str(result)
    err = result.get('error')
    if err:
        return err
    items = result.get('Items') or result.get('items') or []
    return f'最近添加 {len(items)} 项'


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
    """前端展示用：仅显示简要，AI 仍会收到完整详情"""
    if not success or result is None:
        return result.get('error', '获取失败') if isinstance(result, dict) else str(result)
    err = result.get('error')
    if err:
        return err
    name = result.get('Name') or result.get('name') or '?'
    return f'已获取《{name}》详情'


@ToolRegistry.register(
    name='emby_get_item_detail',
    description='获取 Emby 中指定媒体项的详细信息。剧集(Series)会返回：总季数、每季集数、最新一集（集数、名称、播出日期）',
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
    """获取媒体项详情。剧集(Series)会额外返回：总季数、每季集数、最新一集信息"""
    cfg, err = _get_emby_config(skill_config)
    if err:
        return err
    if not item_id:
        return {'error': '请提供 item_id'}
    uid, err = _get_user_id(cfg['server_url'], cfg['api_key'], cfg.get('user_id'))
    if err:
        return {'error': err}
    server_url, api_key = cfg['server_url'], cfg['api_key']
    data, err = _emby_request(server_url, api_key, 'GET', f'/Users/{uid}/Items/{item_id}')
    if err:
        return {'error': err}
    item_type = data.get('Type') or data.get('type') or ''
    if item_type == 'Series':
        # 获取季列表
        seasons_data, err = _emby_request(
            server_url, api_key, 'GET', f'/Users/{uid}/Items',
            params={'ParentId': item_id, 'IncludeItemTypes': 'Season', 'SortBy': 'IndexNumber'}
        )
        seasons = []
        if not err and seasons_data:
            items = seasons_data.get('Items') or seasons_data.get('items') or []
            for s in items:
                sid = s.get('Id') or s.get('id')
                idx = s.get('IndexNumber')
                name = s.get('Name') or s.get('name') or ''
                child_count = s.get('ChildCount')
                if child_count is None and sid:
                    ep_data, _ = _emby_request(
                        server_url, api_key, 'GET', f'/Users/{uid}/Items',
                        params={'ParentId': sid, 'IncludeItemTypes': 'Episode'}
                    )
                    if ep_data:
                        eps = ep_data.get('Items') or ep_data.get('items') or []
                        child_count = len(eps)
                seasons.append({
                    'season_number': idx,
                    'season_name': name,
                    'season_id': sid,
                    'episode_count': child_count
                })
        data['SeasonCount'] = len(seasons)
        data['Seasons'] = seasons
        # 获取最新一集
        latest_data, err = _emby_request(
            server_url, api_key, 'GET', f'/Users/{uid}/Items',
            params={
                'ParentId': item_id,
                'IncludeItemTypes': 'Episode',
                'Recursive': 'true',
                'SortBy': 'PremiereDate',
                'SortOrder': 'Descending',
                'Limit': 1
            }
        )
        if not err and latest_data:
            items = latest_data.get('Items') or latest_data.get('items') or []
            if items:
                ep = items[0]
                data['LatestEpisode'] = {
                    'id': ep.get('Id') or ep.get('id'),
                    'name': ep.get('Name') or ep.get('name'),
                    'season_number': ep.get('ParentIndexNumber'),
                    'episode_number': ep.get('IndexNumber'),
                    'premiere_date': ep.get('PremiereDate'),
                    'overview': ep.get('Overview')
                }
    return data
