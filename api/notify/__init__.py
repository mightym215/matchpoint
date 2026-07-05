"""Email delivery abstraction. Every outbound email in the codebase goes
through `send_email` so a real provider (Resend/SMTP) can be dropped in here
later without changing any agent code. For now it just logs the send."""

import logging

logger = logging.getLogger("matchpoint.notify")


def send_email(to: str, subject: str, body: str) -> None:
    logger.info("Email queued to=%s subject=%r", to, subject)
