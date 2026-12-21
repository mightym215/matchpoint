"""Checks on model written text before it can be emailed to anyone.

The prompts already ask for plain, friendly text. A prompt is a request, so
these checks are what actually keeps links and empty messages out of inboxes.
"""

import re
from typing import Annotated

from pydantic import AfterValidator

MAX_LENGTH = 1500

_LINK_OR_MARKUP = re.compile(r"https?://|www\.|\b[\w.-]+@[\w-]+\.\w+|<\w+[^>]*>", re.IGNORECASE)


def check_plain_text(value: str) -> str:
    text = value.strip()
    if not text:
        raise ValueError("draft text is empty")
    if len(text) > MAX_LENGTH:
        raise ValueError(f"draft text is longer than {MAX_LENGTH} characters")
    if _LINK_OR_MARKUP.search(text):
        raise ValueError("draft text contains a link, an email address, or markup")
    return text


# Use this for any field a model writes and a person will read in an email.
PlainText = Annotated[str, AfterValidator(check_plain_text)]
