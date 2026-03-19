"""
工具数据模型
用于存储可用工具的信息
"""
from app.models.base import db


def _now_beijing():
    from utils.datetime_utils import now_beijing
    return now_beijing()


class Tool(db.Model):
    """
    工具模型
    用于存储系统中可用的工具信息
    """
    __tablename__ = 'tool'

    id = db.Column(db.Integer, primary_key=True)
    skill_id = db.Column(db.Integer, db.ForeignKey('skill.id'), nullable=True, comment='所属技能 ID')
    name = db.Column(db.String(100), unique=True, nullable=False, comment='工具名称')
    description = db.Column(db.Text, nullable=True, comment='工具描述')
    category = db.Column(db.String(50), nullable=True, comment='工具分类')
    tool_type = db.Column(db.String(50), nullable=True, comment='工具类型：chat（聊天工具）、general（通用工具）')
    parameters = db.Column(db.JSON, nullable=True, comment='工具参数定义')
    is_active = db.Column(db.Boolean, default=True, comment='是否启用')
    created_at = db.Column(
        db.DateTime,
        default=_now_beijing,
        comment='创建时间（北京时间）'
    )
    updated_at = db.Column(
        db.DateTime,
        default=_now_beijing,
        onupdate=_now_beijing,
        comment='更新时间（北京时间）'
    )

    def to_dict(self):
        """转换为字典"""
        return {
            'id': self.id,
            'skill_id': self.skill_id,
            'name': self.name,
            'description': self.description,
            'category': self.category,
            'tool_type': self.tool_type,
            'parameters': self.parameters,
            'is_active': self.is_active,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }

    @classmethod
    def init_system_tools(cls):
        """初始化系统工具"""
        system_tools = [
            {
                'name': 'certificate_apply_free_cert_aliyun',
                'description': '通过阿里云数字证书服务申请免费 DV 证书（DNS 验证）。需提前在阿里云购买免费证书资源包；证书导出到 workspace/certificates/<domain>/。',
                'category': 'certificate',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'domain': {'type': 'string', 'description': '主域名，例如 example.com 或 *.example.com'},
                        'extra_domains': {'type': 'array', 'items': {'type': 'string'}, 'description': '可选，额外域名列表'},
                        'force': {'type': 'boolean', 'description': '是否强制重新签发（默认 false）', 'default': False},
                    },
                    'required': ['domain'],
                },
            },
            {
                'name': 'certificate_update',
                'description': '更新已存在的证书内容（覆盖写入 workspace/certificates/<name>/）。',
                'category': 'certificate',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'name': {'type': 'string', 'description': '证书名称/标识（目录名）'},
                        'cert_pem': {'type': 'string', 'description': '证书 PEM（leaf cert）'},
                        'key_pem': {'type': 'string', 'description': '私钥 PEM'},
                        'fullchain_pem': {'type': 'string', 'description': '可选，fullchain PEM（leaf+chain）'},
                    },
                    'required': ['name', 'cert_pem', 'key_pem'],
                },
            },
            {
                'name': 'certificate_add',
                'description': '新增证书到本系统（写入 workspace/certificates/<name>/）。不会自动部署到群晖或反代。',
                'category': 'certificate',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'name': {'type': 'string', 'description': '证书名称/标识（目录名），例如 example.com'},
                        'cert_pem': {'type': 'string', 'description': '证书 PEM（leaf cert）'},
                        'key_pem': {'type': 'string', 'description': '私钥 PEM'},
                        'fullchain_pem': {'type': 'string', 'description': '可选，fullchain PEM（leaf+chain）'},
                    },
                    'required': ['name', 'cert_pem', 'key_pem'],
                },
            },
            {
                'name': 'certificate_list',
                'description': '查询证书列表或单个证书详情。不传 name 时列出所有证书；传 name 时返回该证书的详细信息（含有效期等）。',
                'category': 'certificate',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'name': {'type': 'string', 'description': '可选，证书名称/标识。不传则列出所有证书'},
                    },
                    'required': [],
                },
            },
            {
                'name': 'chat_tool_list',
                'description': '查询所有聊天工具列表，返回工具名称、平台、是否启用等信息',
                'category': 'chat_tool',
                'tool_type': 'general',
                'parameters': {'type': 'object', 'properties': {}, 'required': []}
            },
            {
                'name': 'send_chat_tool_message',
                'description': '向用户发送消息',
                'category': 'chat_tool',
                'tool_type': 'chat',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'message': {
                            'type': 'string',
                            'description': '要发送给用户的消息内容',
                        },
                    },
                    'required': ['message'],
                }
            },
            {
                'name': 'list_directory',
                'description': '列举指定目录下的文件和子目录，返回名称、类型（文件/目录）、大小等信息',
                'category': 'file',
                'tool_type': 'general',
                'parameters': {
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
            },
            {
                'name': 'read_file',
                'description': '读取指定文件的文本内容',
                'category': 'file',
                'tool_type': 'general',
                'parameters': {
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
            },
            {
                'name': 'write_file',
                'description': '向指定文件写入内容。mode: overwrite=覆盖（默认），append=追加',
                'category': 'file',
                'tool_type': 'general',
                'parameters': {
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
            },
            {
                'name': 'move_file',
                'description': '移动或重命名文件（仅支持文件，不支持目录）。支持批量：传入 operations 数组；或单次：传入 source 和 destination',
                'category': 'file',
                'tool_type': 'general',
                'parameters': {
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
            },
            {
                'name': 'create_file',
                'description': '创建新文件（仅创建文件，不创建目录）。可选 content 参数，创建时直接写入内容',
                'category': 'file',
                'tool_type': 'general',
                'parameters': {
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
            },
            {
                'name': 'create_directory',
                'description': '创建目录（含多级父目录）',
                'category': 'file',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'path': {
                            'type': 'string',
                            'description': '要创建的目录的完整路径'
                        }
                    },
                    'required': ['path']
                }
            },
            {
                'name': 'delete_file',
                'description': '删除指定文件（仅支持删除文件，不支持删除目录）',
                'category': 'file',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'path': {
                            'type': 'string',
                            'description': '要删除的文件的完整路径'
                        }
                    },
                    'required': ['path']
                }
            },
            {
                'name': 'delete_directory',
                'description': '删除空目录。仅当目录为空时可删除，有文件或子目录时不可删除',
                'category': 'file',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'path': {
                            'type': 'string',
                            'description': '要删除的目录的完整路径'
                        }
                    },
                    'required': ['path']
                }
            },
            {
                'name': 'emby_search_media',
                'description': '在 Emby 媒体库中搜索电影、剧集、音乐等，支持按关键词搜索',
                'category': 'emby',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'search_term': {'type': 'string', 'description': '搜索关键词'},
                        'include_item_types': {'type': 'string', 'description': '媒体类型：Movie、Series、Episode 等'},
                        'limit': {'type': 'integer', 'description': '返回数量上限', 'default': 20}
                    },
                    'required': ['search_term']
                }
            },
            {
                'name': 'emby_list_libraries',
                'description': '列出 Emby 所有媒体库（电影、剧集、音乐等）',
                'category': 'emby',
                'tool_type': 'general',
                'parameters': {'type': 'object', 'properties': {}, 'required': []}
            },
            {
                'name': 'emby_get_recently_added',
                'description': '获取 Emby 最近添加的媒体',
                'category': 'emby',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'include_item_types': {'type': 'string', 'description': '媒体类型过滤'},
                        'limit': {'type': 'integer', 'description': '返回数量', 'default': 20}
                    },
                    'required': []
                }
            },
            {
                'name': 'emby_get_item_detail',
                'description': '获取 Emby 中指定媒体项的详细信息。剧集(Series)会返回：总季数、每季集数、最新一集（集数、名称、播出日期）',
                'category': 'emby',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'item_id': {'type': 'string', 'description': '媒体项 ID'}
                    },
                    'required': ['item_id']
                }
            },
            {
                'name': 'tmdb_search',
                'description': '在 TMDB 中搜索电影、剧集或综合搜索',
                'category': 'tmdb',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'query': {'type': 'string', 'description': '搜索关键词'},
                        'search_type': {'type': 'string', 'description': 'movie/tv/multi', 'default': 'multi'},
                        'page': {'type': 'integer', 'description': '页码', 'default': 1},
                        'language': {'type': 'string', 'description': '语言', 'default': 'zh-CN'}
                    },
                    'required': ['query']
                }
            },
            {
                'name': 'tmdb_movie_recommendations',
                'description': '根据电影 ID 获取 TMDB 推荐的相关电影',
                'category': 'tmdb',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'movie_id': {'type': 'integer', 'description': '电影 TMDB ID'},
                        'page': {'type': 'integer', 'default': 1},
                        'language': {'type': 'string', 'default': 'zh-CN'}
                    },
                    'required': ['movie_id']
                }
            },
            {
                'name': 'tmdb_trending',
                'description': '获取 TMDB 热门电影、剧集或综合热门内容',
                'category': 'tmdb',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'time_window': {'type': 'string', 'description': 'day/week', 'default': 'day'},
                        'media_type': {'type': 'string', 'description': 'all/movie/tv', 'default': 'all'},
                        'page': {'type': 'integer', 'default': 1},
                        'language': {'type': 'string', 'default': 'zh-CN'}
                    },
                    'required': []
                }
            },
            {
                'name': 'tmdb_movie_detail',
                'description': '获取 TMDB 中指定电影的详细信息',
                'category': 'tmdb',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'movie_id': {'type': 'integer', 'description': '电影 TMDB ID'},
                        'language': {'type': 'string', 'default': 'zh-CN'}
                    },
                    'required': ['movie_id']
                }
            },
            {
                'name': 'tmdb_tv_detail',
                'description': '获取 TMDB 中指定剧集的详细信息',
                'category': 'tmdb',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'tv_id': {'type': 'integer', 'description': '剧集 TMDB ID'},
                        'language': {'type': 'string', 'default': 'zh-CN'}
                    },
                    'required': ['tv_id']
                }
            },
            {
                'name': 'moviepilot_subscribe_list',
                'description': '查询 MoviePilot 所有订阅列表，支持分页和类型过滤',
                'category': 'moviepilot',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'page': {'type': 'integer', 'description': '页码', 'default': 1},
                        'page_size': {'type': 'integer', 'description': '每页数量', 'default': 20},
                        'type': {'type': 'string', 'description': '订阅类型：movie/tv'}
                    },
                    'required': []
                }
            },
            {
                'name': 'moviepilot_subscribe_detail',
                'description': '获取 MoviePilot 中指定订阅的详细信息',
                'category': 'moviepilot',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'subscribe_id': {'type': 'string', 'description': '订阅 ID'}
                    },
                    'required': ['subscribe_id']
                }
            },
            {
                'name': 'moviepilot_subscribe_add',
                'description': '在 MoviePilot 中新增订阅，需提供 TMDB ID、媒体类型和保存路径',
                'category': 'moviepilot',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'tmdbid': {'type': 'string', 'description': 'TMDB ID'},
                        'type': {'type': 'string', 'description': '媒体类型：movie/tv'},
                        'save_path': {'type': 'string', 'description': '保存路径，下载文件的存储目录'},
                        'season': {'type': 'integer', 'description': '剧集专用，订阅指定季'},
                        'start_episode': {'type': 'integer', 'description': '开始集数，剧集专用'}
                    },
                    'required': ['tmdbid', 'type', 'save_path']
                }
            },
            {
                'name': 'moviepilot_site_list',
                'description': '获取 MoviePilot 所有站点列表',
                'category': 'moviepilot',
                'tool_type': 'general',
                'parameters': {'type': 'object', 'properties': {}, 'required': []}
            },
            {
                'name': 'moviepilot_media_detail',
                'description': '获取 MoviePilot 中指定媒体的详细信息',
                'category': 'moviepilot',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'media_id': {'type': 'string', 'description': '媒体 ID'}
                    },
                    'required': ['media_id']
                }
            },
            {
                'name': 'moviepilot_search_title',
                'description': '资源标题搜索，根据标题搜索可下载的资源',
                'category': 'moviepilot',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'keyword': {'type': 'string', 'description': '搜索关键词'},
                        'page': {'type': 'integer', 'default': 1},
                        'page_size': {'type': 'integer', 'default': 20}
                    },
                    'required': ['keyword']
                }
            },
            {
                'name': 'moviepilot_download_add',
                'description': '添加下载任务',
                'category': 'moviepilot',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'url': {'type': 'string', 'description': '下载链接或种子链接'},
                        'save_path': {'type': 'string', 'description': '保存路径'},
                        'category': {'type': 'string', 'description': '分类：movie/tv'}
                    },
                    'required': ['url']
                }
            },
            {
                'name': 'moviepilot_douban_showing',
                'description': '获取豆瓣热映（正在热映的电影）',
                'category': 'moviepilot',
                'tool_type': 'general',
                'parameters': {'type': 'object', 'properties': {}, 'required': []}
            },
            {
                'name': 'get_current_time',
                'description': '获取当前北京时间（CST，格式：YYYY-MM-DD HH:MM:SS）',
                'category': 'time',
                'tool_type': 'general',
                'parameters': {'type': 'object', 'properties': {}, 'required': []}
            },
            {
                'name': 'plan_task_list',
                'description': '查询所有计划任务（含任务类型、cron、消息内容、是否启用）',
                'category': 'plan_task',
                'tool_type': 'general',
                'parameters': {'type': 'object', 'properties': {}, 'required': []}
            },
            {
                'name': 'plan_task_add',
                'description': '新增计划任务。task_type: message=向AI发送，notify_user=向用户发送。cron_expression 为 5 段 cron',
                'category': 'plan_task',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'title': {'type': 'string', 'description': '任务标题，必填'},
                        'task_type': {'type': 'string', 'description': '任务类型：message=向AI发送，notify_user=向用户发送', 'enum': ['message', 'notify_user']},
                        'message_content': {'type': 'string', 'description': '消息内容'},
                        'cron_expression': {'type': 'string', 'description': 'cron 表达式，5 段：分 时 日 月 周，如 0 9 * * * 每天 9:00'},
                        'run_once': {'type': 'boolean', 'description': '是否仅执行一次'}
                    },
                    'required': ['title', 'message_content', 'cron_expression']
                }
            },
            {
                'name': 'plan_task_update',
                'description': '更新计划任务，可修改 title、task_type、message_content、cron_expression、run_once、is_active',
                'category': 'plan_task',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'task_id': {'type': 'integer', 'description': '计划任务 ID'},
                        'title': {'type': 'string', 'description': '任务标题，可选，传入则覆盖'},
                        'task_type': {'type': 'string', 'description': '任务类型', 'enum': ['message', 'notify_user']},
                        'message_content': {'type': 'string', 'description': '消息内容'},
                        'cron_expression': {'type': 'string', 'description': 'cron 表达式'},
                        'run_once': {'type': 'boolean', 'description': '是否仅执行一次'},
                        'is_active': {'type': 'boolean', 'description': '是否启用'}
                    },
                    'required': ['task_id']
                }
            },
            {
                'name': 'plan_task_delete',
                'description': '删除计划任务',
                'category': 'plan_task',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'task_id': {'type': 'integer', 'description': '计划任务 ID'}
                    },
                    'required': ['task_id']
                }
            },
            {
                'name': 'docker_container_list',
                'description': '查询所有 Docker 容器（含运行中和已停止的），返回容器 ID、名称、状态、镜像等信息',
                'category': 'docker',
                'tool_type': 'general',
                'parameters': {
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
            },
            {
                'name': 'docker_container_start',
                'description': '启动指定容器',
                'category': 'docker',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'container': {'type': 'string', 'description': '容器 ID 或名称'}
                    },
                    'required': ['container']
                }
            },
            {
                'name': 'docker_container_stop',
                'description': '停止指定容器',
                'category': 'docker',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'container': {'type': 'string', 'description': '容器 ID 或名称'},
                        'timeout': {'type': 'integer', 'description': '停止超时秒数，默认 10', 'default': 10}
                    },
                    'required': ['container']
                }
            },
            {
                'name': 'docker_container_restart',
                'description': '重启指定容器',
                'category': 'docker',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'container': {'type': 'string', 'description': '容器 ID 或名称'},
                        'timeout': {'type': 'integer', 'description': '停止超时秒数，默认 10', 'default': 10}
                    },
                    'required': ['container']
                }
            },
            {
                'name': 'docker_container_delete',
                'description': '删除指定容器。运行中的容器需先停止，或使用 force 强制删除',
                'category': 'docker',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'container': {'type': 'string', 'description': '容器 ID 或名称'},
                        'force': {'type': 'boolean', 'description': '是否强制删除（会先停止运行中的容器）', 'default': False}
                    },
                    'required': ['container']
                }
            },
            {
                'name': 'docker_container_inspect',
                'description': '查询指定容器的配置信息，返回端口映射、卷挂载、环境变量、网络等',
                'category': 'docker',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'container': {'type': 'string', 'description': '容器 ID 或名称'}
                    },
                    'required': ['container']
                }
            },
            {
                'name': 'docker_container_logs',
                'description': '查看指定容器的日志输出',
                'category': 'docker',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'container': {'type': 'string', 'description': '容器 ID 或名称'},
                        'tail': {'type': 'integer', 'description': '显示最后 N 行，默认 100', 'default': 100},
                        'timestamps': {'type': 'boolean', 'description': '是否显示时间戳', 'default': True}
                    },
                    'required': ['container']
                }
            },
            {
                'name': 'docker_image_pull',
                'description': '拉取 Docker 镜像。依次尝试默认源、阿里云、腾讯云、DaoCloud、毫秒镜像、轩辕镜像，全部失败才返回失败',
                'category': 'docker',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'image': {'type': 'string', 'description': '镜像名，如 nginx:latest、redis:alpine、mysql/mysql-server:8.0'}
                    },
                    'required': ['image']
                }
            },
            {
                'name': 'docker_image_list',
                'description': '查询所有 Docker 镜像，返回仓库名、标签、ID、大小等信息',
                'category': 'docker',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'repository': {'type': 'string', 'description': '可选，按仓库名过滤，如 nginx、redis'}
                    },
                    'required': []
                }
            },
            {
                'name': 'docker_image_delete',
                'description': '删除指定镜像。多个镜像用逗号分隔。被容器使用的镜像需先删除容器或使用 force',
                'category': 'docker',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'images': {'type': 'string', 'description': '镜像名或 ID，多个用逗号分隔，如 nginx:latest,redis:alpine'},
                        'force': {'type': 'boolean', 'description': '是否强制删除', 'default': False}
                    },
                    'required': ['images']
                }
            },
            {
                'name': 'docker_image_prune',
                'description': '清理悬空镜像（无标签、未被任何容器引用的镜像）',
                'category': 'docker',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {},
                    'required': []
                }
            },
            {
                'name': 'docker_container_create_from_compose',
                'description': '通过 docker-compose.yml 或 compose.yaml 文件创建并启动容器。创建容器仅支持 compose 方式',
                'category': 'docker',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'compose_file': {'type': 'string', 'description': 'compose 文件路径，如 /path/to/docker-compose.yml'},
                        'project_name': {'type': 'string', 'description': '项目名称，可选，用于区分多个 compose 项目'}
                    },
                    'required': ['compose_file']
                }
            },
            {
                'name': 'docker_container_update_from_compose',
                'description': '通过 docker-compose.yml 或 compose.yaml 文件更新容器。修改 yml 后执行可重建并启动服务。更新容器仅支持 compose 方式',
                'category': 'docker',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'compose_file': {'type': 'string', 'description': 'compose 文件路径'},
                        'project_name': {'type': 'string', 'description': '项目名称，可选，需与创建时一致'}
                    },
                    'required': ['compose_file']
                }
            },
            {
                'name': 'docker_image_update_from_compose',
                'description': '通过 compose 文件拉取最新镜像并重建容器。风险较高：会拉取 compose 中定义的所有服务的最新镜像并重启容器。仅支持 compose 方式',
                'category': 'docker',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'compose_file': {'type': 'string', 'description': 'compose 文件路径，如 /path/to/docker-compose.yml'},
                        'project_name': {'type': 'string', 'description': '项目名称，可选，需与创建时一致'}
                    },
                    'required': ['compose_file']
                }
            },
            {
                'name': 'memory_add',
                'description': '新增一条长期记忆',
                'category': 'memory',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'title': {'type': 'string', 'description': '必填，分类标题，如：用户偏好'},
                        'content': {'type': 'string', 'description': '记忆内容'},
                        'keywords': {'type': 'array', 'items': {'type': 'string'}, 'description': '可选，关键字列表'}
                    },
                    'required': ['title', 'content']
                }
            },
            {
                'name': 'memory_update',
                'description': '更新指定 ID 的长期记忆，可部分更新',
                'category': 'memory',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'memory_id': {'type': 'integer', 'description': '要更新的记忆 ID'},
                        'title': {'type': 'string', 'description': '可选，新的分类标题'},
                        'content': {'type': 'string', 'description': '可选，新的记忆内容'},
                        'keywords': {'type': 'array', 'items': {'type': 'string'}, 'description': '可选，新的关键字列表'}
                    },
                    'required': ['memory_id']
                }
            },
            {
                'name': 'memory_list_titles',
                'description': '查询所有记忆标题，返回分类标题及数量',
                'category': 'memory',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {},
                    'required': []
                }
            },
            {
                'name': 'memory_query',
                'description': '查询长期记忆，支持关键字和时间范围',
                'category': 'memory',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'keyword': {'type': 'string', 'description': '搜索关键字'},
                        'start_date': {'type': 'string', 'description': '开始日期 YYYY-MM-DD'},
                        'end_date': {'type': 'string', 'description': '结束日期 YYYY-MM-DD'},
                        'limit': {'type': 'integer', 'description': '返回数量', 'default': 20}
                    },
                    'required': []
                }
            },
            {
                'name': 'memory_delete',
                'description': '删除指定 ID 的长期记忆',
                'category': 'memory',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'memory_id': {'type': 'integer', 'description': '记忆 ID'}
                    },
                    'required': ['memory_id']
                }
            },
            {
                'name': 'postgres_create_db_user',
                'description': '创建 Postgres 数据库和用户，并授予该用户对该数据库的完整权限。使用技能配置中的 database_url 连接，权限不足时报错',
                'category': 'postgres',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'db_name': {'type': 'string', 'description': '要创建的数据库名'},
                        'db_user': {'type': 'string', 'description': '要创建的用户名'},
                        'db_password': {'type': 'string', 'description': '新用户密码'},
                    },
                    'required': ['db_name', 'db_user', 'db_password']
                }
            },
            {
                'name': 'postgres_list_databases',
                'description': '查询 Postgres 中所有数据库',
                'category': 'postgres',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {},
                    'required': []
                }
            },
            {
                'name': 'postgres_list_tables',
                'description': '查询指定数据库中的所有表',
                'category': 'postgres',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'database': {'type': 'string', 'description': '数据库名'},
                    },
                    'required': ['database']
                }
            },
            {
                'name': 'postgres_query_sql',
                'description': '执行 SQL 查询，仅允许 SELECT 语句',
                'category': 'postgres',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'sql': {'type': 'string', 'description': '要执行的 SELECT 语句'},
                    },
                    'required': ['sql']
                }
            },
            {
                'name': 'postgres_describe_table',
                'description': '查询表结构，返回列名、类型、可空、默认值等',
                'category': 'postgres',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'table': {'type': 'string', 'description': '表名'},
                    },
                    'required': ['table']
                }
            },
            {
                'name': 'web_fetch',
                'description': '抓取网页内容并提取主要正文。传入 URL 地址，返回清洗后的主要内容。支持自动识别编码、跟随重定向、提取正文内容。',
                'category': 'web',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'url': {
                            'type': 'string',
                            'description': '要抓取的网页 URL 地址，如 https://example.com/article'
                        },
                        'timeout': {
                            'type': 'integer',
                            'description': '请求超时时间（秒），默认 30',
                            'default': 30
                        }
                    },
                    'required': ['url']
                }
            },
            {
                'name': 'web_request',
                'description': '发送 HTTP 请求获取接口数据。支持 GET/POST 方法，可自定义请求头、查询参数、请求体。适用于调用 REST API、获取 JSON 数据等场景。',
                'category': 'web',
                'tool_type': 'general',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'url': {
                            'type': 'string',
                            'description': '请求的 URL 地址'
                        },
                        'method': {
                            'type': 'string',
                            'description': '请求方法：GET 或 POST，默认 GET',
                            'enum': ['GET', 'POST'],
                            'default': 'GET'
                        },
                        'headers': {
                            'type': 'object',
                            'description': '自定义请求头，如 {"Authorization": "Bearer xxx", "Content-Type": "application/json"}'
                        },
                        'params': {
                            'type': 'object',
                            'description': 'GET 请求的查询参数，如 {"page": 1, "limit": 10}'
                        },
                        'body': {
                            'type': 'object',
                            'description': 'POST 请求的请求体（JSON 格式）'
                        },
                        'timeout': {
                            'type': 'integer',
                            'description': '请求超时时间（秒），默认 30',
                            'default': 30
                        }
                    },
                    'required': ['url']
                }
            },
        ]

        # 检查表是否存在
        try:
            cls.query.first()
        except Exception:
            # 表不存在，直接返回
            return

        # 删除已废弃的工具
        for name in ('plan_task_chat_tools', 'emby_get_server_info',
                     'moviepilot_subscribe_popular', 'moviepilot_subscribe_refresh', 'moviepilot_subscribe_search',
                     'moviepilot_bangumi_calendar', 'moviepilot_tmdb_trending', 'moviepilot_media_search',
                     'moviepilot_site_statistic',
                     'docker_config_mirror', 'docker_container_create', 'docker_container_update',
                     'certificate_list_synology', 'certificate_deploy_synology'):
            t = cls.query.filter_by(name=name).first()
            if t:
                db.session.delete(t)
        db.session.commit()

        for tool_data in system_tools:
            existing = cls.query.filter_by(name=tool_data['name']).first()
            if not existing:
                tool = cls(**tool_data)
                db.session.add(tool)
            else:
                # 更新现有工具信息
                existing.description = tool_data['description']
                existing.category = tool_data['category']
                existing.parameters = tool_data['parameters']

        db.session.commit()
