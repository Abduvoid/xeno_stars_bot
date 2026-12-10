import os, tempfile
import os as _os
import dj_database_url as _dj_database_url
os.environ["STARLY_NO_DOTENV"] = "1"
os.environ.setdefault("DJANGO_SECRET_KEY", "test-secret")
os.environ.pop("DATABASE_URL", None)
os.environ["BOT_TOKEN"] = "123456:TEST-TOKEN"
os.environ["ADMIN_TELEGRAM_ID"] = "999"
os.environ["BOT_API_SECRET"] = "test-bot-secret"
from .settings import *  # noqa

DEBUG = False
SECURE_SSL_REDIRECT = False
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
SECURE_HSTS_SECONDS = 0
_pg = _os.environ.get("TEST_DATABASE_URL")  # set to run the whole suite on PostgreSQL
DATABASES = ({"default": _dj_database_url.parse(_pg)} if _pg
             else {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}})
REST_FRAMEWORK = {**REST_FRAMEWORK, "DEFAULT_THROTTLE_RATES": {"anon": "100000/min", "user": "100000/min"}}
MEDIA_ROOT = tempfile.mkdtemp(prefix="starly-test-media-")
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
REST_FRAMEWORK = {**REST_FRAMEWORK, "DEFAULT_THROTTLE_RATES": {**REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"], "resolve": "100000/min"}}
CELERY_BROKER_URL = "memory://"
