import notify


def test_send_email_logs_when_no_provider_configured(monkeypatch, caplog):
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    monkeypatch.delenv("SMTP_HOST", raising=False)

    with caplog.at_level("INFO", logger="matchpoint.notify"):
        notify.send_email("mentee1@example.com", "Hello", "Body text")

    assert "no provider configured" in caplog.text
    assert "mentee1@example.com" in caplog.text


def test_send_email_uses_resend_when_api_key_set(monkeypatch):
    monkeypatch.setenv("RESEND_API_KEY", "test-key")
    monkeypatch.delenv("SMTP_HOST", raising=False)

    calls = []

    class FakeResponse:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_urlopen(req, timeout=10):
        calls.append(req)
        return FakeResponse()

    monkeypatch.setattr(notify.urllib_request, "urlopen", fake_urlopen)

    notify.send_email("mentee1@example.com", "Hello", "Body text")

    assert len(calls) == 1
    assert calls[0].full_url == "https://api.resend.com/emails"
    assert calls[0].headers["Authorization"] == "Bearer test-key"


def test_send_email_uses_smtp_when_host_set(monkeypatch):
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_USERNAME", "user")
    monkeypatch.setenv("SMTP_PASSWORD", "pass")

    sent = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=10):
            sent.append({"host": host, "port": port})

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def starttls(self):
            sent.append("starttls")

        def login(self, username, password):
            sent.append(("login", username, password))

        def send_message(self, msg):
            sent.append(("send", msg["To"], msg["Subject"]))

    monkeypatch.setattr(notify.smtplib, "SMTP", FakeSMTP)

    notify.send_email("mentee1@example.com", "Hello", "Body text")

    assert {"host": "smtp.example.com", "port": 587} in sent
    assert ("login", "user", "pass") in sent
    assert ("send", "mentee1@example.com", "Hello") in sent
