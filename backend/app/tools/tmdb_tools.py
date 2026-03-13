"""
TMDB（The Movie Database）工具
需要技能配置：api_key（Bearer Token）
API 文档：https://developer.themoviedb.org/docs
"""
import requests
from .base import ToolRegistry

TMDB_BASE = 'https://api.themoviedb.org/3'
TMDB_IMAGE_BASE = 'https://image.tmdb.org/t/p'
TMDB_TIMEOUT = 25  # 国内网络较慢，适当放宽超时

# 复用 Session 减少 TCP/TLS 握手开销，AI 连续调用多个 TMDB 工具时提速明显
_session = requests.Session()

# 注：TMDB API 每页固定返回约 20 条，不支持 limit 参数，无法减少单次请求的数据量


def _tmdb_path_to_url(path, size='w185'):
    """将 TMDB 的图片路径转为可访问的完整 URL"""
    if not path or not isinstance(path, str):
        return path
    return f'{TMDB_IMAGE_BASE}/{size}{path}'


def _fill_tmdb_image_urls(obj):
    """递归将响应中的 poster_path、backdrop_path、profile_path 替换为完整 URL"""
    if obj is None:
        return
    if isinstance(obj, dict):
        for key in ('poster_path', 'backdrop_path'):
            if key in obj and obj[key]:
                obj[key] = _tmdb_path_to_url(obj[key], 'w185')
        if 'profile_path' in obj and obj['profile_path']:
            obj['profile_path'] = _tmdb_path_to_url(obj['profile_path'], 'w185')
        for v in obj.values():
            _fill_tmdb_image_urls(v)
    elif isinstance(obj, list):
        for item in obj:
            _fill_tmdb_image_urls(item)


def _get_tmdb_config(skill_config):
    """获取并校验 TMDB 配置"""
    config = skill_config or {}
    api_key = (config.get('api_key') or '').strip()
    if not api_key:
        return None, {'error': '未配置 TMDB API 密钥，请在技能管理中设置 api_key'}
    return {'api_key': api_key}, None


def _tmdb_request(api_key, path, params=None):
    """发起 TMDB API 请求，成功返回 (data, None)，失败返回 (None, err_msg)"""
    url = f'{TMDB_BASE}{path}' if path.startswith('/') else f'{TMDB_BASE}/{path}'
    headers = {'Authorization': f'Bearer {api_key}'}
    try:
        resp = _session.get(url, headers=headers, params=params or {}, timeout=TMDB_TIMEOUT)
        resp.raise_for_status()
        return (resp.json() if resp.content else {}, None)
    except requests.exceptions.Timeout:
        return None, '连接 TMDB 超时'
    except requests.exceptions.HTTPError as e:
        if e.response is not None:
            if e.response.status_code == 401:
                return None, 'API 密钥无效或已过期'
            if e.response.status_code == 404:
                return None, '未找到资源'
        return None, str(e)
    except Exception as e:
        return None, str(e)


def _search_result_to_string(result, success):
    """前端展示用：仅显示数量，AI 仍会收到完整 results"""
    if not success or result is None:
        return result.get('error', '搜索失败') if isinstance(result, dict) else str(result)
    err = result.get('error')
    if err:
        return err
    total = result.get('total_results', len(result.get('results') or result.get('Items') or []))
    return f'搜索到 {total} 项结果'


@ToolRegistry.register(
    name='tmdb_search',
    description='在 TMDB 中搜索电影、剧集或综合搜索，支持按关键词搜索',
    result_to_string=_search_result_to_string,
    parameters={
        'type': 'object',
        'properties': {
            'query': {
                'type': 'string',
                'description': '搜索关键词，如电影名、剧集名、演员名等'
            },
            'search_type': {
                'type': 'string',
                'description': '搜索类型：movie=电影，tv=剧集，multi=综合（电影+剧集+人物），默认 multi',
                'enum': ['movie', 'tv', 'multi'],
                'default': 'multi'
            },
            'page': {
                'type': 'integer',
                'description': '页码，默认 1',
                'default': 1
            },
            'language': {
                'type': 'string',
                'description': '语言代码，如 zh-CN、en-US，默认 en-US',
                'default': 'zh-CN'
            }
        },
        'required': ['query']
    }
)
def tmdb_search(skill_config=None, query='', search_type='multi', page=1, language='zh-CN', **kwargs) -> dict:
    """搜索 TMDB 电影/剧集"""
    cfg, err = _get_tmdb_config(skill_config)
    if err:
        return err
    if not query:
        return {'error': '请提供搜索关键词 query'}
    search_type = (search_type or 'multi').lower()
    params = {'query': query, 'page': max(1, page), 'language': language or 'zh-CN'}
    if search_type == 'movie':
        path = '/search/movie'
    elif search_type == 'tv':
        path = '/search/tv'
    else:
        path = '/search/multi'
    data, err = _tmdb_request(cfg['api_key'], path, params)
    if err:
        return {'error': err}
    _fill_tmdb_image_urls(data)
    return data


def _recommendations_result_to_string(result, success):
    """前端展示用：仅显示数量，AI 仍会收到完整 results"""
    if not success or result is None:
        return result.get('error', '获取失败') if isinstance(result, dict) else str(result)
    err = result.get('error')
    if err:
        return err
    total = len(result.get('results') or [])
    return f'共 {total} 条推荐'


@ToolRegistry.register(
    name='tmdb_movie_recommendations',
    description='根据指定电影 ID 获取 TMDB 推荐的相关电影',
    result_to_string=_recommendations_result_to_string,
    parameters={
        'type': 'object',
        'properties': {
            'movie_id': {
                'type': 'integer',
                'description': '电影 TMDB ID，可从搜索结果中获取'
            },
            'page': {
                'type': 'integer',
                'description': '页码，默认 1',
                'default': 1
            },
            'language': {
                'type': 'string',
                'description': '语言代码，默认 zh-CN',
                'default': 'zh-CN'
            }
        },
        'required': ['movie_id']
    }
)
def tmdb_movie_recommendations(skill_config=None, movie_id=None, page=1, language='zh-CN', **kwargs) -> dict:
    """获取电影推荐"""
    cfg, err = _get_tmdb_config(skill_config)
    if err:
        return err
    if movie_id is None:
        return {'error': '请提供 movie_id，可从 tmdb_search 搜索结果中获取'}
    path = f'/movie/{movie_id}/recommendations'
    params = {'page': max(1, page), 'language': language or 'zh-CN'}
    data, err = _tmdb_request(cfg['api_key'], path, params)
    if err:
        return {'error': err}
    _fill_tmdb_image_urls(data)
    return data


def _trending_result_to_string(result, success):
    """前端展示用：仅显示数量，AI 仍会收到完整 results"""
    if not success or result is None:
        return result.get('error', '获取失败') if isinstance(result, dict) else str(result)
    err = result.get('error')
    if err:
        return err
    total = len(result.get('results') or [])
    return f'热门内容共 {total} 项'


@ToolRegistry.register(
    name='tmdb_trending',
    description='获取 TMDB 热门电影、剧集或综合热门内容',
    result_to_string=_trending_result_to_string,
    parameters={
        'type': 'object',
        'properties': {
            'time_window': {
                'type': 'string',
                'description': '时间范围：day=今日热门，week=本周热门，默认 day',
                'enum': ['day', 'week'],
                'default': 'day'
            },
            'media_type': {
                'type': 'string',
                'description': '媒体类型：all=全部，movie=电影，tv=剧集，默认 all',
                'enum': ['all', 'movie', 'tv'],
                'default': 'all'
            },
            'page': {
                'type': 'integer',
                'description': '页码，默认 1',
                'default': 1
            },
            'language': {
                'type': 'string',
                'description': '语言代码，默认 zh-CN',
                'default': 'zh-CN'
            }
        },
        'required': []
    }
)
def tmdb_trending(skill_config=None, time_window='day', media_type='all', page=1, language='zh-CN', **kwargs) -> dict:
    """获取热门内容"""
    cfg, err = _get_tmdb_config(skill_config)
    if err:
        return err
    tw = (time_window or 'day').lower()
    mt = (media_type or 'all').lower()
    path = f'/trending/{mt}/{tw}'
    params = {'page': max(1, page), 'language': language or 'zh-CN'}
    data, err = _tmdb_request(cfg['api_key'], path, params)
    if err:
        return {'error': err}
    _fill_tmdb_image_urls(data)
    return data


def _detail_result_to_string(result, success):
    """前端展示用：仅显示简要，AI 仍会收到完整详情"""
    if not success or result is None:
        return result.get('error', '获取失败') if isinstance(result, dict) else str(result)
    err = result.get('error')
    if err:
        return err
    title = result.get('title') or result.get('name') or '?'
    return f'已获取《{title}》详情'


@ToolRegistry.register(
    name='tmdb_movie_detail',
    description='获取 TMDB 中指定电影的详细信息',
    result_to_string=_detail_result_to_string,
    parameters={
        'type': 'object',
        'properties': {
            'movie_id': {
                'type': 'integer',
                'description': '电影 TMDB ID'
            },
            'language': {
                'type': 'string',
                'description': '语言代码，默认 zh-CN',
                'default': 'zh-CN'
            }
        },
        'required': ['movie_id']
    }
)
def tmdb_movie_detail(skill_config=None, movie_id=None, language='zh-CN', **kwargs) -> dict:
    """获取电影详情"""
    cfg, err = _get_tmdb_config(skill_config)
    if err:
        return err
    if movie_id is None:
        return {'error': '请提供 movie_id'}
    path = f'/movie/{movie_id}'
    params = {'language': language or 'zh-CN'}
    data, err = _tmdb_request(cfg['api_key'], path, params)
    if err:
        return {'error': err}
    _fill_tmdb_image_urls(data)
    return data


@ToolRegistry.register(
    name='tmdb_tv_detail',
    description='获取 TMDB 中指定剧集的详细信息',
    result_to_string=_detail_result_to_string,
    parameters={
        'type': 'object',
        'properties': {
            'tv_id': {
                'type': 'integer',
                'description': '剧集 TMDB ID'
            },
            'language': {
                'type': 'string',
                'description': '语言代码，默认 zh-CN',
                'default': 'zh-CN'
            }
        },
        'required': ['tv_id']
    }
)
def tmdb_tv_detail(skill_config=None, tv_id=None, language='zh-CN', **kwargs) -> dict:
    """获取剧集详情"""
    cfg, err = _get_tmdb_config(skill_config)
    if err:
        return err
    if tv_id is None:
        return {'error': '请提供 tv_id'}
    path = f'/tv/{tv_id}'
    params = {'language': language or 'zh-CN'}
    data, err = _tmdb_request(cfg['api_key'], path, params)
    if err:
        return {'error': err}
    _fill_tmdb_image_urls(data)
    return data
