import logging
import re

_PATTERNS = [
    (re.compile(r"(?<![0-9])\d{5,}:[A-Za-z0-9_-]{8,}"), "[BOT_TOKEN]"),            # Telegram bot tokens
    (re.compile(r"\b(?:\d[ -]?){15}\d\b"), "[CARD]"),                          # 16-digit card numbers
    (re.compile(r"(?i)bearer\s+[A-Za-z0-9._:~+/=-]+"), "Bearer [REDACTED]"),   # API tokens
]


def redact(text: str) -> str:
    for rx, repl in _PATTERNS:
        text = rx.sub(repl, text)
    return text


class RedactFilter(logging.Filter):
    """Last line of defence: secrets/card numbers that slip into a log message are masked before output."""

    def filter(self, record):
        try:
            record.msg, record.args = redact(record.getMessage()), ()
        except Exception:
            pass
        return True
