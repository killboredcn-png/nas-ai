"""
MoviePilot 订阅工具
需要技能配置：server_url、api_key（API Token）
API 文档：https://api.movie-pilot.org/
"""
import requests
from .base import ToolRegistry

MOVIEPILOT_TIMEOUT = 25
_session = requests.Session()


def _get_moviepilot_config(skill_config):
    """获取并校验 MoviePilot 配置"""
    config = skill_config or {}
    server_url = (config.get('server_url') or 'https://api.movie-pilot.org').rstrip('/')
    api_key = (config.get('api_key') or '').strip()
    if not api_key:
        return None, {'error': '未配置 MoviePilot API 密钥，请在技能管理中设置 api_key'}
    return {'server_url': server_url, 'api_key': api_key}, None


def _moviepilot_request(cfg, method='GET', path='', params=None, json_body=None):
    """发起 MoviePilot API 请求，成功返回 (data, None)，失败返回 (None, err_msg)
    MoviePilot v2 认证方式（见 security.py）：
    - X-API-KEY 请求头 或 apikey 查询参数，值为系统设置中的 API_TOKEN
    - 不支持 Authorization: Bearer（Bearer 仅用于登录后的 JWT）
    """
    url = f"{cfg['server_url']}{path}" if path.startswith('/') else f"{cfg['server_url']}/{path}"
    headers = {'X-API-KEY': cfg['api_key']}
    req_params = dict(params or {})
    req_params['apikey'] = cfg['api_key']
    try:
        resp = _session.request(
            method, url, headers=headers,
            params=req_params, json=json_body,
            timeout=MOVIEPILOT_TIMEOUT
        )
        resp.raise_for_status()
        return (resp.json() if resp.content else {}, None)
    except requests.exceptions.Timeout:
        return None, '连接 MoviePilot 超时'
    except requests.exceptions.HTTPError as e:
        if e.response is not None:
            if e.response.status_code == 401:
                return None, 'API 密钥无效或已过期'
            if e.response.status_code == 404:
                return None, '未找到资源'
        return None, str(e)
    except Exception as e:
        return None, str(e)


def _subscribe_list_to_string(result, success):
    """前端展示用：仅显示数量，AI 仍会收到完整列表"""
    if not success or result is None:
        return result.get('error', '获取失败') if isinstance(result, dict) else str(result)
    err = result.get('error')
    if err:
        return err
    items = result.get('data') or result.get('results') or result.get('list') or []
    if isinstance(items, dict):
        items = items.get('items', items.get('data', []))
    total = result.get('total', len(items))
    return f'订阅列表共 {total} 项'


@ToolRegistry.register(
    name='moviepilot_subscribe_list',
    description='查询 MoviePilot 所有订阅列表，支持分页',
    result_to_string=_subscribe_list_to_string,
    parameters={
        'type': 'object',
        'properties': {
            'page': {
                'type': 'integer',
                'description': '页码，默认 1',
                'default': 1
            },
            'page_size': {
                'type': 'integer',
                'description': '每页数量，默认 20',
                'default': 20
            },
            'type': {
                'type': 'string',
                'description': '订阅类型过滤：movie=电影，tv=剧集，不填则返回全部',
                'enum': ['movie', 'tv', '']
            }
        },
        'required': []
    }
)
def moviepilot_subscribe_list(skill_config=None, page=1, page_size=20, type='', **kwargs) -> dict:
    """查询订阅列表"""
    cfg, err = _get_moviepilot_config(skill_config)
    if err:
        return err
    params = {'page': max(1, page), 'page_size': min(page_size, 50)}
    if type:
        params['type'] = type
    data, err = _moviepilot_request(cfg, 'GET', '/api/v1/subscribe/', params)
    if err:
        return {'error': err}
    return data


def _subscribe_search_to_string(result, success):
    """前端展示用：仅显示数量"""
    if not success or result is None:
        return result.get('error', '搜索失败') if isinstance(result, dict) else str(result)
    err = result.get('error')
    if err:
        return err
    items = result.get('data') or result.get('results') or result.get('list') or []
    if isinstance(items, dict):
        items = items.get('items', items.get('data', []))
    total = result.get('total', len(items))
    return f'搜索到 {total} 项结果'


@ToolRegistry.register(
    name='moviepilot_subscribe_search',
    description='在 MoviePilot 中搜索订阅，支持按关键词搜索',
    result_to_string=_subscribe_search_to_string,
    parameters={
        'type': 'object',
        'properties': {
            'keyword': {
                'type': 'string',
                'description': '搜索关键词，如电影名、剧集名等'
            },
            'page': {
                'type': 'integer',
                'description': '页码，默认 1',
                'default': 1
            },
            'page_size': {
                'type': 'integer',
                'description': '每页数量，默认 20',
                'default': 20
            }
        },
        'required': ['keyword']
    }
)
def moviepilot_subscribe_search(skill_config=None, keyword='', page=1, page_size=20, **kwargs) -> dict:
    """搜索订阅"""
    cfg, err = _get_moviepilot_config(skill_config)
    if err:
        return err
    if not keyword:
        return {'error': '请提供搜索关键词 keyword'}
    params = {'keyword': keyword, 'page': max(1, page), 'page_size': min(page_size, 50)}
    data, err = _moviepilot_request(cfg, 'GET', '/api/v1/subscribe/search', params)
    if err:
        return {'error': err}
    return data


def _subscribe_detail_to_string(result, success):
    """前端展示用：仅显示简要，AI 仍会收到完整详情"""
    if not success or result is None:
        return result.get('error', '获取失败') if isinstance(result, dict) else str(result)
    err = result.get('error')
    if err:
        return err
    info = result.get('media_info') or result
    name = info.get('title') or result.get('name') or '?'
    return f'已获取订阅《{name}》详情'


@ToolRegistry.register(
    name='moviepilot_subscribe_detail',
    description='获取 MoviePilot 中指定订阅的详细信息',
    result_to_string=_subscribe_detail_to_string,
    parameters={
        'type': 'object',
        'properties': {
            'subscribe_id': {
                'type': 'string',
                'description': '订阅 ID，可从订阅列表中获取'
            }
        },
        'required': ['subscribe_id']
    }
)
def moviepilot_subscribe_detail(skill_config=None, subscribe_id='', **kwargs) -> dict:
    """获取订阅详情"""
    cfg, err = _get_moviepilot_config(skill_config)
    if err:
        return err
    if not subscribe_id:
        return {'error': '请提供 subscribe_id'}
    data, err = _moviepilot_request(cfg, 'GET', f'/api/v1/subscribe/{subscribe_id}')
    if err:
        return {'error': err}
    return data


@ToolRegistry.register(
    name='moviepilot_subscribe_popular',
    description='获取 MoviePilot 热门订阅（基于用户共享数据）',
    result_to_string=_subscribe_list_to_string,
    parameters={
        'type': 'object',
        'properties': {
            'page': {
                'type': 'integer',
                'description': '页码，默认 1',
                'default': 1
            },
            'page_size': {
                'type': 'integer',
                'description': '每页数量，默认 20',
                'default': 20
            }
        },
        'required': []
    }
)
def moviepilot_subscribe_popular(skill_config=None, page=1, page_size=20, **kwargs) -> dict:
    """获取热门订阅"""
    cfg, err = _get_moviepilot_config(skill_config)
    if err:
        return err
    params = {'page': max(1, page), 'page_size': min(page_size, 50)}
    data, err = _moviepilot_request(cfg, 'GET', '/api/v1/subscribe/popular', params)
    if err:
        return {'error': err}
    return data


def _subscribe_add_result_to_string(result, success):
    if not success or result is None:
        return result.get('error', '添加失败') if isinstance(result, dict) else str(result)
    err = result.get('error')
    if err:
        return err
    return '订阅添加成功'


@ToolRegistry.register(
    name='moviepilot_subscribe_add',
    description='在 MoviePilot 中新增订阅，需提供 TMDB ID 和媒体类型，可指定保存路径、开始集数等',
    result_to_string=_subscribe_add_result_to_string,
    parameters={
        'type': 'object',
        'properties': {
            'tmdbid': {
                'type': 'string',
                'description': 'TMDB ID，电影或剧集的 TMDB 标识'
            },
            'type': {
                'type': 'string',
                'description': '媒体类型：movie=电影，tv=剧集',
                'enum': ['movie', 'tv']
            },
            'season': {
                'type': 'integer',
                'description': '剧集专用，订阅指定季，不填则订阅全剧'
            },
            'save_path': {
                'type': 'string',
                'description': '保存路径，下载文件的存储目录，如 /media/movies/xxx'
            },
            'start_episode': {
                'type': 'integer',
                'description': '开始集数，剧集专用，从第几集开始订阅，默认 1'
            }
        },
        'required': ['tmdbid', 'type']
    }
)
def moviepilot_subscribe_add(skill_config=None, tmdbid='', type='', season=None, save_path='', start_episode=None, **kwargs) -> dict:
    """新增订阅"""
    cfg, err = _get_moviepilot_config(skill_config)
    if err:
        return err
    if not tmdbid or not type:
        return {'error': '请提供 tmdbid 和 type（movie 或 tv）'}
    body = {'tmdbid': str(tmdbid), 'type': type}
    if type == 'tv' and season is not None:
        body['season'] = season
    if save_path:
        body['save_path'] = save_path.strip()
    if start_episode is not None:
        body['start_episode'] = max(0, start_episode)
    data, err = _moviepilot_request(cfg, 'POST', '/api/v1/subscribe/', json_body=body)
    if err:
        return {'error': err}
    return data


def _refresh_result_to_string(result, success):
    if not success or result is None:
        return result.get('error', '刷新失败') if isinstance(result, dict) else str(result)
    err = result.get('error')
    if err:
        return err
    return '订阅刷新已触发'


@ToolRegistry.register(
    name='moviepilot_subscribe_refresh',
    description='刷新 MoviePilot 订阅，触发订阅搜索更新',
    result_to_string=_refresh_result_to_string,
    parameters={
        'type': 'object',
        'properties': {
            'subscribe_id': {
                'type': 'string',
                'description': '可选，指定订阅 ID 刷新；不填则刷新全部'
            }
        },
        'required': []
    }
)
def moviepilot_subscribe_refresh(skill_config=None, subscribe_id='', **kwargs) -> dict:
    """刷新订阅"""
    cfg, err = _get_moviepilot_config(skill_config)
    if err:
        return err
    params = {'subscribe_id': subscribe_id} if subscribe_id else {}
    data, err = _moviepilot_request(cfg, 'GET', '/api/v1/subscribe/refresh', params)
    if err:
        return {'error': err}
    return data
