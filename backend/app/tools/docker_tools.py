"""
Docker 容器管理工具
需要技能配置：docker_socket（Docker socket 文件路径）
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


def _parse_container_list(stdout):
    """解析 docker ps 输出为结构化数据"""
    lines = stdout.strip().split('\n')
    if not lines:
        return []
    headers = lines[0].split()
    # 处理 CONTAINER ID 和 IMAGE 可能合并的情况
    result = []
    for line in lines[1:]:
        parts = line.split(None, len(headers) - 1)
        if len(parts) >= 6:
            result.append({
                'id': parts[0][:12] if len(parts[0]) > 12 else parts[0],
                'image': parts[1],
                'command': parts[2] if len(parts) > 2 else '',
                'created': parts[3] if len(parts) > 3 else '',
                'status': parts[4] if len(parts) > 4 else '',
                'ports': parts[5] if len(parts) > 5 else '',
                'names': parts[6] if len(parts) > 6 else ''
            })
    return result


def _docker_ps_json(skill_config, all_containers=True):
    """使用 --format json 获取容器列表（更可靠）"""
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
                    result.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
        return True, {'containers': result}
    except Exception as e:
        return False, {'error': str(e)}


@ToolRegistry.register(
    name='docker_container_list',
    description='查询所有 Docker 容器（含运行中和已停止的），返回容器 ID、名称、状态、镜像等信息',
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


@ToolRegistry.register(
    name='docker_container_start',
    description='启动指定容器',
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
    return True, {'message': f'容器 {container} 已启动'}


@ToolRegistry.register(
    name='docker_container_stop',
    description='停止指定容器',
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
    return True, {'message': f'容器 {container} 已停止'}


@ToolRegistry.register(
    name='docker_container_restart',
    description='重启指定容器',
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
    return True, {'message': f'容器 {container} 已重启'}


@ToolRegistry.register(
    name='docker_container_delete',
    description='删除指定容器。运行中的容器需先停止，或使用 force 强制删除',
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
    return True, {'message': f'容器 {container} 已删除'}


def _docker_inspect_json(skill_config, container):
    """使用 docker inspect 获取容器完整配置"""
    env, err = _get_docker_env(skill_config)
    if err:
        return False, err
    args = ['inspect', '--format', '{{json .}}', container]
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

    # 端口映射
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

    # 卷挂载
    volumes = []
    for m in mounts:
        src = m.get('Source') or m.get('Name') or ''
        dst = m.get('Destination') or ''
        if src and dst:
            volumes.append(f'{src}:{dst}')
        elif dst:
            volumes.append(dst)

    # 环境变量
    env_list = config.get('Env') or []
    environment = {e.split('=', 1)[0]: e.split('=', 1)[1] if '=' in e else '' for e in env_list if e and '=' in e}

    # 网络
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


@ToolRegistry.register(
    name='docker_container_inspect',
    description='查询指定容器的配置信息，返回端口映射、卷挂载、环境变量、网络等',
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
    # 容器名称用于前端简略展示
    name = (data[0] if isinstance(data, list) else data).get('Name', container)
    if name and name.startswith('/'):
        name = name[1:]
    return True, {'container': name or container, 'config': config}


@ToolRegistry.register(
    name='docker_container_logs',
    description='查看指定容器的日志输出',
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


@ToolRegistry.register(
    name='docker_image_list',
    description='查询所有 Docker 镜像，返回仓库名、标签、ID、大小等信息',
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


@ToolRegistry.register(
    name='docker_image_delete',
    description='删除指定镜像。多个镜像用逗号分隔。被容器使用的镜像需先删除容器或使用 force',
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


def _build_run_args(image, name=None, ports=None, volumes=None, env=None, detach=True, restart=None):
    """构建 docker run 参数"""
    args = ['run']
    if detach:
        args.append('-d')
    if name:
        args.extend(['--name', name])
    if restart:
        args.extend(['--restart', restart])
    if ports:
        for p in ports.replace(',', ' ').split():
            p = p.strip()
            if p:
                args.extend(['-p', p])
    if volumes:
        for v in volumes.replace(',', ' ').split():
            v = v.strip()
            if v:
                args.extend(['-v', v])
    if env:
        for e in env.replace(',', ' ').split():
            e = e.strip()
            if e and '=' in e:
                args.extend(['-e', e])
    args.append(image)
    return args


@ToolRegistry.register(
    name='docker_container_create',
    description='通过参数创建并启动容器。支持 image、name、ports、volumes、env 等常用参数',
    parameters={
        'type': 'object',
        'properties': {
            'image': {'type': 'string', 'description': '镜像名，如 nginx:latest、redis:alpine'},
            'name': {'type': 'string', 'description': '容器名称，可选'},
            'ports': {'type': 'string', 'description': '端口映射，如 8080:80 或 8080:80,3000:3000'},
            'volumes': {'type': 'string', 'description': '卷挂载，如 /host/path:/container/path'},
            'env': {'type': 'string', 'description': '环境变量，如 KEY=value，多个用逗号分隔'},
            'detach': {'type': 'boolean', 'description': '是否后台运行，默认 true', 'default': True},
            'restart': {'type': 'string', 'description': '重启策略：no/on-failure/always/unless-stopped'}
        },
        'required': ['image']
    }
)
def docker_container_create(skill_config=None, image=None, name=None, ports=None, volumes=None,
                            env=None, detach=True, restart=None, **kwargs):
    """通过参数创建容器"""
    if not image:
        return False, {'error': '请提供镜像名 image'}
    args = _build_run_args(
        image=image, name=name, ports=ports, volumes=volumes, env=env,
        detach=detach, restart=restart
    )
    ok, out = _run_docker(args, skill_config, timeout=300)
    if not ok:
        return ok, out
    # docker run 成功时 stdout 为容器 ID
    return True, {'message': f'容器已创建并启动', 'container_id': out}


@ToolRegistry.register(
    name='docker_container_update',
    description='通过参数更新容器（适用于 docker run 创建的容器）。会停止并删除原容器，按新参数重新创建',
    parameters={
        'type': 'object',
        'properties': {
            'container': {'type': 'string', 'description': '要更新的容器 ID 或名称'},
            'image': {'type': 'string', 'description': '新镜像名，如 nginx:latest'},
            'name': {'type': 'string', 'description': '新容器名称，不填则沿用原容器名'},
            'ports': {'type': 'string', 'description': '端口映射，如 8080:80'},
            'volumes': {'type': 'string', 'description': '卷挂载，如 /host/path:/container/path'},
            'env': {'type': 'string', 'description': '环境变量，如 KEY=value，多个用逗号分隔'},
            'restart': {'type': 'string', 'description': '重启策略：no/on-failure/always/unless-stopped'}
        },
        'required': ['container', 'image']
    }
)
def docker_container_update(skill_config=None, container=None, image=None, name=None, ports=None,
                            volumes=None, env=None, restart=None, **kwargs):
    """通过参数更新容器：停止、删除、按新参数重建"""
    if not container:
        return False, {'error': '请提供要更新的容器 ID 或名称'}
    if not image:
        return False, {'error': '请提供新镜像名 image'}
    # 使用原容器名作为新容器名（若未指定）
    new_name = (name or '').strip() or container
    ok, out = _run_docker(['stop', '-t', '10', container], skill_config)
    if not ok:
        return False, out
    ok, out = _run_docker(['rm', container], skill_config)
    if not ok:
        return False, out
    args = _build_run_args(
        image=image, name=new_name, ports=ports, volumes=volumes, env=env,
        detach=True, restart=restart
    )
    ok, out = _run_docker(args, skill_config, timeout=300)
    if not ok:
        return ok, out
    return True, {'message': f'容器已更新并启动', 'container_id': out}


def _compose_up(compose_file, project_name, skill_config):
    """执行 docker compose up -d"""
    env, err = _get_docker_env(skill_config)
    if err:
        return False, err
    compose_cmd = ['docker', 'compose']
    try:
        proc = subprocess.run(['docker', 'compose', 'version'], capture_output=True, timeout=5, env=env)
        if proc.returncode != 0:
            compose_cmd = ['docker-compose']
    except (FileNotFoundError, subprocess.TimeoutExpired):
        compose_cmd = ['docker-compose']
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


@ToolRegistry.register(
    name='docker_container_create_from_compose',
    description='通过 docker-compose.yml 或 compose.yaml 文件创建并启动容器',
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
        return True, {'message': f'已通过 {compose_file} 创建并启动容器', 'output': out}
    except subprocess.TimeoutExpired:
        return False, {'error': '命令执行超时'}
    except Exception as e:
        return False, {'error': str(e)}


@ToolRegistry.register(
    name='docker_container_update_from_compose',
    description='通过 docker-compose.yml 或 compose.yaml 文件更新容器。修改 yml 后执行可重建并启动服务',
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
    return True, {'message': f'已通过 {compose_file} 更新容器', 'output': out}


@ToolRegistry.register(
    name='docker_config_mirror',
    description='配置 Docker 镜像源（registry-mirrors），加速从国内拉取镜像。修改 daemon.json 后需重启 Docker 服务生效',
    parameters={
        'type': 'object',
        'properties': {
            'mirror_urls': {
                'type': 'string',
                'description': '镜像源地址，多个用逗号分隔。如 https://docker.1ms.run,https://docker.xuanyuan.me'
            },
            'replace': {
                'type': 'boolean',
                'description': '是否替换现有镜像源。默认 false 表示追加，true 表示替换',
                'default': False
            }
        },
        'required': ['mirror_urls']
    }
)
def docker_config_mirror(skill_config=None, mirror_urls=None, replace=False, **kwargs):
    """配置 Docker 镜像源"""
    if not mirror_urls or not mirror_urls.strip():
        return False, {'error': '请提供镜像源地址 mirror_urls'}
    config = skill_config or {}
    daemon_path = (config.get('daemon_json_path') or '').strip() or '/etc/docker/daemon.json'
    urls = [u.strip() for u in mirror_urls.split(',') if u.strip()]
    if not urls:
        return False, {'error': '镜像源地址不能为空'}
    for u in urls:
        if not u.startswith('https://') and not u.startswith('http://'):
            return False, {'error': f'镜像源地址需以 http:// 或 https:// 开头：{u}'}
    try:
        existing = {}
        if os.path.isfile(daemon_path):
            with open(daemon_path, 'r', encoding='utf-8') as f:
                content = f.read()
                if content.strip():
                    existing = json.loads(content)
        current_mirrors = existing.get('registry-mirrors') or []
        if isinstance(current_mirrors, str):
            current_mirrors = [current_mirrors]
        if replace:
            new_mirrors = urls
        else:
            seen = set(current_mirrors)
            new_mirrors = list(current_mirrors)
            for u in urls:
                if u not in seen:
                    new_mirrors.append(u)
                    seen.add(u)
        existing['registry-mirrors'] = new_mirrors
        with open(daemon_path, 'w', encoding='utf-8') as f:
            json.dump(existing, f, ensure_ascii=False, indent=2)
        return True, {
            'message': '镜像源配置已更新',
            'daemon_json_path': daemon_path,
            'registry_mirrors': new_mirrors,
            'restart_hint': '请执行 systemctl restart docker 或重启 Docker 服务使配置生效'
        }
    except PermissionError:
        return False, {
            'error': f'无权限写入 {daemon_path}，请使用 root 运行或通过 sudo 手动修改',
            'hint': f'可手动编辑 {daemon_path}，添加 "registry-mirrors": {json.dumps(urls)}'
        }
    except FileNotFoundError:
        dir_path = os.path.dirname(daemon_path)
        if not os.path.isdir(dir_path):
            return False, {'error': f'目录不存在：{dir_path}，请检查 daemon_json_path 配置'}
        return False, {'error': f'无法创建文件 {daemon_path}，请检查权限'}
    except json.JSONDecodeError as e:
        return False, {'error': f'daemon.json 格式错误：{e}'}
    except Exception as e:
        return False, {'error': str(e)}
