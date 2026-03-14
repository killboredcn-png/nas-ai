"""
企业微信回调 API
用于接收消息配置时的 URL 验证（GET）及接收消息/事件（POST）
注意：此接口无需登录验证，由企业微信服务器直接调用
"""
from urllib.parse import unquote

from flask import Blueprint, request, Response

from app.models.chat_tool import ChatTool
from services.wecom_crypto import verify_and_decrypt_echostr, decrypt_msg
from utils.logger import logger

wechat_callback_bp = Blueprint('wechat_callback', __name__)


def _get_wecom_tool(tool_id: int) -> ChatTool:
    """获取企业微信聊天工具，且必须已启用"""
    tool = ChatTool.query.get(tool_id)
    if not tool or tool.platform != 'wecom' or not tool.is_active:
        return None
    return tool


@wechat_callback_bp.route('/wechat/callback/<int:tool_id>', methods=['GET'])
def verify_url(tool_id: int):
    """
    企业微信 URL 验证
    当管理员在企业微信后台保存「接收消息」配置时，企业微信会发送 GET 请求到此 URL。
    需校验签名、解密 echostr，并返回明文内容。
    """
    tool = _get_wecom_tool(tool_id)
    if not tool:
        logger.warning('[企业微信] 验证请求：工具不存在或未启用 tool_id=%s', tool_id)
        return Response('invalid tool', status=404)

    config = tool.config or {}
    token = (config.get('token') or '').strip()
    encoding_aes_key = (config.get('encoding_aes_key') or '').strip()

    if not token or not encoding_aes_key:
        logger.warning('[企业微信] 验证请求：未配置 Token 或 EncodingAESKey tool_id=%s', tool_id)
        return Response('missing config', status=400)

    msg_signature = request.args.get('msg_signature', '')
    timestamp = request.args.get('timestamp', '')
    nonce = request.args.get('nonce', '')
    echostr = request.args.get('echostr', '')

    if not all([msg_signature, timestamp, nonce, echostr]):
        logger.warning('[企业微信] 验证请求：缺少必要参数')
        return Response('missing params', status=400)

    # URL 解码（企业微信可能对 echostr 做 encode）
    echostr = unquote(echostr)

    reply_msg = verify_and_decrypt_echostr(
        token=token,
        encoding_aes_key=encoding_aes_key,
        msg_signature=msg_signature,
        timestamp=timestamp,
        nonce=nonce,
        echostr=echostr,
    )

    if not reply_msg:
        logger.warning('[企业微信] 验证请求：签名校验或解密失败 tool_id=%s', tool_id)
        return Response('verify failed', status=400)

    # 必须原样返回明文，不能加引号、BOM、换行
    return Response(reply_msg, mimetype='text/plain; charset=utf-8')


@wechat_callback_bp.route('/wechat/callback/<int:tool_id>', methods=['POST'])
def receive_message(tool_id: int):
    """
    企业微信消息/事件回调
    接收用户发送的消息，调用 AI 处理并被动回复。
    """
    tool = _get_wecom_tool(tool_id)
    if not tool:
        return Response('invalid tool', status=404)

    config = tool.config or {}
    token = (config.get('token') or '').strip()
    encoding_aes_key = (config.get('encoding_aes_key') or '').strip()
    corpid = (config.get('corpid') or '').strip()

    if not token or not encoding_aes_key:
        return Response('missing config', status=400)

    msg_signature = request.args.get('msg_signature', '')
    timestamp = request.args.get('timestamp', '')
    nonce = request.args.get('nonce', '')

    if not all([msg_signature, timestamp, nonce]):
        return Response('missing params', status=400)

    post_data = request.get_data(as_text=True)
    if not post_data:
        return Response('empty body', status=400)

    plain_xml = decrypt_msg(
        token=token,
        encoding_aes_key=encoding_aes_key,
        msg_signature=msg_signature,
        timestamp=timestamp,
        nonce=nonce,
        post_data=post_data,
    )

    if not plain_xml:
        return Response('decrypt failed', status=400)

    # 先立即返回空串或 success，避免企业微信超时重试
    # 业务逻辑异步处理
    from services.wecom_receiver import handle_wecom_message
    handle_wecom_message(tool_id, plain_xml)

    return Response('success', mimetype='text/plain; charset=utf-8')
