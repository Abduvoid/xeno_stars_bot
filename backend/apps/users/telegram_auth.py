"""Server-side validation of Telegram Mini App initData.
https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app
"""
import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl


class InitDataError(Exception):
    pass


def validate_init_data(init_data: str, bot_token: str, max_age: int = 3600, now: float | None = None) -> dict:
    if not init_data or not bot_token:
        raise InitDataError("missing data")
    parsed = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = parsed.pop("hash", None)
    if not received_hash:
        raise InitDataError("missing hash")
    check_string = "\n".join(f"{k}={v}" for k, v in sorted(parsed.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    calculated = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calculated, received_hash):
        raise InitDataError("bad signature")
    try:
        auth_date = int(parsed["auth_date"])
    except (KeyError, ValueError):
        raise InitDataError("bad auth_date")
    if (now if now is not None else time.time()) - auth_date > max_age:
        raise InitDataError("initData expired")
    try:
        user = json.loads(parsed["user"])
        int(user["id"])
    except (KeyError, ValueError, TypeError):
        raise InitDataError("bad user")
    return user
