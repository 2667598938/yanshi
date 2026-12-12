"""Read a native stream from the ordinary wallet's already-selected TLS provider.

Same endpoint normalization, egress policy, credentials, TLS verification and
proxy as ordinary JSON. No caller-supplied target or automatic retry/fallback.
"""
import http.client
import json
import socket
import ssl
import time
from contextlib import contextmanager
from functools import partial
from io import BufferedReader, RawIOBase
from urllib.parse import urlsplit

from . import ai_providers as transport

_LIMIT = 128 * 1024


class _Reader(RawIOBase):
    def __init__(self, sock, deadline):
        self.sock = sock
        self.raw = sock.makefile("rb", buffering=0)
        self.deadline = deadline

    def readable(self):
        return True

    def readinto(self, buf):
        remaining = self.deadline() - time.monotonic()
        if remaining <= 0:
            raise TimeoutError
        self.sock.settimeout(remaining)
        return self.raw.readinto(buf)

    def close(self):
        self.raw.close()
        super().close()


class _Socket:
    def __init__(self, sock, deadline):
        self.sock, self.deadline = sock, deadline

    def makefile(self, mode):
        return BufferedReader(_Reader(self.sock, self.deadline))


def _response(sock, *, deadline, **kwargs):
    return http.client.HTTPResponse(_Socket(sock, deadline), **kwargs)


@contextmanager
def open_stream(provider, model, messages, max_output, deadline):
    if provider.anthropic:
        raise transport.ProviderError("upstream_protocol_error")
    url = urlsplit(transport.normalize_base_url(provider.base_url))
    client = transport.PinnedHTTPSConnection(
        url.hostname,
        timeout=min(12, max(.001, deadline()-time.monotonic())),
        context=ssl.create_default_context(),
        proxy=transport._proxy_address(provider.proxy_url),
    )
    client.response_class = partial(_response, deadline=deadline)
    try:
        payload = dict(model=model,messages=messages,max_tokens=max_output,stream=True,
                       stream_options={"include_usage":True})
        client.request("POST", url.path+"/chat/completions", body=json.dumps(payload).encode(),
                       headers={**provider.headers,"Accept":"text/event-stream","Accept-Encoding":"identity"})
        with client.getresponse() as res:
            if res.status!=200:
                if res.status==429: raise transport.ProviderError("upstream_rate_limited")
                if res.status in {408,504}: raise transport.ProviderError("upstream_timeout")
                raise transport.ProviderError("upstream_unavailable")
            if res.getheader("Content-Type","").split(";")[0].strip().lower()!="text/event-stream":
                raise transport.ProviderError("upstream_protocol_error")
            yield lambda:res.readline(_LIMIT+1)
    except socket.gaierror:
        raise transport.ProviderError("dns_failed") from None
    except TimeoutError:
        raise transport.ProviderError("upstream_timeout") from None
    except (http.client.HTTPException,OSError):
        raise transport.ProviderError("upstream_incomplete") from None
    finally:
        client.close()
