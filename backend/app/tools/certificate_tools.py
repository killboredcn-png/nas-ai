"""
证书管理工具（仅支持阿里云数字证书服务）

说明：
- 申请证书通过阿里云 CAS API + 云解析 DNS API 完成（DNS 验证）
- 新增/更新/查询证书在本系统内以文件方式存储（workspace/certificates）
"""

import os
import time
from datetime import datetime
from typing import Any, Dict, Optional, Tuple

from .base import ToolRegistry


def _now_iso() -> str:
    """返回当前北京时间的 ISO 格式"""
    from utils.datetime_utils import now_beijing
    return now_beijing().isoformat()


def _get_cfg(skill_config: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    return (skill_config or {}) if isinstance(skill_config, dict) else {}


def _get_workspace_dir() -> str:
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    return os.path.normpath(os.path.join(project_root, "workspace"))


def _get_certs_dir(skill_config: Optional[Dict[str, Any]]) -> str:
    cfg = _get_cfg(skill_config)
    base = (cfg.get("certs_dir") or "").strip()
    if base:
        return os.path.normpath(base)
    return os.path.join(_get_workspace_dir(), "certificates")


def _require_aliyun_config(skill_config: Optional[Dict[str, Any]]) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """校验阿里云配置，返回 (config_dict, error)"""
    cfg = _get_cfg(skill_config)
    ak = (cfg.get("aliyun_access_key_id") or "").strip()
    sk = (cfg.get("aliyun_access_key_secret") or "").strip()
    username = (cfg.get("contact_username") or "").strip()
    phone = (cfg.get("contact_phone") or "").strip()
    email = (cfg.get("contact_email") or "").strip()
    if not ak or not sk:
        return None, {"error": "未配置阿里云 AK/SK：请在技能配置中填写 aliyun_access_key_id 和 aliyun_access_key_secret"}
    if not username:
        return None, {"error": "未配置联系人姓名：请在技能配置中填写 contact_username"}
    if not phone:
        return None, {"error": "未配置联系人手机：请在技能配置中填写 contact_phone"}
    if not email:
        return None, {"error": "未配置联系人邮箱：请在技能配置中填写 contact_email"}
    return {
        "access_key_id": ak,
        "access_key_secret": sk,
        "username": username,
        "phone": phone,
        "email": email,
        "region_id": (cfg.get("aliyun_region_id") or "cn-hangzhou").strip(),
    }, None


def _extract_root_domain(domain: str) -> str:
    """从域名提取根域，用于 DNS API 的 DomainName"""
    domain = domain.strip().lstrip("*.")
    parts = domain.split(".")
    if len(parts) >= 2:
        return ".".join(parts[-2:])
    return domain


def _add_dns_txt_record(ak: str, sk: str, region: str, domain_name: str, rr: str, value: str) -> Tuple[bool, Optional[str]]:
    """通过阿里云云解析 API 添加 TXT 记录"""
    try:
        from aliyunsdkcore.client import AcsClient
        from aliyunsdkalidns.request.v20150109.AddDomainRecordRequest import AddDomainRecordRequest

        client = AcsClient(ak, sk, region)
        req = AddDomainRecordRequest()
        req.set_DomainName(domain_name)
        req.set_RR(rr)
        req.set_Type("TXT")
        req.set_Value(value)
        client.do_action_with_exception(req)
        return True, None
    except Exception as e:
        return False, str(e)


def _write_text(path: str, content: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


@ToolRegistry.register(
    name="certificate_apply_free_cert_aliyun",
    description="通过阿里云数字证书服务申请免费 DV 证书（DNS 验证）。需提前在阿里云购买免费证书资源包；证书导出到 workspace/certificates/<domain>/。",
    parameters={
        "type": "object",
        "properties": {
            "domain": {"type": "string", "description": "域名，例如 example.com 或 www.example.com（单域名）"},
            "product_code": {"type": "string", "description": "证书规格：digicert-free-1-free（3个月免费）或 symantec-free-1-free（12个月），默认 digicert-free-1-free", "default": "digicert-free-1-free"},
        },
        "required": ["domain"],
    },
)
def certificate_apply_free_cert_aliyun(domain: str, product_code: str = "digicert-free-1-free", skill_config=None):
    cfg, err = _require_aliyun_config(skill_config)
    if err:
        return False, err

    domain = (domain or "").strip()
    if not domain:
        return False, {"error": "domain 不能为空"}

    try:
        from alibabacloud_cas20200407.client import Client as CasClient
        from alibabacloud_tea_openapi import models as open_api_models
        from alibabacloud_cas20200407 import models as cas_models
    except ImportError as e:
        return False, {"error": f"缺少依赖：请安装 alibabacloud_cas20200407 和 aliyun-python-sdk-alidns。{e}"}

    config = open_api_models.Config(
        access_key_id=cfg["access_key_id"],
        access_key_secret=cfg["access_key_secret"],
        region_id=cfg["region_id"],
        endpoint="cas.aliyuncs.com",
    )
    cas_client = CasClient(config)

    # 1. 提交证书申请
    create_req = cas_models.CreateCertificateRequest(
        domain=domain,
        username=cfg["username"],
        phone=cfg["phone"],
        email=cfg["email"],
        validate_type="DNS",
        product_code=product_code or "digicert-free-1-free",
    )
    try:
        create_resp = cas_client.create_certificate_request(create_req)
        order_id = create_resp.body.order_id
    except Exception as e:
        return False, {"error": f"提交证书申请失败：{e}"}

    # 2. 轮询获取域名验证信息并添加 DNS 记录
    root_domain = _extract_root_domain(domain)
    max_poll = 60
    poll_interval = 10
    dns_added = False

    for _ in range(max_poll):
        desc_req = cas_models.DescribeCertificateStateRequest(order_id=order_id)
        try:
            desc_resp = cas_client.describe_certificate_state(desc_req)
        except Exception as e:
            return False, {"error": f"查询证书状态失败：{e}", "order_id": order_id}

        cert_type = getattr(desc_resp.body, "type", None) or getattr(desc_resp.body, "Type", None)

        if cert_type == "certificate":
            # 已签发，获取证书和私钥
            cert_pem = getattr(desc_resp.body, "certificate", None) or getattr(desc_resp.body, "Certificate", None)
            key_pem = getattr(desc_resp.body, "private_key", None) or getattr(desc_resp.body, "PrivateKey", None)
            if not cert_pem or not key_pem:
                return False, {"error": "证书已签发但未返回证书内容", "order_id": order_id}
            break

        if cert_type == "domain_verify":
            record_domain = getattr(desc_resp.body, "record_domain", None) or getattr(desc_resp.body, "RecordDomain", None)
            record_value = getattr(desc_resp.body, "record_value", None) or getattr(desc_resp.body, "RecordValue", None)
            if record_domain and record_value and not dns_added:
                ok, dns_err = _add_dns_txt_record(
                    cfg["access_key_id"],
                    cfg["access_key_secret"],
                    cfg["region_id"],
                    root_domain,
                    record_domain,
                    record_value,
                )
                if not ok:
                    return False, {"error": f"添加 DNS TXT 记录失败：{dns_err}", "record_domain": record_domain, "record_value": record_value[:50] + "..."}
                dns_added = True
            # 等待 CA 验证
        elif cert_type == "verify_fail":
            return False, {"error": "域名验证失败，请检查 DNS 记录是否正确", "order_id": order_id}
        elif cert_type == "process":
            pass  # 审核中，继续等待

        time.sleep(poll_interval)
    else:
        return False, {"error": "等待证书签发超时，请稍后在阿里云控制台查看订单状态", "order_id": order_id}

    # 3. 保存证书到 workspace
    certs_dir = _get_certs_dir(skill_config)
    out_dir = os.path.join(certs_dir, domain.replace("*.", "_wildcard_."))
    _write_text(os.path.join(out_dir, "cert.pem"), cert_pem)
    _write_text(os.path.join(out_dir, "privkey.pem"), key_pem)
    if cert_pem:
        _write_text(os.path.join(out_dir, "fullchain.pem"), cert_pem)

    return True, {
        "domain": domain,
        "order_id": order_id,
        "output_dir": out_dir,
        "issued_at": _now_iso(),
    }


def _validate_pem_inputs(cert_pem: str, key_pem: str, fullchain_pem: Optional[str] = None) -> Optional[str]:
    if not cert_pem or "BEGIN CERTIFICATE" not in cert_pem:
        return "cert_pem 看起来不是有效的 PEM 证书内容"
    if not key_pem or "BEGIN" not in key_pem or "PRIVATE KEY" not in key_pem:
        return "key_pem 看起来不是有效的 PEM 私钥内容"
    if fullchain_pem and "BEGIN CERTIFICATE" not in fullchain_pem:
        return "fullchain_pem 看起来不是有效的 PEM 内容"
    return None


def _parse_cert_info(cert_path: str) -> Optional[Dict[str, Any]]:
    """解析 PEM 证书，返回 subject、issuer、not_valid_after 等"""
    if not os.path.isfile(cert_path):
        return None
    try:
        from cryptography import x509
        from cryptography.hazmat.backends import default_backend
        with open(cert_path, "rb") as f:
            cert = x509.load_pem_x509_certificate(f.read(), default_backend())
        return {
            "subject": cert.subject.rfc4514_string(),
            "issuer": cert.issuer.rfc4514_string(),
            "not_valid_before": cert.not_valid_before_utc.isoformat(),
            "not_valid_after": cert.not_valid_after_utc.isoformat(),
        }
    except Exception:
        return None


@ToolRegistry.register(
    name="certificate_list",
    description="查询证书列表或单个证书详情。不传 name 时列出所有证书；传 name 时返回该证书的详细信息（含有效期等）。",
    parameters={
        "type": "object",
        "properties": {
            "name": {"type": "string", "description": "可选，证书名称/标识。不传则列出所有证书"},
        },
        "required": [],
    },
)
def certificate_list(name: str = "", skill_config=None):
    certs_dir = _get_certs_dir(skill_config)
    if not os.path.isdir(certs_dir):
        return True, {"certificates": [], "certs_dir": certs_dir}

    name = (name or "").strip()
    if name:
        cert_dir = os.path.join(certs_dir, name)
        if not os.path.isdir(cert_dir):
            return False, {"error": f"证书不存在：{name}", "certs_dir": certs_dir}
        has_cert = os.path.isfile(os.path.join(cert_dir, "cert.pem"))
        has_key = os.path.isfile(os.path.join(cert_dir, "privkey.pem"))
        has_fullchain = os.path.isfile(os.path.join(cert_dir, "fullchain.pem"))
        info = {"name": name, "path": cert_dir, "has_cert": has_cert, "has_key": has_key, "has_fullchain": has_fullchain}
        if has_cert:
            parsed = _parse_cert_info(os.path.join(cert_dir, "cert.pem"))
            if parsed:
                info["cert_info"] = parsed
        return True, {"certificate": info, "certs_dir": certs_dir}

    items = []
    for entry in sorted(os.listdir(certs_dir)):
        p = os.path.join(certs_dir, entry)
        if not os.path.isdir(p):
            continue
        has_cert = os.path.isfile(os.path.join(p, "cert.pem"))
        has_key = os.path.isfile(os.path.join(p, "privkey.pem"))
        has_fullchain = os.path.isfile(os.path.join(p, "fullchain.pem"))
        item = {"name": entry, "has_cert": has_cert, "has_key": has_key, "has_fullchain": has_fullchain}
        if has_cert:
            parsed = _parse_cert_info(os.path.join(p, "cert.pem"))
            if parsed:
                item["not_valid_after"] = parsed.get("not_valid_after")
        items.append(item)
    return True, {"certificates": items, "certs_dir": certs_dir}


@ToolRegistry.register(
    name="certificate_add",
    description="新增证书到本系统（写入 workspace/certificates/<name>/）。不会自动部署到群晖或反代。",
    parameters={
        "type": "object",
        "properties": {
            "name": {"type": "string", "description": "证书名称/标识（目录名），例如 example.com"},
            "cert_pem": {"type": "string", "description": "证书 PEM（leaf cert）"},
            "key_pem": {"type": "string", "description": "私钥 PEM"},
            "fullchain_pem": {"type": "string", "description": "可选，fullchain PEM（leaf+chain）"},
        },
        "required": ["name", "cert_pem", "key_pem"],
    },
)
def certificate_add(name: str, cert_pem: str, key_pem: str, fullchain_pem: str = "", skill_config=None):
    name = (name or "").strip()
    if not name:
        return False, {"error": "name 不能为空"}
    msg = _validate_pem_inputs(cert_pem, key_pem, fullchain_pem or None)
    if msg:
        return False, {"error": msg}

    certs_dir = _get_certs_dir(skill_config)
    out_dir = os.path.join(certs_dir, name)
    if os.path.exists(out_dir):
        return False, {"error": f"证书已存在：{name}（请使用 certificate_update 更新）", "output_dir": out_dir}

    _write_text(os.path.join(out_dir, "cert.pem"), cert_pem)
    _write_text(os.path.join(out_dir, "privkey.pem"), key_pem)
    if fullchain_pem:
        _write_text(os.path.join(out_dir, "fullchain.pem"), fullchain_pem)

    return True, {"name": name, "output_dir": out_dir, "created_at": _now_iso()}


@ToolRegistry.register(
    name="certificate_update",
    description="更新已存在的证书内容（覆盖写入 workspace/certificates/<name>/）。",
    parameters={
        "type": "object",
        "properties": {
            "name": {"type": "string", "description": "证书名称/标识（目录名）"},
            "cert_pem": {"type": "string", "description": "证书 PEM（leaf cert）"},
            "key_pem": {"type": "string", "description": "私钥 PEM"},
            "fullchain_pem": {"type": "string", "description": "可选，fullchain PEM（leaf+chain）"},
        },
        "required": ["name", "cert_pem", "key_pem"],
    },
)
def certificate_update(name: str, cert_pem: str, key_pem: str, fullchain_pem: str = "", skill_config=None):
    name = (name or "").strip()
    if not name:
        return False, {"error": "name 不能为空"}
    msg = _validate_pem_inputs(cert_pem, key_pem, fullchain_pem or None)
    if msg:
        return False, {"error": msg}

    certs_dir = _get_certs_dir(skill_config)
    out_dir = os.path.join(certs_dir, name)
    if not os.path.exists(out_dir):
        return False, {"error": f"证书不存在：{name}（请使用 certificate_add 新增）", "output_dir": out_dir}

    _write_text(os.path.join(out_dir, "cert.pem"), cert_pem)
    _write_text(os.path.join(out_dir, "privkey.pem"), key_pem)
    if fullchain_pem:
        _write_text(os.path.join(out_dir, "fullchain.pem"), fullchain_pem)

    return True, {"name": name, "output_dir": out_dir, "updated_at": _now_iso()}
