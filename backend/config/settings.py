"""
FleetDesk settings.

Every secret or environment-specific value is read from environment variables
(loaded from the `.env` file at the repo root when it exists). Nothing secret
is written in this file.
"""
from datetime import timedelta
from pathlib import Path

import dj_database_url
import environ

BASE_DIR = Path(__file__).resolve().parent.parent  # .../backend
REPO_ROOT = BASE_DIR.parent

env = environ.Env()
# Load ../.env if present (local runs). In Docker and CI, variables come from
# the environment directly, and those win over the file.
environ.Env.read_env(REPO_ROOT / ".env", overwrite=False)

# --- Core ---------------------------------------------------------------
SECRET_KEY = env("DJANGO_SECRET_KEY")  # no default: fail loudly if missing
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1", "backend"])

INSTALLED_APPS = [
    "daphne",  # must be first: makes `runserver` serve ASGI (needed for WebSockets)
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "channels",
    "core",
    "accounts",
    "devices",
    "tickets",
    "alerts",
]

# Use our own User model (with a `role` field) instead of Django's default.
AUTH_USER_MODEL = "accounts.User"

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# --- Database -----------------------------------------------------------
# DATABASE_URL looks like postgres://user:password@host:5432/dbname.
# Without it we fall back to a local SQLite file, handy for quick experiments.
DATABASES = {
    "default": dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=60,
    )
}

# --- Redis / Channels ---------------------------------------------------
REDIS_URL = env("REDIS_URL", default="redis://localhost:6379/0")

CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        "CONFIG": {"hosts": [REDIS_URL]},
    }
}

# --- Django REST Framework ----------------------------------------------
REST_FRAMEWORK = {
    # Secure by default: every endpoint needs a logged-in user unless the
    # view explicitly says otherwise (like the health check).
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_AUTHENTICATION_CLASSES": [
        # The Vue app sends "Authorization: Bearer <token>".
        "rest_framework_simplejwt.authentication.JWTAuthentication",
        # Lets you click around the browsable API after logging into /admin/.
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.ScopedRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {
        "login": env("LOGIN_RATE_LIMIT", default="10/minute"),
        # Per IP: enrollment is rare, so a low limit makes token guessing pointless.
        "agent_enroll": env("AGENT_ENROLL_RATE_LIMIT", default="30/minute"),
        # Per device: normal is 2/minute (every 30s); this leaves room for retries.
        "agent_checkin": env("AGENT_CHECKIN_RATE_LIMIT", default="10/minute"),
    },
}

# --- Agents -------------------------------------------------------------
# Sent to agents so the server can change how often they report.
AGENT_CHECKIN_INTERVAL_SECONDS = env.int("AGENT_CHECKIN_INTERVAL_SECONDS", default=30)

# --- Web app address ----------------------------------------------------
# Used to build links that leave the API, e.g. the URL inside QR code labels.
FRONTEND_URL = env("FRONTEND_URL", default="http://localhost:5173")

# --- Device health (green / yellow / red) -------------------------------
# Percentages: a device turns yellow/red when a value is AT or ABOVE the number.
HEALTH_THRESHOLDS = {
    "cpu_warn": env.float("HEALTH_CPU_WARN", default=85),
    "ram_warn": env.float("HEALTH_RAM_WARN", default=90),
    "disk_warn": env.float("HEALTH_DISK_WARN", default=80),
    "disk_critical": env.float("HEALTH_DISK_CRITICAL", default=90),
    # Red if no check-in for this long (4 missed check-ins at 30s each).
    "offline_after_seconds": env.int("HEALTH_OFFLINE_AFTER_SECONDS", default=120),
    # Yellow when no operating-system update was installed for longer than this.
    "update_max_days": env.int("HEALTH_UPDATE_MAX_DAYS", default=30),
}

# --- Helpdesk SLA targets (hours to resolve, per priority) ---------------
# Counted in calendar hours (24/7). Business hours are a possible next step.
TICKET_SLA_HOURS = {
    "p1": env.float("SLA_P1_HOURS", default=4),
    "p2": env.float("SLA_P2_HOURS", default=8),
    "p3": env.float("SLA_P3_HOURS", default=24),
    "p4": env.float("SLA_P4_HOURS", default=72),
}

# Health reports older than this are deleted (once an hour, by the scheduler).
# 50 devices send ~144,000 reports a day; the history chart shows at most 7 days.
SNAPSHOT_RETENTION_DAYS = env.int("SNAPSHOT_RETENTION_DAYS", default=30)

# How often the scheduler looks for devices that went silent.
SCHEDULER_INTERVAL_SECONDS = env.int("SCHEDULER_INTERVAL_SECONDS", default=60)

# A dashboard WebSocket must log in within this many seconds or it's closed.
DASHBOARD_WS_AUTH_TIMEOUT_SECONDS = env.float("DASHBOARD_WS_AUTH_TIMEOUT_SECONDS", default=5)

# --- JWT login tokens ---------------------------------------------------
SIMPLE_JWT = {
    # Short-lived access token: if it leaks, it stops working quickly.
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    # Longer refresh token, used to get a new access token without re-typing the password.
    "REFRESH_TOKEN_LIFETIME": timedelta(days=1),
    "ROTATE_REFRESH_TOKENS": True,
    "UPDATE_LAST_LOGIN": True,
}

# --- Passwords ----------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- Internationalisation -----------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

# --- Static files -------------------------------------------------------
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
