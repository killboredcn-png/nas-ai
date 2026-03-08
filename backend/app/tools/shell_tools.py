import subprocess
import shlex
from .base import ToolRegistry


@ToolRegistry.register(
    name='execute_shell_command',
    description='在本地系统执行 shell 命令，返回命令的输出结果。支持执行各种系统命令，如文件操作、进程管理等。',
    parameters={
        'type': 'object',
        'properties': {
            'command': {
                'type': 'string',
                'description': '要执行的 shell 命令，例如："ls -la"、"pwd"、"echo hello"'
            },
            'timeout': {
                'type': 'integer',
                'description': '命令执行的超时时间（秒），默认为 30 秒',
                'default': 30
            },
            'shell': {
                'type': 'boolean',
                'description': '是否使用 shell 执行（默认为 true，支持管道、重定向等特性）',
                'default': True
            },
            'cwd': {
                'type': 'string',
                'description': '命令执行的工作目录，默认为当前目录',
                'default': None
            },
            'env': {
                'type': 'object',
                'description': '环境变量字典，默认为当前环境变量',
                'default': None
            },
            'real_time_output': {
                'type': 'boolean',
                'description': '是否返回实时输出，默认为 false',
                'default': False
            }
        },
        'required': ['command']
    }
)
def execute_shell_command(command: str, timeout: int = 30, shell: bool = True, cwd: str = None, env: dict = None, real_time_output: bool = False) -> dict:
    """
    执行 shell 命令
    
    Args:
        command: 要执行的命令
        timeout: 超时时间（秒）
        shell: 是否使用 shell 执行
        cwd: 命令执行的工作目录
        env: 环境变量字典
        real_time_output: 是否返回实时输出
        
    Returns:
        包含命令执行结果的字典，包括 stdout、stderr、returncode 等
    """
    # 安全检查：阻止危险命令
    dangerous_commands = ['rm -rf /', 'mkfs', 'dd if=/dev/zero', ':(){:|:&};:', 'chmod -R 777 /']
    for dangerous in dangerous_commands:
        if dangerous in command:
            return {
                'error': '禁止执行危险命令',
                'blocked_command': dangerous,
                'reason': '该命令可能对系统造成损害'
            }
    
    # 安全检查：限制命令执行范围（可选）
    # 只允许执行特定前缀的命令
    # allowed_prefixes = ['ls', 'pwd', 'echo', 'cat', 'date', 'whoami', 'ps', 'top', 'df', 'du']
    # if not any(command.startswith(prefix) for prefix in allowed_prefixes):
    #     return {
    #         'error': f'不允许执行该命令',
    #         'allowed_prefixes': allowed_prefixes
    #     }
    
    try:
        # 执行命令
        if shell:
            process = subprocess.Popen(
                command,
                shell=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                stdin=subprocess.PIPE,
                text=True,
                bufsize=1,
                cwd=cwd,
                env=env
            )
        else:
            # 不使用 shell 时，需要分割命令
            args = shlex.split(command)
            process = subprocess.Popen(
                args,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                stdin=subprocess.PIPE,
                text=True,
                bufsize=1,
                cwd=cwd,
                env=env
            )
        
        # 等待命令完成并获取输出
        try:
            if real_time_output:
                # 实时读取输出
                stdout_lines = []
                stderr_lines = []
                import time
                start_time = time.time()
                
                while True:
                    # 检查是否超时
                    if time.time() - start_time > timeout:
                        process.kill()
                        process.wait()
                        return {
                            'command': command,
                            'error': f'命令执行超时（超过{timeout}秒）',
                            'timeout': True,
                            'returncode': -1
                        }
                    
                    # 读取标准输出
                    stdout_line = process.stdout.readline()
                    if stdout_line:
                        stdout_lines.append(stdout_line)
                    
                    # 读取标准错误
                    stderr_line = process.stderr.readline()
                    if stderr_line:
                        stderr_lines.append(stderr_line)
                    
                    # 检查进程是否结束
                    if process.poll() is not None:
                        # 读取剩余的输出
                        stdout_lines.extend(process.stdout.readlines())
                        stderr_lines.extend(process.stderr.readlines())
                        break
                
                stdout = ''.join(stdout_lines)
                stderr = ''.join(stderr_lines)
            else:
                # 等待命令完成后获取所有输出
                stdout, stderr = process.communicate(timeout=timeout)
            
            return {
                'command': command,
                'stdout': stdout.strip() if stdout else '',
                'stderr': stderr.strip() if stderr else '',
                'returncode': process.returncode,
                'success': process.returncode == 0,
                'timeout': False,
                'cwd': cwd,
                'real_time_output': real_time_output
            }
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            return {
                'command': command,
                'error': f'命令执行超时（超过{timeout}秒）',
                'timeout': True,
                'returncode': -1
            }
            
    except FileNotFoundError as e:
        return {
            'command': command,
            'error': f'命令未找到：{str(e)}',
            'returncode': 127
        }
    except PermissionError as e:
        return {
            'command': command,
            'error': f'没有执行权限：{str(e)}',
            'returncode': 126
        }
    except Exception as e:
        return {
            'command': command,
            'error': f'执行失败：{str(e)}',
            'returncode': -1
        }
