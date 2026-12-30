"""Exercise boto3 over loopback HTTP only. No provider credentials or external services.

This byte store checks the transport and object lifecycle, not provider signature
validation, permissions or durability.
"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import parse_qs, urlsplit

import boto3
import httpx
import pytest
from botocore.config import Config

from app.services.image_storage import KEY_RE, ImageStorage
from app.tests.test_attachment_recovery import check_exit_before_commit
from app.tests.test_attachment_retention import ROOT, check_business_references


def use_loopback(settings, port, patch):
    assert settings.environment == "test" and 1024 <= port <= 65535
    patch.setattr(settings, "image_storage", "qiniu")
    patch.setattr(settings, "qiniu_access_key", "fixture")
    patch.setattr(settings, "qiniu_secret_key", "fixture")
    patch.setattr(settings, "qiniu_bucket", "synthetic")
    patch.setattr(settings, "qiniu_s3_region", "us-east-1")
    patch.setenv("AWS_EC2_METADATA_DISABLED", "true")
    create_client = boto3.session.Session.client

    def client(session, service_name, **kwargs):
        assert service_name == "s3"
        assert kwargs["endpoint_url"] == "https://s3.us-east-1.qiniucs.com"
        kwargs["endpoint_url"] = f"http://127.0.0.1:{port}"
        kwargs["config"] = kwargs["config"].merge(
            Config(proxies={}, connect_timeout=3, read_timeout=5)
        )
        return create_client(session, service_name, **kwargs)

    patch.setattr(boto3.session.Session, "client", client)


@pytest.fixture
def bucket(client, tmp_path, monkeypatch):
    root = tmp_path / "loopback-bucket"

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass  # Do not log signed URLs.

        def request_path(self):
            path = urlsplit(self.path).path
            prefix = "/synthetic/"
            assert path.startswith(prefix)
            key = path[len(prefix) :]
            assert KEY_RE.fullmatch(key)
            return root / key

        def respond(self, status, data=b""):
            self.send_response(status)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            if data:
                self.wfile.write(data)

        def do_PUT(self):
            dest = self.request_path()
            assert self.headers["Content-Type"] == "image/jpeg"
            size = int(self.headers["Content-Length"])
            content = self.rfile.read(size)
            assert len(content) == size and content.startswith(b"\xff\xd8")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(content)
            self.respond(200)

        def do_GET(self):
            path = self.request_path()
            if path.is_file():
                self.respond(200, path.read_bytes())
            else:
                self.respond(404)

        def do_DELETE(self):
            self.request_path().unlink(missing_ok=True)
            self.respond(204)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        port = server.server_port
        use_loopback(client.app.state.settings, port, monkeypatch)
        thread = Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        try:
            yield root, port
        finally:
            server.shutdown()
            thread.join(timeout=5)
            assert not thread.is_alive()


def test_loopback_exit_before_commit(client, monkeypatch, bucket):
    root, port = bucket
    check_exit_before_commit(client, monkeypatch, root, port=port)


@pytest.mark.parametrize("action", ["delete", "reclaim"])
def test_loopback_business_references(client, bucket, action):
    root, port = bucket
    storage = ImageStorage(client.app.state.settings)

    def signed_view(client, headers, key):
        response = client.get(
            ROOT + "/view", headers=headers, params={"key": key}, follow_redirects=False
        )
        if response.status_code != 302:
            assert response.status_code == 404
            return response
        location = response.headers["location"]
        parsed = urlsplit(location)
        assert (parsed.scheme, parsed.netloc, parsed.path) == (
            "http",
            f"127.0.0.1:{port}",
            "/synthetic/" + key,
        )
        assert parse_qs(parsed.query)["X-Amz-Signature"]
        blob = httpx.get(location, follow_redirects=False, trust_env=False)
        assert blob.status_code == 200 and blob.content == storage.read_private(key)
        return blob

    check_business_references(client, action, root, signed_view)
    assert len(list(root.rglob("*.jpg"))) == 3
