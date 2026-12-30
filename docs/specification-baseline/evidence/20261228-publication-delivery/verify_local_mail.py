"""Local TLS mail sink. Only synthetic messages, temporary trust and a loopback listener."""

import socket
import ssl
import subprocess
from datetime import timedelta
from email import policy
from email.parser import BytesParser

from aiosmtpd.controller import Controller
from app.models import EmailJob, User
from app.services.maintenance import deliver_email_jobs
from app.services.messages import create_message
from app.tests.test_entitlements_jobs import setup_user
from app.time import utcnow
from sqlalchemy import select

pytest_plugins = ["app.tests.conftest"]


def test_local_retry_and_one_delivery(client, tmp_path, monkeypatch):
    _, member, _ = setup_user(client)
    sessions = client.app.state.session_factory
    settings = client.app.state.settings
    received = []

    class Sink:
        attempts = 0

        async def handle_DATA(self, server, session, envelope):
            self.attempts += 1
            if self.attempts == 1:
                return "451 Retry later"
            received.append(
                BytesParser(policy=policy.default).parsebytes(envelope.content)
            )
            return "250 OK"

    cert, key = tmp_path / "local.crt", tmp_path / "local.key"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "1",
            "-subj",
            "/CN=localhost",
            "-addext",
            "subjectAltName=IP:127.0.0.1",
            "-keyout",
            str(key),
            "-out",
            str(cert),
        ],
        check=True,
        stderr=subprocess.DEVNULL,
    )
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    monkeypatch.setenv("SSL_CERT_FILE", str(cert))
    host = "127.0.0.1"
    with socket.socket() as listener:
        listener.bind((host, 0))
        port = listener.getsockname()[1]
    sink = Sink()
    controller = Controller(
        sink, hostname=host, port=port, ssl_context=context, ready_timeout=10
    )
    settings.smtp_host = host
    settings.smtp_port = port
    settings.smtp_user = settings.smtp_password = ""
    settings.smtp_from = "no-reply@example.invalid"
    with sessions() as db:
        user = db.get(User, member["id"])
        create_message(
            db,
            user,
            "system",
            "处理进度",
            "第一批学习资料已发放",
            email=True,
            settings=settings,
        )
        db.commit()
        jid = db.scalar(
            select(EmailJob.id).where(EmailJob.subject.contains("处理进度"))
        )
    controller.start()
    try:
        deliver_email_jobs(sessions, settings)
        with sessions() as db:
            job = db.get(EmailJob, jid)
            assert job.status == "retry" and job.attempts == 1 and not received
            job.next_attempt_at = utcnow() - timedelta(seconds=1)
            db.commit()
        deliver_email_jobs(sessions, settings)
        deliver_email_jobs(sessions, settings)
        with sessions() as db:
            job = db.get(EmailJob, jid)
            assert job.status == "sent" and job.attempts == 2
            assert sink.attempts == 2 and len(received) == 1
            assert str(received[0]["To"]) == job.recipient
            assert str(received[0]["Subject"]) == job.subject
            assert received[0].get_content().strip() == "第一批学习资料已发放"
    finally:
        controller.stop()
