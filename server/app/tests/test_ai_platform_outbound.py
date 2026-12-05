"""Exercise real HTTPX/HTTP Core routing against a synthetic socket layer."""

import asyncio
import socket
import ssl

import httpcore
import httpx
import pytest

from app.services.outbound import platform_catalog_client

ORIGIN = "https://api.deepseek.com/v1"


def _answers(*addresses):
    return [
        (socket.AF_INET6 if ":" in address else socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 443))
        for address in addresses
    ]


def test_platform_http_targets_the_checked_ip_with_original_tls_and_host(monkeypatch):
    resolved = []
    connected = []
    tls = []
    written = []

    def resolve(host, port, **kwargs):
        resolved.append((host, port))
        return _answers("8.8.8.8")

    class Stream(httpcore.AsyncMockStream):
        async def start_tls(self, ssl_context, server_hostname=None, timeout=None):
            tls.append((server_hostname, ssl_context.check_hostname, ssl_context.verify_mode))
            return self

        async def write(self, buffer, timeout=None):
            written.append(buffer)

    async def connect(_, host, port, *args):
        connected.append((host, port))
        return Stream([b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n{}"])

    monkeypatch.setattr(socket, "getaddrinfo", resolve)
    monkeypatch.setattr(httpcore.AnyIOBackend, "connect_tcp", connect)

    async def read():
        async with platform_catalog_client(ORIGIN) as client:
            response = await client.get(ORIGIN + "/models")
            assert response.json() == {}

    asyncio.run(read())
    assert resolved == [("api.deepseek.com", 443)]
    assert connected == [("8.8.8.8", 443)]
    assert tls == [("api.deepseek.com", True, ssl.CERT_REQUIRED)]
    assert b"\r\nHost: api.deepseek.com\r\n" in b"".join(written)


@pytest.mark.parametrize("private", ["10.0.0.1", "fd00::1", "169.254.169.254"])
def test_platform_refuses_a_nonpublic_dns_answer_before_connecting(monkeypatch, private):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **kw: _answers("8.8.8.8", private))

    async def connect(*a, **kw):
        pytest.fail("A mixed DNS answer must never reach socket creation")

    monkeypatch.setattr(httpcore.AnyIOBackend, "connect_tcp", connect)

    async def read():
        async with platform_catalog_client(ORIGIN) as client:
            with pytest.raises(httpx.ConnectError):
                await client.get(ORIGIN + "/models")

    asyncio.run(read())


def test_platform_does_not_follow_redirects(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **kw: _answers("8.8.8.8"))
    connections = []

    async def connect(_, host, port, *args):
        connections.append((host, port))
        return httpcore.AsyncMockStream([
            b"HTTP/1.1 302 Found\r\nContent-Length: 0\r\nLocation: https://example.org/\r\n\r\n",
        ])

    monkeypatch.setattr(httpcore.AnyIOBackend, "connect_tcp", connect)

    async def read():
        async with platform_catalog_client(ORIGIN) as client:
            response = await client.get(ORIGIN + "/models")
            assert response.status_code == 302
            assert not response.history
            with pytest.raises(httpx.ConnectError):
                await client.get("https://example.org/")

    asyncio.run(read())
    assert connections == [("8.8.8.8", 443)]
