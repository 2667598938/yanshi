"""生产环境 AI 出口允许任意公网 HTTPS 服务商，同时阻止本机、内网和云元数据地址。"""

import ipaddress
import socket
from urllib.parse import urlsplit

from app.errors import ApiError

_LOCAL_SUFFIXES = (".localhost", ".local", ".internal")


def _address_is_private(hostname: str) -> bool:
    """解析域名并拒绝任一私网/保留地址，避免自定义域名绕过内网限制。"""
    if hostname == "localhost" or hostname.endswith(_LOCAL_SUFFIXES):
        return True
    try:
        addresses = [ipaddress.ip_address(hostname)]
    except ValueError:
        try:
            infos = socket.getaddrinfo(hostname, 443, type=socket.SOCK_STREAM)
        except socket.gaierror:
            raise ApiError(400, 40001, "AI服务地址无法解析") from None
        addresses = []
        for info in infos:
            raw = info[4][0].split("%", 1)[0]
            try:
                addresses.append(ipaddress.ip_address(raw))
            except ValueError:
                return True
        if not addresses:
            raise ApiError(400, 40001, "AI服务地址无法解析") from None
    return any(not address.is_global for address in addresses)


def validate_ai_base(settings, base):
    try:
        url = urlsplit(base)
        if (
            url.scheme not in ("https", "http")
            or not url.hostname
            or url.username
            or url.password
            or url.query
            or url.fragment
        ):
            raise ValueError()
        port = url.port
    except ValueError:
        raise ApiError(400, 40001, "AI服务地址格式无效") from None
    hostname = url.hostname.lower().rstrip(".")
    private = _address_is_private(hostname)
    if private and not (settings.environment != "production" and settings.ai_allow_private_hosts):
        raise ApiError(400, 40001, "AI服务地址不能指向本机或内网")
    if settings.environment == "production" and (url.scheme != "https" or port not in (None, 443)):
        raise ApiError(400, 40001, "生产环境仅支持公网 HTTPS 服务商地址")
    return base
