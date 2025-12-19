from pathlib import Path
import os
from celery.schedules import crontab
import pymysql

pymysql.install_as_MySQLdb()

BASE_DIR = Path(__file__).resolve().parent.parent

# ---------------------------
# ENVIRONMENT
# ---------------------------
from dotenv import load_dotenv
load_dotenv(BASE_DIR / ".env")

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY")
DEBUG = os.getenv("DJANGO_DEBUG", "False").lower() == "true"

ALLOWED_HOSTS = [
    "mesobequb.com",
    "www.mesobequb.com",
    "localhost",
    "127.0.0.1",
]

# ---------------------------
# APPLICATIONS
# ---------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",

    "daphne",
    "django_celery_beat",
    "django_crontab",

    "equb_app",
]

AUTH_USER_MODEL = "equb_app.AdminUser"

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "equb_project.urls"
WSGI_APPLICATION = "equb_project.wsgi.application"
ASGI_APPLICATION = "equb_project.asgi.application"

# ---------------------------
# DATABASE
# ---------------------------
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.mysql",
        "NAME": os.getenv("DB_NAME"),
        "USER": os.getenv("DB_USER"),
        "PASSWORD": os.getenv("DB_PASSWORD"),
        "HOST": os.getenv("DB_HOST"),
        "PORT": os.getenv("DB_PORT"),
        "OPTIONS": {
            "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
        },
    }
}

# ---------------------------
# CELERY
# ---------------------------
REDIS_URL = os.getenv("REDIS_URL")

CELERY_BROKER_URL = REDIS_URL
CELERY_RESULT_BACKEND = REDIS_URL

CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"

TIME_ZONE = "UTC"
USE_TZ = True
CELERY_TIMEZONE = TIME_ZONE

CELERY_BEAT_SCHEDULE = {
    "process-draws": {
        "task": "equb_app.tasks.process_draws",
        "schedule": 300.0,
    },
    "update-countdowns": {
        "task": "equb_app.tasks.update_countdowns",
        "schedule": 60.0,
    },
    "check-equb-activation": {
        "task": "equb_app.tasks.check_equb_activation",
        "schedule": 120.0,
    },
    "send-payment-reminders": {
        "task": "equb_app.tasks.send_payment_reminders",
        "schedule": 3600.0,
    },
}

# ---------------------------
# AFROMESSAGE
# ---------------------------
AFROMESSAGE_API_URL = os.getenv("AFROMESSAGE_API_URL")
AFROAPI_KEY = os.getenv("AFROAPI_KEY")
AFROMESSAGE_SENDER = os.getenv("AFROMESSAGE_SENDER")

# ---------------------------
# TEMPLATES
# ---------------------------
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "frontend_templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "equb_app.context_processors.admin_sidebar_stats",
            ],
        },
    }
]

# ---------------------------
# STATIC FILES
# ---------------------------
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "static"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
