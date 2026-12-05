"""生产环境 AI 出口允许任意公网 HTTPS 服务商，同时阻止本机、内网和云元数据地址。"""
import asyncio
import ipaddress
import socket
from contextlib import asynccontextmanager, contextmanager
from contextvars import ContextVar
from urllib.parse import urlsplit

import httpcore
import httpx

from ..errors import ApiError

_LOCAL_SUFFIXES = ('.localhost', '.local', '.internal')
_MODEL_ORIGIN = ContextVar('ai_model_origin', default=None)
_IPV6_TRANSITION_NETWORKS = (
    ipaddress.ip_network('64:ff9b::/96'),    # NAT64
    ipaddress.ip_network('64:ff9b:1::/48'),  # Local-use NAT64
    ipaddress.ip_network('2002::/16'),       # 6to4
    ipaddress.ip_network('2001::/32'),       # Teredo
)


def _public_ip(value):
    if '%' in value:
        return None
    address = ipaddress.ip_address(value)
    if isinstance(address, ipaddress.IPv6Address):
        if any(address in network for network in _IPV6_TRANSITION_NETWORKS):
            return None
        address = address.ipv4_mapped or address
    if not address.is_global or address.is_multicast or address.is_reserved:
        return None
    return str(address)


async def _resolve_target(host, port, allow_private=False):
    hostname = host.rstrip('.').lower()
    if not allow_private and (hostname == 'localhost' or hostname.endswith(_LOCAL_SUFFIXES)):
        raise httpcore.ConnectError('AI 服务地址不是公网地址')
    try:
        infos = await asyncio.to_thread(socket.getaddrinfo, host, port, type=socket.SOCK_STREAM)
        addresses = [
            str(ipaddress.ip_address(info[4][0])) if allow_private else _public_ip(info[4][0])
            for info in infos
        ]
    except (OSError, ValueError):
        raise httpcore.ConnectError('AI 服务地址无法解析') from None
    if not addresses or any(address is None for address in addresses):
        raise httpcore.ConnectError('AI 服务地址不是公网地址')
    return tuple(dict.fromkeys(addresses))


class _PinnedNetwork(httpcore.AnyIOBackend):
    def __init__(self, allow_private):
        self.allow_private = allow_private

    async def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        try:
            async with asyncio.timeout(timeout):
                addresses = await _resolve_target(host, port, self.allow_private)
                for address in addresses:
                    try:
                        return await super().connect_tcp(
                            address, port, timeout, local_address, socket_options
                        )
                    except httpcore.ConnectError:
                        continue
        except TimeoutError:
            raise httpcore.ConnectTimeout('AI 服务连接超时') from None
        raise httpcore.ConnectError('AI 服务连接失败')


class _OriginTransport(httpx.AsyncHTTPTransport):
    def __init__(self, origin, *, allow_private=False):
        super().__init__(trust_env=False, limits=httpx.Limits(
            max_connections=1, max_keepalive_connections=1
        ))
        self.origin = origin
        # The locked HTTPX transport delegates socket creation to HTTP Core.
        # Keep the original URL for TLS/SNI and send only DNS-checked IPs to the network backend.
        self._pool._network_backend = _PinnedNetwork(allow_private)

    async def handle_async_request(self, request):
        url = request.url
        if _origin(url) != self.origin:
            raise httpx.ConnectError('AI 请求目标与已登记的连接不一致', request=request)
        return await super().handle_async_request(request)


def _origin(url):
    return url.scheme, url.host, url.port or (443 if url.scheme == 'https' else 80)


def platform_catalog_client(base_url):
    """Open a client for a reviewed platform endpoint with DNS-bound HTTPS connections."""
    endpoint = httpx.URL(base_url)
    if endpoint.scheme != 'https' or not endpoint.host or endpoint.port not in (None, 443):
        raise ApiError(400, 40001, '平台连接仅支持已登记的 HTTPS 服务地址')
    return httpx.AsyncClient(
        transport=_OriginTransport(_origin(endpoint)),
        follow_redirects=False,
        trust_env=False,
        timeout=httpx.Timeout(8, connect=5),
    )


@contextmanager
def model_egress(settings, base_url):
    """Bind provider calls in this execution context to the selected origin."""
    endpoint = httpx.URL(base_url)
    production = settings.environment == 'production'
    if not endpoint.host or endpoint.scheme not in ('http', 'https') or (
        production and (endpoint.scheme != 'https' or endpoint.port not in (None, 443))
    ):
        raise ApiError(400, 40001, 'AI 服务地址不允许出站访问')
    token = _MODEL_ORIGIN.set((_origin(endpoint), not production and settings.ai_allow_private_hosts))
    try:
        yield
    finally:
        _MODEL_ORIGIN.reset(token)


@asynccontextmanager
async def model_http_client(timeout):
    binding = _MODEL_ORIGIN.get()
    options = {}
    if binding is not None:
        origin, allow_private = binding
        options['transport'] = _OriginTransport(origin, allow_private=allow_private)
    async with httpx.AsyncClient(timeout=timeout, trust_env=False, follow_redirects=False, **options) as client:
        yield client


def _address_is_private(hostname: str) -> bool:
    """解析域名并拒绝任一私网/保留地址，避免自定义域名绕过内网限制。"""
    if hostname == 'localhost' or hostname.endswith(_LOCAL_SUFFIXES):
        return True
    try:
        addresses = [ipaddress.ip_address(hostname)]
    except ValueError:
        try:
            infos = socket.getaddrinfo(hostname, 443, type=socket.SOCK_STREAM)
        except socket.gaierror:
            raise ApiError(400, 40001, 'AI服务地址无法解析') from None
        addresses = []
        for info in infos:
            raw = info[4][0].split('%', 1)[0]
            try:
                addresses.append(ipaddress.ip_address(raw))
            except ValueError:
                return True
        if not addresses:
            raise ApiError(400, 40001, 'AI服务地址无法解析')
    return any(_public_ip(str(address)) is None for address in addresses)


def validate_ai_base(settings, base):
    try:
        url = urlsplit(base)
        if url.scheme not in ('https', 'http') or not url.hostname or url.username or url.password or url.query or url.fragment:
            raise ValueError()
        port = url.port
    except ValueError:
        raise ApiError(400, 40001, 'AI服务地址格式无效') from None
    hostname = url.hostname.lower().rstrip('.')
    private = _address_is_private(hostname)
    if private and not (settings.environment != 'production' and settings.ai_allow_private_hosts):
        raise ApiError(400, 40001, 'AI服务地址不能指向本机或内网')
    if settings.environment == 'production':
        if url.scheme != 'https' or port not in (None, 443):
            raise ApiError(400, 40001, '生产环境仅支持公网 HTTPS 服务商地址')
    return base
