"""生产环境 AI 出口允许任意公网 HTTPS 服务商，同时阻止本机、内网和云元数据地址。

DNS rebinding 防护：校验与连接必须使用同一次解析结果。`pinned_target`
解析一次、校验全部地址为公网（或开发环境显式允许私网），返回把 host
替换为已校验 IP 的 URL 以及 Host 头 / TLS SNI 主机名；调用方用该 URL
发起请求即钉住 IP，不再二次解析。仅调用 `validate_ai_base` 后再用原
域名请求仍有 TOCTOU，新增出口必须走 pinned_target。
"""

import ipaddress
import socket
from urllib.parse import urlsplit, urlunsplit

from ..errors import ApiError

_LOCAL_SUFFIXES = (".localhost", ".local", ".internal")


def _resolve(hostname: str, port: int):
    """解析 hostname 并返回去重后的 IP 列表；字面 IP 直接返回。"""
    if hostname == "localhost" or hostname.endswith(_LOCAL_SUFFIXES):
        return [ipaddress.ip_address("127.0.0.1")]
    try:
        return [ipaddress.ip_address(hostname)]
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise ApiError(400, 40001, "AI服务地址无法解析") from None
    addresses = []
    for info in infos:
        raw = info[4][0].split("%", 1)[0]
        try:
            address = ipaddress.ip_address(raw)
        except ValueError:
            raise ApiError(400, 40001, "AI服务地址无法解析") from None
        if address not in addresses:
            addresses.append(address)
    if not addresses:
        raise ApiError(400, 40001, "AI服务地址无法解析")
    return addresses


def _address_is_private(hostname: str) -> bool:
    """解析域名并拒绝任一私网/保留地址，避免自定义域名绕过内网限制。"""
    return any(not address.is_global for address in _resolve(hostname, 443))


def _parse(settings, base, *, allow_query=False):
    try:
        url = urlsplit(base)
        if (
            url.scheme not in ("https", "http")
            or not url.hostname
            or url.username
            or url.password
            or (url.query and not allow_query)
            or url.fragment
        ):
            raise ValueError()
        port = url.port
    except ValueError:
        raise ApiError(400, 40001, "AI服务地址格式无效") from None
    hostname = url.hostname.lower().rstrip(".")
    if settings.environment == "production" and (url.scheme != "https" or port not in (None, 443)):
        raise ApiError(400, 40001, "生产环境仅支持公网 HTTPS 服务商地址")
    return url, hostname, port


def _check_addresses(settings, addresses):
    private = any(not address.is_global for address in addresses)
    if private and not (settings.environment != "production" and settings.ai_allow_private_hosts):
        raise ApiError(400, 40001, "AI服务地址不能指向本机或内网")


def validate_ai_base(settings, base):
    """仅做格式与解析校验；真正发起请求时须用 pinned_target 钉 IP。"""
    _url, hostname, port = _parse(settings, base)
    _check_addresses(settings, _resolve(hostname, port or 443))
    return base


def pinned_target(settings, url_value):
    """解析并校验一次，返回 (钉 IP 的 URL, Host 头, SNI 主机名或 None)。

    调用方以返回 URL 发起请求并设置 Host 头；HTTPS 时通过 httpx
    extensions={"sni_hostname": sni} 保持原域名证书校验。
    """
    url, hostname, port = _parse(settings, url_value, allow_query=True)
    addresses = _resolve(hostname, port or (443 if url.scheme == "https" else 80))
    _check_addresses(settings, addresses)
    address = next((item for item in addresses if item.version == 4), addresses[0])
    host_part = f"[{address}]" if address.version == 6 else str(address)
    netloc = f"{host_part}:{port}" if port else host_part
    pinned = urlunsplit((url.scheme, netloc, url.path, url.query, ""))
    host_header = f"{hostname}:{port}" if port else hostname
    try:
        ipaddress.ip_address(hostname)
        sni = None
    except ValueError:
        sni = hostname if url.scheme == "https" else None
    return pinned, host_header, sni
