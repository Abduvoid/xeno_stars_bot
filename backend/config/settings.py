import os
from pathlib import Path

import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent

# Local runs read the project-root .env; real environment variables (Docker, systemd) always win.
if os.environ.get("STARLY_NO_DOTENV") != "1":  # the test settings opt out
    try:
        from dotenv import load_dotenv
        load_dotenv(BASE_DIR.parent / ".env", override=False)
    except ImportError:
        pass


def env(key, default=None):
    return os.environ.get(key, default)


DEBUG = env("DJANGO_DEBUG", "0") == "1"
SECRET_KEY = env("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "insecure-dev-key"
    else:
        raise RuntimeError("DJANGO_SECRET_KEY must be set when DEBUG is off")

ALLOWED_HOSTS = [h for h in env("DJANGO_ALLOWED_HOSTS", "localhost").split(",") if h]

LOCAL_APPS = [
    "apps.users", "apps.wallet", "apps.payments", "apps.cards", "apps.stars",
    "apps.gifts", "apps.premium", "apps.orders", "apps.leaderboard", "apps.market",
    "apps.support", "apps.notifications", "apps.suppliers", "apps.dashboard",
]
INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "rest_framework", "corsheaders",
] + LOCAL_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [], "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.debug",
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]
WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {"default": dj_database_url.parse(
    env("DATABASE_URL", f"sqlite:///{BASE_DIR / 'db.sqlite3'}"), conn_max_age=60)}
DATABASES["default"]["ATOMIC_REQUESTS"] = True

REDIS_URL = env("REDIS_URL", "redis://localhost:6379/0")
CELERY_BROKER_URL = REDIS_URL
CELERY_TASK_ACKS_LATE = True
# Enqueueing happens inside web requests (after commit). If Redis is down the request must not hang:
# fail fast, log, and let the beat sweepers re-drive orders/notifications from the database.
# Task results are never read, so there is no result backend (it was the part that retried for ~30 s).
CELERY_TASK_IGNORE_RESULT = True
CELERY_TASK_PUBLISH_RETRY = False
CELERY_BROKER_CONNECTION_TIMEOUT = 2
CELERY_BROKER_TRANSPORT_OPTIONS = {"socket_connect_timeout": 2, "socket_timeout": 5, "max_retries": 0}
# Laptop mode (no Redis): tasks run inline right after the DB commit, and `manage.py run_local_worker`
# replaces celery beat for retries/sweeps. Never enable on a server that has a real worker.
CELERY_TASK_ALWAYS_EAGER = env("CELERY_EAGER", "0") == "1"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
     "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]
LANGUAGE_CODE = "en"
TIME_ZONE = "Asia/Tashkent"
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {"anon": "30/min", "user": "120/min"},
}

WEBAPP_URL = env("WEBAPP_URL", "")
CORS_ALLOWED_ORIGINS = [WEBAPP_URL] if WEBAPP_URL else []
CSRF_TRUSTED_ORIGINS = [WEBAPP_URL] if WEBAPP_URL else []

# Telegram / business config (secrets only from environment)
BOT_TOKEN = env("BOT_TOKEN", "")
ADMIN_TELEGRAM_ID = env("ADMIN_TELEGRAM_ID", "")
ADMIN_USERNAME = env("ADMIN_USERNAME", "aexar_tm")
ORDER_CHANNEL_ID = env("ORDER_CHANNEL_ID", "")
# Reserved for a real supplier adapter (none is wired yet; see apps/suppliers/registry.py).
FRAGMENTAPI_UZ_KEY = env("FRAGMENTAPI_UZ_KEY", "")
FRAGMENTAPI_UZ_BASE_URL = env("FRAGMENTAPI_UZ_BASE_URL", "https://fragment-api.uz/api/v1")
TGSUPERSTARS_API_KEY = env("TGSUPERSTARS_API_KEY", "")
TGSUPERSTARS_WEBHOOK_SECRET = env("TGSUPERSTARS_WEBHOOK_SECRET", "")
TGSUPERSTARS_BASE_URL = env("TGSUPERSTARS_BASE_URL", "https://pay.tgsuperstars.com/api/partner/v1")
SUPPLIER_API_URL = env("SUPPLIER_API_URL", "")
SUPPLIER_API_KEY = env("SUPPLIER_API_KEY", "")

if not DEBUG:
    SECURE_SSL_REDIRECT = env("DJANGO_SSL_REDIRECT", "1") == "1"
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000

# ---- Stage 2 additions ----
AUTH_USER_MODEL = "users.User"
MEDIA_ROOT = BASE_DIR / "media"  # receipts: private, never served by a public URL
API_TOKEN_MAX_AGE = 60 * 60 * 24
INITDATA_MAX_AGE = 60 * 60
REST_FRAMEWORK.update({
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.users.auth.SignedTokenAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "EXCEPTION_HANDLER": "apps.wallet.errors.service_exception_handler",
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.LimitOffsetPagination",
    "PAGE_SIZE": 50,
})

# ---- Stage 3 additions ----
BOT_API_SECRET = env("BOT_API_SECRET", "")      # shared secret: bot -> backend only
ORDER_CHANNEL_URL = env("ORDER_CHANNEL_URL", "")  # public t.me link, optional
REFERRAL_GOAL = max(1, int(env("REFERRAL_GOAL", "3")))  # invited friends who bought something, per reward gift

# Auto-confirm deposits from bank SMS forwarded by the card owner's Android phone (apps/payments/sms.py).
# Off unless BOTH a secret and the bank sender name(s) are set.
SMS_WEBHOOK_SECRET = env("SMS_WEBHOOK_SECRET", "")
SMS_SENDERS = [s.strip().lower() for s in env("SMS_SENDERS", "").split(",") if s.strip()]
SMS_AUTO_MAX = int(env("SMS_AUTO_MAX", "2000000"))  # bigger transfers always wait for an admin
SMS_MATCH_HOURS = int(env("SMS_MATCH_HOURS", "24"))  # an SMS only matches deposits created this recently
DEPOSIT_TTL_MINUTES = int(env("DEPOSIT_TTL_MINUTES", "10"))  # unpaid top-up requests expire after this

# ---- Stage 4 additions ----
CELERY_BEAT_SCHEDULE = {
    "sweep-orders": {"task": "apps.orders.tasks.sweep_orders_task", "schedule": 60.0},
    "check-supplier-balances": {"task": "apps.suppliers.tasks.check_supplier_balances_task", "schedule": 900.0},
    "sweep-notifications": {"task": "apps.notifications.tasks.sweep_notifications_task", "schedule": 60.0},
    "expire-deposits": {"task": "apps.payments.tasks.expire_deposits_task", "schedule": 30.0},
    "fill-order-costs": {"task": "apps.orders.tasks.fill_costs_task", "schedule": 60.0},
    "sweep-referral-rewards": {"task": "apps.users.tasks.sweep_referral_rewards_task", "schedule": 300.0},
}
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["resolve"] = "20/min"
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["preview"] = "60/min"

# ---- logging (secrets and card numbers are redacted from every record) ----
LOGGING = {
    "version": 1, "disable_existing_loggers": False,
    "filters": {"redact": {"()": "apps.dashboard.logging_filters.RedactFilter"}},
    "formatters": {"std": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "std", "filters": ["redact"]}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", "INFO")},
    "loggers": {"httpx": {"level": "WARNING"}, "httpcore": {"level": "WARNING"}},
}
