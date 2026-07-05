"""Email delivery abstraction. Every outbound email in the codebase goes
through `send_email` so agent code never needs to know which provider is
configured (and a Slack notifier could be dropped in beside it later).

Provider is picked by env config at call time:
- RESEND_API_KEY set -> Resend HTTP API
- SMTP_HOST set -> SMTP
- neither -> log only (safe default for local dev / CI)
"""

import json
import logging
import os
import smtplib
from email.mime.text import MIMEText
from urllib import request as urllib_request

logger = logging.getLogger("matchpoint.notify")

DEFAULT_FROM = "MatchPoint <no-reply@matchpoint.dev>"


def send_email(to: str, subject: str, body: str) -> None:
    if os.getenv("RESEND_API_KEY"):
        _send_via_resend(to, subject, body)
    elif os.getenv("SMTP_HOST"):
        _send_via_smtp(to, subject, body)
    else:
        logger.info("Email queued (no provider configured) to=%s subject=%r", to, subject)


def _send_via_resend(to: str, subject: str, body: str) -> None:
    payload = json.dumps(
        {
            "from": os.getenv("EMAIL_FROM", DEFAULT_FROM),
            "to": [to],
            "subject": subject,
            "text": body,
        }
    ).encode()
    req = urllib_request.Request(
        "https://api.resend.com/emails",
        data=payload,
        headers={
            "Authorization": f"Bearer {os.environ['RESEND_API_KEY']}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib_request.urlopen(req, timeout=10) as resp:
        logger.info("Email sent via Resend to=%s status=%s", to, resp.status)


def _send_via_smtp(to: str, subject: str, body: str) -> None:
    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = os.getenv("EMAIL_FROM", DEFAULT_FROM)
    msg["To"] = to

    host = os.environ["SMTP_HOST"]
    port = int(os.getenv("SMTP_PORT", "587"))
    username = os.getenv("SMTP_USERNAME")
    password = os.getenv("SMTP_PASSWORD")

    with smtplib.SMTP(host, port, timeout=10) as server:
        server.starttls()
        if username and password:
            server.login(username, password)
        server.send_message(msg)
    logger.info("Email sent via SMTP to=%s", to)
