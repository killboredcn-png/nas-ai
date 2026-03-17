"""
Docker 容器管理工具
需要技能配置：docker_socket（Docker socket 文件路径）
创建/更新容器仅支持 compose 方式
"""
import json
import os
import subprocess
from .base import ToolRegistry


def _get_docker_env(skill_config):
    """根据配置构建 DOCKER_HOST 环境变量"""
    config = skill_config or {}
    socket_path = (config.get('docker_socket') or '').strip()
    if not socket_path:
        return None, {'error': '未配置 Docker socket，请在技能管理中设置 docker_socket'}
    env = os.environ.copy()
    if socket_path.startswith('unix://') or socket_path.startswith('tcp://'):
        env['DOCKER_HOST'] = socket_path
    else:
        env['DOCKER_HOST'] = f'unix://{socket_path}'
    return env, None


def _run_docker(args, skill_config, timeout=60):
    """执行 docker 命令，返回 (success, result)"""
    env, err = _get_docker_env(skill_config)
    if err:
        return False, err
    try:
        proc = subprocess.run(
            ['docker'] + args,
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout
        )
        if proc.returncode != 0:
            return False, {'error': proc.stderr.strip() or proc.stdout.strip() or f'退出码 {proc.returncode}'}
        return True, proc.stdout.strip()
    except subprocess.TimeoutExpired:
        return False, {'error': '命令执行超时'}
    except FileNotFoundError:
        return False, {'error': '未找到 docker 命令，请确保已安装 Docker CLI'}
    except Exception as e:
        return False, {'error': str(e)}


def _normalize_container(raw):
    """将 docker ps --format json 输出统一为 id/name/image/status 等字段"""
    name = raw.get('Names') or raw.get('Name') or ''
    if isinstance(name, list):
        name = name[0] if name else ''
    if name and str(name).startswith('/'):
        name = str(name)[1:]
    return {
        'id': (raw.get('ID') or raw.get('Id') or '')[:12],
        'name': name,
        'image': raw.get('Image') or '',
        'status': raw.get('Status') or raw.get('State') or '',
        'state': raw.get('State') or '',
        'ports': raw.get('Ports') or '',
        'created': raw.get('CreatedAt') or raw.get('Created') or '',
    }


def _docker_ps_json(skill_config, all_containers=True):
    """使用 --format json 获取容器列表，返回统一结构"""
    env, err = _get_docker_env(skill_config)
    if err:
        return False, err
    args = ['ps', '-a'] if all_containers else ['ps']
    args.extend(['--format', '{{json .}}'])
    try:
        proc = subprocess.run(
            ['docker'] + args,
            env=env,
            capture_output=True,
            text=True,
            timeout=30
        )
        if proc.returncode != 0:
            return False, {'error': proc.stderr.strip() or f'退出码 {proc.returncode}'}
        result = []
        for line in proc.stdout.strip().split('\n'):
            if line.strip():
                try:
                    raw = json.loads(line)
                    result.append(_normalize_container(raw))
                except json.JSONDecodeError:
                    pass
        return True, {'containers': result}
    except Exception as e:
        return False, {'error': str(e)}


def _container_list_result(result, success):
    if not success or result is None:
        return result.get('error', '查询失败') if isinstance(result, dict) else str(result)
    containers = result.get('containers') or []
    running = sum(1 for c in containers if (c.get('status') or c.get('state') or '').lower().startswith('up'))
    return f'共 {len(containers)} 个容器，{running} 个运行中'


@ToolRegistry.register(
    name='docker_container_list',
    description='查询所有 Docker 容器（含运行中和已停止的），返回容器 ID、名称、状态、镜像等信息',
    result_to_string=_container_list_result,
    parameters={
        'type': 'object',
        'properties': {
            'all': {
                'type': 'boolean',
                'description': '是否包含已停止的容器，默认 true 显示全部',
                'default': True
            }
        },
        'required': []
    }
)
def docker_container_list(skill_config=None, all=True, **kwargs):
    """查询所有容器"""
    return _docker_ps_json(skill_config, all_containers=all)


def _container_action_result(result, success, action_name, container):
    if not success or result is None:
        return result.get('error', '操作失败') if isinstance(result, dict) else str(result)
    return f'容器 {container} 已{action_name}'


@ToolRegistry.register(
    name='docker_container_start',
    description='启动指定容器',
    result_to_string=lambda r, s: _container_action_result(r, s, '启动', (r or {}).get('container', '')),
    parameters={
        'type': 'object',
        'properties': {
            'container': {'type': 'string', 'description': '容器 ID 或名称'}
        },
        'required': ['container']
    }
)
def docker_container_start(skill_config=None, container=None, **kwargs):
    """启动容器"""
    if not container:
        return False, {'error': '请提供容器 ID 或名称'}
    ok, out = _run_docker(['start', container], skill_config)
    if not ok:
        return ok, out
    return True, {'message': f'容器 {container} 已启动', 'container': container}


@ToolRegistry.register(
    name='docker_container_stop',
    description='停止指定容器',
    result_to_string=lambda r, s: _container_action_result(r, s, '停止', (r or {}).get('container', '')),
    parameters={
        'type': 'object',
        'properties': {
            'container': {'type': 'string', 'description': '容器 ID 或名称'},
            'timeout': {'type': 'integer', 'description': '停止超时秒数，默认 10', 'default': 10}
        },
        'required': ['container']
    }
)
def docker_container_stop(skill_config=None, container=None, timeout=10, **kwargs):
    """停止容器"""
    if not container:
        return False, {'error': '请提供容器 ID 或名称'}
    ok, out = _run_docker(['stop', '-t', str(timeout), container], skill_config)
    if not ok:
        return ok, out
    return True, {'message': f'容器 {container} 已停止', 'container': container}


@ToolRegistry.register(
    name='docker_container_restart',
    description='重启指定容器',
    result_to_string=lambda r, s: _container_action_result(r, s, '重启', (r or {}).get('container', '')),
    parameters={
        'type': 'object',
        'properties': {
            'container': {'type': 'string', 'description': '容器 ID 或名称'},
            'timeout': {'type': 'integer', 'description': '停止超时秒数，默认 10', 'default': 10}
        },
        'required': ['container']
    }
)
def docker_container_restart(skill_config=None, container=None, timeout=10, **kwargs):
    """重启容器"""
    if not container:
        return False, {'error': '请提供容器 ID 或名称'}
    ok, out = _run_docker(['restart', '-t', str(timeout), container], skill_config)
    if not ok:
        return ok, out
    return True, {'message': f'容器 {container} 已重启', 'container': container}


@ToolRegistry.register(
    name='docker_container_delete',
    description='删除指定容器。运行中的容器需先停止，或使用 force 强制删除',
    result_to_string=lambda r, s: _container_action_result(r, s, '删除', (r or {}).get('container', '')),
    parameters={
        'type': 'object',
        'properties': {
            'container': {'type': 'string', 'description': '容器 ID 或名称'},
            'force': {'type': 'boolean', 'description': '是否强制删除（会先停止运行中的容器）', 'default': False}
        },
        'required': ['container']
    }
)
def docker_container_delete(skill_config=None, container=None, force=False, **kwargs):
    """删除容器"""
    if not container:
        return False, {'error': '请提供容器 ID 或名称'}
    args = ['rm', '-f'] if force else ['rm']
    args.append(container)
    ok, out = _run_docker(args, skill_config)
    if not ok:
        return ok, out
    return True, {'message': f'容器 {container} 已删除', 'container': container}


def _docker_inspect_json(skill_config, container):
    """使用 docker inspect 获取容器完整配置。docker inspect 返回数组，取首元素"""
    env, err = _get_docker_env(skill_config)
    if err:
        return False, err
    args = ['inspect', container]
    try:
        proc = subprocess.run(
            ['docker'] + args,
            env=env,
            capture_output=True,
            text=True,
            timeout=30
        )
        if proc.returncode != 0:
            return False, {'error': proc.stderr.strip() or proc.stdout.strip() or f'退出码 {proc.returncode}'}
        data = json.loads(proc.stdout.strip())
        if isinstance(data, list) and data:
            data = data[0]
        elif isinstance(data, list) and not data:
            return False, {'error': '未找到该容器'}
        return True, data
    except json.JSONDecodeError as e:
        return False, {'error': f'解析 inspect 输出失败：{e}'}
    except Exception as e:
        return False, {'error': str(e)}


def _extract_container_config(inspect_data):
    """从 docker inspect 输出提取 ports、volumes、environment、networks"""
    if isinstance(inspect_data, list):
        inspect_data = inspect_data[0] if inspect_data else {}
    config = inspect_data.get('Config') or {}
    network_settings = inspect_data.get('NetworkSettings') or {}
    mounts = inspect_data.get('Mounts') or []

    ports_raw = network_settings.get('Ports') or {}
    ports = []
    for container_port, host_bindings in (ports_raw or {}).items():
        if host_bindings:
            for h in host_bindings:
                host_ip = (h.get('HostIp') or '0.0.0.0').strip()
                host_port = h.get('HostPort', '')
                if host_port:
                    ports.append(f'{host_ip}:{host_port}->{container_port}')
                else:
                    ports.append(container_port)
        else:
            ports.append(container_port)

    volumes = []
    for m in mounts:
        src = m.get('Source') or m.get('Name') or ''
        dst = m.get('Destination') or ''
        if src and dst:
            volumes.append(f'{src}:{dst}')
        elif dst:
            volumes.append(dst)

    env_list = config.get('Env') or []
    environment = {e.split('=', 1)[0]: e.split('=', 1)[1] if '=' in e else '' for e in env_list if e and '=' in e}

    networks_raw = network_settings.get('Networks') or {}
    networks = {}
    for net_name, net_info in networks_raw.items():
        networks[net_name] = {
            'ip_address': net_info.get('IPAddress') or '',
            'gateway': net_info.get('Gateway') or '',
            'mac_address': net_info.get('MacAddress') or '',
        }

    return {
        'ports': ports,
        'volumes': volumes,
        'environment': environment,
        'networks': networks,
    }


def _inspect_result(result, success):
    if not success or result is None:
        return result.get('error', '查询失败') if isinstance(result, dict) else str(result)
    c = result.get('container', '')
    return f'已获取 {c} 容器配置'


@ToolRegistry.register(
    name='docker_container_inspect',
    description='查询指定容器的配置信息，返回端口映射、卷挂载、环境变量、网络等',
    result_to_string=_inspect_result,
    parameters={
        'type': 'object',
        'properties': {
            'container': {'type': 'string', 'description': '容器 ID 或名称'}
        },
        'required': ['container']
    }
)
def docker_container_inspect(skill_config=None, container=None, **kwargs):
    """查询容器配置"""
    if not container:
        return False, {'error': '请提供容器 ID 或名称'}
    ok, data = _docker_inspect_json(skill_config, container)
    if not ok:
        return ok, data
    config = _extract_container_config(data)
    name = data.get('Name', container)
    if name and name.startswith('/'):
        name = name[1:]
    return True, {'container': name or container, 'config': config}


def _logs_result(result, success):
    if not success or result is None:
        return result.get('error', '查询失败') if isinstance(result, dict) else str(result)
    logs = result.get('logs', '')
    lines = len(logs.splitlines()) if logs else 0
    return f'共 {lines} 行日志'


@ToolRegistry.register(
    name='docker_container_logs',
    description='查看指定容器的日志输出',
    result_to_string=_logs_result,
    parameters={
        'type': 'object',
        'properties': {
            'container': {'type': 'string', 'description': '容器 ID 或名称'},
            'tail': {'type': 'integer', 'description': '显示最后 N 行，默认 100', 'default': 100},
            'timestamps': {'type': 'boolean', 'description': '是否显示时间戳', 'default': True}
        },
        'required': ['container']
    }
)
def docker_container_logs(skill_config=None, container=None, tail=100, timestamps=True, **kwargs):
    """查看容器日志"""
    if not container:
        return False, {'error': '请提供容器 ID 或名称'}
    args = ['logs', '--tail', str(max(1, min(tail, 5000)))]
    if timestamps:
        args.append('-t')
    args.append(container)
    ok, out = _run_docker(args, skill_config, timeout=30)
    if not ok:
        return ok, out
    return True, {'logs': out, 'container': container}


def _docker_images_json(skill_config, repository=None):
    """获取镜像列表"""
    env, err = _get_docker_env(skill_config)
    if err:
        return False, err
    args = ['images', '--format', '{{json .}}']
    if repository and repository.strip():
        args.append(repository.strip())
    try:
        proc = subprocess.run(
            ['docker'] + args,
            env=env,
            capture_output=True,
            text=True,
            timeout=30
        )
        if proc.returncode != 0:
            return False, {'error': proc.stderr.strip() or f'退出码 {proc.returncode}'}
        result = []
        for line in proc.stdout.strip().split('\n'):
            if line.strip():
                try:
                    result.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
        return True, {'images': result}
    except Exception as e:
        return False, {'error': str(e)}


def _image_list_result(result, success):
    if not success or result is None:
        return result.get('error', '查询失败') if isinstance(result, dict) else str(result)
    images = result.get('images') or []
    return f'共 {len(images)} 个镜像'


@ToolRegistry.register(
    name='docker_image_list',
    description='查询所有 Docker 镜像，返回仓库名、标签、ID、大小等信息',
    result_to_string=_image_list_result,
    parameters={
        'type': 'object',
        'properties': {
            'repository': {
                'type': 'string',
                'description': '可选，按仓库名过滤，如 nginx、redis'
            }
        },
        'required': []
    }
)
def docker_image_list(skill_config=None, repository=None, **kwargs):
    """查询镜像列表"""
    ok, data = _docker_images_json(skill_config, repository)
    if not ok:
        return ok, data
    return True, data


def _image_delete_result(result, success):
    if not success or result is None:
        return result.get('error', '删除失败') if isinstance(result, dict) else str(result)
    n = len(result.get('deleted') or [])
    return f'已删除 {n} 个镜像'


# 拉取镜像时依次尝试的源：(名称, 镜像路径前缀)。空前缀表示默认 Docker Hub
# 镜像站格式：mirror/docker.io/library/nginx:latest
_PULL_SOURCES = [
    ('默认源', ''),                                    # Docker Hub 直连
    ('阿里云', 'registry.cn-hangzhou.aliyuncs.com/'),  # 阿里云容器镜像
    ('腾讯云', 'mirror.ccs.tencentyun.com/'),          # 腾讯云镜像
    ('DaoCloud', 'docker.m.daocloud.io/'),             # DaoCloud 镜像站
    ('毫秒镜像', 'docker.1ms.run/'),                    # 毫秒镜像
    ('轩辕镜像', 'docker.xuanyuan.me/'),               # 轩辕镜像
]


def _normalize_image_for_pull(image):
    """
    将镜像名规范为 docker.io 格式，便于构造镜像源路径。
    nginx:latest -> (library/nginx, latest)
    mysql/mysql-server:8.0 -> (mysql/mysql-server, 8.0)
    """
    image = (image or '').strip()
    if not image:
        return None, None, None
    # 移除 docker.io/ 前缀
    if image.startswith('docker.io/'):
        image = image[10:]
    elif image.startswith('registry-1.docker.io/'):
        image = image[21:]
    # 解析 tag（优先 @ digest，否则取最后一个 : 作为 tag）
    if '@' in image:
        parts = image.rsplit('@', 1)
        repo, tag = parts[0], parts[1]
    elif ':' in image:
        parts = image.rsplit(':', 1)
        repo, tag = parts[0], parts[1]
    else:
        repo, tag = image, 'latest'
    # 单段名称视为 library 官方镜像
    if '/' not in repo:
        repo = f'library/{repo}'
    full_repo = f'docker.io/{repo}'
    return repo, tag, f'{repo}:{tag}'


def _run_docker_pull(image_ref, skill_config, timeout=300):
    """执行 docker pull，返回 (success, result)"""
    env, err = _get_docker_env(skill_config)
    if err:
        return False, err
    try:
        proc = subprocess.run(
            ['docker', 'pull', image_ref],
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout
        )
        if proc.returncode != 0:
            return False, {'error': proc.stderr.strip() or proc.stdout.strip() or f'退出码 {proc.returncode}'}
        return True, {'message': f'已拉取 {image_ref}', 'image': image_ref}
    except subprocess.TimeoutExpired:
        return False, {'error': '拉取超时'}
    except FileNotFoundError:
        return False, {'error': '未找到 docker 命令，请确保已安装 Docker CLI'}
    except Exception as e:
        return False, {'error': str(e)}


def _image_pull_result(result, success):
    if not success or result is None:
        return result.get('error', '拉取失败') if isinstance(result, dict) else str(result)
    return result.get('message', '已拉取镜像')


@ToolRegistry.register(
    name='docker_image_pull',
    description='拉取 Docker 镜像。依次尝试默认源、阿里云、腾讯云、DaoCloud、毫秒镜像、轩辕镜像，全部失败才返回失败。支持 nginx:latest、mysql/mysql-server:8.0 等格式',
    result_to_string=_image_pull_result,
    parameters={
        'type': 'object',
        'properties': {
            'image': {
                'type': 'string',
                'description': '镜像名，支持 名称:标签 格式，如 nginx:latest、redis:alpine、mysql/mysql-server:8.0'
            }
        },
        'required': ['image']
    }
)
def docker_image_pull(skill_config=None, image=None, **kwargs):
    """拉取镜像，多源依次重试"""
    if not image or not str(image).strip():
        return False, {'error': '请提供镜像名，如 nginx:latest'}
    repo, tag, repo_tag = _normalize_image_for_pull(image)
    if not repo_tag:
        return False, {'error': '镜像名格式无效'}
    errors = []
    # 镜像站需要完整路径：mirror/docker.io/library/nginx:latest
    mirror_repo_tag = f'docker.io/{repo_tag}'
    for source_name, prefix in _PULL_SOURCES:
        if prefix:
            image_ref = f'{prefix}{mirror_repo_tag}'
        else:
            # 默认 Docker Hub：library/nginx:latest
            image_ref = repo_tag
        ok, out = _run_docker_pull(image_ref, skill_config, timeout=300)
        if ok:
            return True, {
                'message': f'已从 {source_name} 拉取 {image_ref}',
                'image': image_ref,
                'source': source_name
            }
        err_msg = out.get('error', str(out)) if isinstance(out, dict) else str(out)
        errors.append(f'{source_name}: {err_msg}')
    return False, {
        'error': '所有源均拉取失败：\n' + '\n'.join(errors)
    }


@ToolRegistry.register(
    name='docker_image_delete',
    description='删除指定镜像。多个镜像用逗号分隔。被容器使用的镜像需先删除容器或使用 force',
    result_to_string=_image_delete_result,
    parameters={
        'type': 'object',
        'properties': {
            'images': {'type': 'string', 'description': '镜像名或 ID，多个用逗号分隔，如 nginx:latest,redis:alpine'},
            'force': {'type': 'boolean', 'description': '是否强制删除', 'default': False}
        },
        'required': ['images']
    }
)
def docker_image_delete(skill_config=None, images=None, force=False, **kwargs):
    """删除镜像"""
    if not images or not images.strip():
        return False, {'error': '请提供要删除的镜像名或 ID'}
    img_list = [i.strip() for i in images.split(',') if i.strip()]
    if not img_list:
        return False, {'error': '镜像列表不能为空'}
    args = ['rmi', '-f'] if force else ['rmi']
    args.extend(img_list)
    ok, out = _run_docker(args, skill_config)
    if not ok:
        return ok, out
    return True, {'message': f'已删除 {len(img_list)} 个镜像', 'deleted': img_list}


def _image_prune_result(result, success):
    if not success or result is None:
        return result.get('error', '操作失败') if isinstance(result, dict) else str(result)
    return result.get('message', '已清理悬空镜像')


@ToolRegistry.register(
    name='docker_image_prune',
    description='清理悬空镜像（无标签、未被任何容器引用的镜像）',
    result_to_string=_image_prune_result,
    parameters={
        'type': 'object',
        'properties': {},
        'required': []
    }
)
def docker_image_prune(skill_config=None, **kwargs):
    """清理悬空镜像"""
    ok, out = _run_docker(['image', 'prune', '-f'], skill_config)
    if not ok:
        return ok, out
    return True, {'message': '已清理悬空镜像', 'output': out}


def _get_compose_cmd(skill_config):
    """获取 compose 命令（docker compose 或 docker-compose）"""
    env, err = _get_docker_env(skill_config)
    if err:
        return None, None, err
    compose_cmd = ['docker', 'compose']
    try:
        proc = subprocess.run(['docker', 'compose', 'version'], capture_output=True, timeout=5, env=env)
        if proc.returncode != 0:
            compose_cmd = ['docker-compose']
    except (FileNotFoundError, subprocess.TimeoutExpired):
        compose_cmd = ['docker-compose']
    return compose_cmd, env, None


def _compose_up(compose_file, project_name, skill_config):
    """执行 docker compose up -d"""
    compose_cmd, env, err = _get_compose_cmd(skill_config)
    if err:
        return False, err
    args = ['-f', compose_file, 'up', '-d']
    if project_name:
        args.extend(['-p', project_name])
    proc = subprocess.run(
        compose_cmd + args,
        env=env,
        cwd=os.path.dirname(os.path.abspath(compose_file)),
        capture_output=True,
        text=True,
        timeout=300
    )
    if proc.returncode != 0:
        return False, {'error': proc.stderr.strip() or proc.stdout.strip() or f'退出码 {proc.returncode}'}
    return True, proc.stdout.strip()


def _compose_pull(compose_file, project_name, skill_config):
    """执行 docker compose pull 拉取最新镜像"""
    compose_cmd, env, err = _get_compose_cmd(skill_config)
    if err:
        return False, err
    args = ['-f', compose_file, 'pull']
    if project_name:
        args.extend(['-p', project_name])
    proc = subprocess.run(
        compose_cmd + args,
        env=env,
        cwd=os.path.dirname(os.path.abspath(compose_file)),
        capture_output=True,
        text=True,
        timeout=600
    )
    if proc.returncode != 0:
        return False, {'error': proc.stderr.strip() or proc.stdout.strip() or f'退出码 {proc.returncode}'}
    return True, proc.stdout.strip()


def _compose_result(result, success, action, compose_file):
    if not success or result is None:
        return result.get('error', '操作失败') if isinstance(result, dict) else str(result)
    return f'已通过 {compose_file} {action}'


@ToolRegistry.register(
    name='docker_container_create_from_compose',
    description='通过 docker-compose.yml 或 compose.yaml 文件创建并启动容器。创建容器仅支持 compose 方式',
    result_to_string=lambda r, s: _compose_result(r, s, '创建并启动容器', (r or {}).get('compose_file', '')),
    parameters={
        'type': 'object',
        'properties': {
            'compose_file': {'type': 'string', 'description': 'compose 文件路径，如 /path/to/docker-compose.yml'},
            'project_name': {'type': 'string', 'description': '项目名称，可选，用于区分多个 compose 项目'}
        },
        'required': ['compose_file']
    }
)
def docker_container_create_from_compose(skill_config=None, compose_file=None, project_name=None, **kwargs):
    """通过 compose 文件创建并启动容器"""
    if not compose_file:
        return False, {'error': '请提供 compose 文件路径 compose_file'}
    if not os.path.isfile(compose_file):
        return False, {'error': f'文件不存在：{compose_file}'}
    try:
        ok, out = _compose_up(compose_file, project_name, skill_config)
        if not ok:
            return ok, out
        return True, {'message': f'已通过 {compose_file} 创建并启动容器', 'output': out, 'compose_file': compose_file}
    except subprocess.TimeoutExpired:
        return False, {'error': '命令执行超时'}
    except Exception as e:
        return False, {'error': str(e)}


@ToolRegistry.register(
    name='docker_container_update_from_compose',
    description='通过 docker-compose.yml 或 compose.yaml 文件更新容器。修改 yml 后执行可重建并启动服务。更新容器仅支持 compose 方式',
    result_to_string=lambda r, s: _compose_result(r, s, '更新容器', (r or {}).get('compose_file', '')),
    parameters={
        'type': 'object',
        'properties': {
            'compose_file': {'type': 'string', 'description': 'compose 文件路径，如 /path/to/docker-compose.yml'},
            'project_name': {'type': 'string', 'description': '项目名称，可选，需与创建时一致'}
        },
        'required': ['compose_file']
    }
)
def docker_container_update_from_compose(skill_config=None, compose_file=None, project_name=None, **kwargs):
    """通过 compose 文件更新容器"""
    if not compose_file:
        return False, {'error': '请提供 compose 文件路径 compose_file'}
    if not os.path.isfile(compose_file):
        return False, {'error': f'文件不存在：{compose_file}'}
    ok, out = _compose_up(compose_file, project_name, skill_config)
    if not ok:
        return ok, out
    return True, {'message': f'已通过 {compose_file} 更新容器', 'output': out, 'compose_file': compose_file}


@ToolRegistry.register(
    name='docker_image_update_from_compose',
    description='通过 compose 文件拉取最新镜像并重建容器。风险较高：会拉取 compose 中定义的所有服务的最新镜像并重启容器。仅支持 compose 方式，需提供 compose_file',
    result_to_string=lambda r, s: _compose_result(r, s, '更新镜像并重建容器', (r or {}).get('compose_file', '')),
    parameters={
        'type': 'object',
        'properties': {
            'compose_file': {'type': 'string', 'description': 'compose 文件路径，如 /path/to/docker-compose.yml'},
            'project_name': {'type': 'string', 'description': '项目名称，可选，需与创建时一致'}
        },
        'required': ['compose_file']
    }
)
def docker_image_update_from_compose(skill_config=None, compose_file=None, project_name=None, **kwargs):
    """通过 compose 拉取最新镜像并重建容器。先 pull 再 up -d"""
    if not compose_file:
        return False, {'error': '请提供 compose 文件路径 compose_file'}
    if not os.path.isfile(compose_file):
        return False, {'error': f'文件不存在：{compose_file}'}
    try:
        ok, out = _compose_pull(compose_file, project_name, skill_config)
        if not ok:
            return ok, out
        ok, out = _compose_up(compose_file, project_name, skill_config)
        if not ok:
            return ok, out
        return True, {'message': f'已通过 {compose_file} 更新镜像并重建容器', 'output': out, 'compose_file': compose_file}
    except subprocess.TimeoutExpired:
        return False, {'error': '命令执行超时'}
    except Exception as e:
        return False, {'error': str(e)}
