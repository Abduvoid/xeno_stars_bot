import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Config:
    bot_token: str
    backend_url: str
    bot_api_secret: str
    webapp_url: str
    admin_id: int
    admin_username: str
    redis_url: str


def load_config() -> Config:
    token = os.environ.get("BOT_TOKEN", "")
    secret = os.environ.get("BOT_API_SECRET", "")
    if not token or not secret:
        raise SystemExit("BOT_TOKEN and BOT_API_SECRET must be set")
    return Config(
        bot_token=token,
        backend_url=os.environ.get("BACKEND_URL", "http://localhost:8000").rstrip("/"),
        bot_api_secret=secret,
        webapp_url=os.environ.get("WEBAPP_URL", "").rstrip("/"),
        admin_id=int(os.environ.get("ADMIN_TELEGRAM_ID") or 0),
        admin_username=os.environ.get("ADMIN_USERNAME", "aexar_tm"),
        redis_url=os.environ.get("REDIS_URL", ""),
    )
