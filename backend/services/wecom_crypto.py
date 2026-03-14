"""
企业微信消息加解密
用于回调 URL 验证及消息加解密
参考：https://developer.work.weixin.qq.com/document/path/90968
"""
import base64
import hashlib
import struct
from typing import Optional

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.backends import default_backend

from utils.logger import logger


def _aes_decrypt(aes_key: bytes, cipher_text: bytes) -> bytes:
    """AES-256-CBC 解密，IV 为 key 前 16 字节"""
    iv = aes_key[:16]
    cipher = Cipher(
        algorithms.AES(aes_key),
        modes.CBC(iv),
        backend=default_backend(),
    )
    decryptor = cipher.decryptor()
    return decryptor.update(cipher_text) + decryptor.finalize()


def _unpad_pkcs7(data: bytes) -> bytes:
    """移除 PKCS#7 填充"""
    pad_len = data[-1]
    if 1 <= pad_len <= 32:
        return data[:-pad_len]
    return data


def verify_and_decrypt_echostr(
    token: str,
    encoding_aes_key: str,
    msg_signature: str,
    timestamp: str,
    nonce: str,
    echostr: str,
) -> Optional[str]:
    """
    验证 URL 有效性：校验签名并解密 echostr，返回明文 msg 用于回包。
    失败返回 None。
    """
    if not all([token, encoding_aes_key, msg_signature, timestamp, nonce, echostr]):
        return None
    try:
        # 1. 签名校验：dev_msg_signature = sha1(sort(token, timestamp, nonce, echostr))
        sort_params = sorted([token, timestamp, nonce, echostr])
        sort_str = ''.join(sort_params)
        dev_signature = hashlib.sha1(sort_str.encode()).hexdigest()
        if dev_signature != msg_signature:
            logger.warning('[企业微信] 签名校验失败')
            return None

        # 2. 解密 echostr
        aes_key = base64.b64decode(encoding_aes_key + '=')
        if len(aes_key) != 32:
            logger.warning('[企业微信] EncodingAESKey 解码后长度应为 32 字节')
            return None

        aes_msg = base64.b64decode(echostr)
        rand_msg = _aes_decrypt(aes_key, aes_msg)
        rand_msg = _unpad_pkcs7(rand_msg)

        content = rand_msg[16:]  # 去掉前 16 随机字节
        msg_len = struct.unpack('>I', content[:4])[0]  # 大端序
        msg = content[4:4 + msg_len].decode('utf-8', errors='replace')
        return msg
    except Exception as e:
        logger.exception('[企业微信] 解密 echostr 失败: %s', e)
        return None


def decrypt_msg(
    token: str,
    encoding_aes_key: str,
    msg_signature: str,
    timestamp: str,
    nonce: str,
    post_data: str,
) -> Optional[str]:
    """
    解密 POST 消息体，返回明文 XML。
    失败返回 None。
    """
    if not all([token, encoding_aes_key, msg_signature, timestamp, nonce, post_data]):
        return None
    try:
        # 从 XML 中提取 Encrypt
        import re
        m = re.search(r'<Encrypt><!\[CDATA\[(.*?)\]\]></Encrypt>', post_data, re.DOTALL)
        if not m:
            logger.warning('[企业微信] 未找到 Encrypt 节点')
            return None
        msg_encrypt = m.group(1).strip()

        # 签名校验
        sort_params = sorted([token, timestamp, nonce, msg_encrypt])
        sort_str = ''.join(sort_params)
        dev_signature = hashlib.sha1(sort_str.encode()).hexdigest()
        if dev_signature != msg_signature:
            logger.warning('[企业微信] POST 消息签名校验失败')
            return None

        aes_key = base64.b64decode(encoding_aes_key + '=')
        if len(aes_key) != 32:
            return None

        aes_msg = base64.b64decode(msg_encrypt)
        rand_msg = _aes_decrypt(aes_key, aes_msg)
        rand_msg = _unpad_pkcs7(rand_msg)

        content = rand_msg[16:]
        msg_len = struct.unpack('>I', content[:4])[0]
        msg = content[4:4 + msg_len].decode('utf-8', errors='replace')
        return msg
    except Exception as e:
        logger.exception('[企业微信] 解密消息失败: %s', e)
        return None


def encrypt_reply(
    token: str,
    encoding_aes_key: str,
    reply_msg: str,
    timestamp: str,
    nonce: str,
) -> Optional[str]:
    """
    加密被动回复消息，返回完整的 XML 响应包。
    """
    import os
    import xml.etree.ElementTree as ET
    try:
        aes_key = base64.b64decode(encoding_aes_key + '=')
        if len(aes_key) != 32:
            return None

        # 构造明文：random(16) + msg_len(4) + msg
        rand_bytes = os.urandom(16)
        msg_bytes = reply_msg.encode('utf-8')
        msg_len_bytes = struct.pack('>I', len(msg_bytes))
        plain = rand_bytes + msg_len_bytes + msg_bytes

        # PKCS#7 填充至 32 的倍数
        pad_len = 32 - (len(plain) % 32)
        plain += bytes([pad_len] * pad_len)

        iv = aes_key[:16]
        cipher = Cipher(
            algorithms.AES(aes_key),
            modes.CBC(iv),
            backend=default_backend(),
        )
        encryptor = cipher.encryptor()
        cipher_text = encryptor.update(plain) + encryptor.finalize()
        msg_encrypt = base64.b64encode(cipher_text).decode()

        # 签名
        sort_params = sorted([token, timestamp, nonce, msg_encrypt])
        sort_str = ''.join(sort_params)
        msg_signature = hashlib.sha1(sort_str.encode()).hexdigest()

        return f'''<xml>
<Encrypt><![CDATA[{msg_encrypt}]]></Encrypt>
<MsgSignature><![CDATA[{msg_signature}]]></MsgSignature>
<TimeStamp>{timestamp}</TimeStamp>
<Nonce><![CDATA[{nonce}]]></Nonce>
</xml>'''
    except Exception as e:
        logger.exception('[企业微信] 加密回复失败: %s', e)
        return None
