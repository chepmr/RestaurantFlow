from pathlib import Path

import environ
from django.core.exceptions import ImproperlyConfigured
from django.core.management.utils import get_random_secret_key

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Environment variables are read from the process environment first and
# from an optional .env file in the project root (see .env.example).
env = environ.Env()
environ.Env.read_env(BASE_DIR / '.env')


def env_list(name, default):
    # django-environ keeps spaces after commas, so "a.com, b.com" would yield
    # " b.com" and Django would reject that host.
    return [item.strip() for item in env.list(name, default=default) if item.strip()]


# Core settings
# https://docs.djangoproject.com/en/6.1/howto/deployment/checklist/

DEBUG = env.bool('DEBUG', default=True)

SECRET_KEY = env('SECRET_KEY', default=None)

if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured('SECRET_KEY must be set when DEBUG is False.')
    # Local development only: a temporary key so the project runs out of the box.
    SECRET_KEY = get_random_secret_key()

ALLOWED_HOSTS = env_list('ALLOWED_HOSTS', default=['127.0.0.1', 'localhost'])

CSRF_TRUSTED_ORIGINS = env_list('CSRF_TRUSTED_ORIGINS', default=[])


PROJECT_APPS = [
    'project_apps.accounts',
    'project_apps.menu',
    'project_apps.reservations',
    'project_apps.orders',
    'project_apps.reviews',
    'project_apps.common',
    'project_apps.api',
]

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'rest_framework.authtoken',
] + PROJECT_APPS

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'restaurant_op_system.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'restaurant_op_system.wsgi.application'


# Database
# PostgreSQL is configured through DATABASE_URL, e.g.
# postgres://USER:PASSWORD@HOST:5432/NAME
# When DATABASE_URL is missing or empty the project falls back to a local
# SQLite file (env.db() alone would turn an empty value into a config
# without an ENGINE).

DATABASE_URL = env('DATABASE_URL', default='') or f"sqlite:///{BASE_DIR / 'db.sqlite3'}"

DATABASES = {
    'default': env.db_url_config(DATABASE_URL),
}
DATABASES['default']['CONN_MAX_AGE'] = 60
DATABASES['default']['CONN_HEALTH_CHECKS'] = True


# Authentication

AUTH_USER_MODEL = 'accounts.AppUser'

LOGIN_URL = 'login'
LOGIN_REDIRECT_URL = 'home'
LOGOUT_REDIRECT_URL = 'home'


# REST API
# https://www.django-rest-framework.org/api-guide/settings/

REST_FRAMEWORK = {
    # Token first, so a request without credentials gets 401 with a
    # WWW-Authenticate header instead of 403.
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework.authentication.TokenAuthentication',
        'rest_framework.authentication.SessionAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 10,
}


# Password validation
# https://docs.djangoproject.com/en/6.1/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# Internationalization
# https://docs.djangoproject.com/en/6.1/topics/i18n/

LANGUAGE_CODE = 'en-us'

TIME_ZONE = 'Europe/Sofia'

USE_I18N = True

USE_TZ = True


# Static files (served by WhiteNoise) and user-uploaded media
# https://docs.djangoproject.com/en/6.1/howto/static-files/

STATIC_URL = 'static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'

MEDIA_URL = 'media/'
MEDIA_ROOT = BASE_DIR / 'media'

# Uploads go to Amazon S3 when a bucket is configured, otherwise to MEDIA_ROOT.
AWS_STORAGE_BUCKET_NAME = env('AWS_STORAGE_BUCKET_NAME', default='')

STORAGES = {
    'default': {
        'BACKEND': (
            'storages.backends.s3.S3Storage'
            if AWS_STORAGE_BUCKET_NAME
            else 'django.core.files.storage.FileSystemStorage'
        ),
    },
    'staticfiles': {
        # Hashed, compressed file names in production; plain storage while
        # developing so collectstatic is not required for runserver or tests.
        'BACKEND': (
            'django.contrib.staticfiles.storage.StaticFilesStorage'
            if DEBUG
            else 'whitenoise.storage.CompressedManifestStaticFilesStorage'
        ),
    },
}

if AWS_STORAGE_BUCKET_NAME:
    # https://django-storages.readthedocs.io/en/latest/backends/amazon-S3.html
    # boto3 finds the credentials itself: the EC2 instance role in production,
    # or AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY in the environment.
    AWS_S3_REGION_NAME = env('AWS_S3_REGION_NAME')
    # Without this, signed URLs point at the global s3.amazonaws.com host,
    # which rejects them for buckets outside us-east-1.
    AWS_S3_ADDRESSING_STYLE = 'virtual'
    # The bucket stays private; pages link to uploads with signed URLs that expire.
    AWS_QUERYSTRING_AUTH = True
    AWS_S3_FILE_OVERWRITE = False


# Email
# https://docs.djangoproject.com/en/6.1/topics/email/#topic-email-configuration

smtp_backend = 'django.core.mail.backends.smtp.EmailBackend'

# Console output while developing, SMTP in production.
email_backend = env(
    'EMAIL_BACKEND',
    default='django.core.mail.backends.console.EmailBackend' if DEBUG else smtp_backend,
)

MAILERS = {
    'default': {
        'BACKEND': email_backend,
    },
}

if email_backend == smtp_backend:
    MAILERS['default']['OPTIONS'] = {
        'host': env('EMAIL_HOST', default='localhost'),
        'port': env.int('EMAIL_PORT', default=587),
        'username': env('EMAIL_HOST_USER', default=''),
        'password': env('EMAIL_HOST_PASSWORD', default=''),
        'use_tls': env.bool('EMAIL_USE_TLS', default=True),
        # Seconds; a stuck SMTP server must not block a Celery worker for long.
        'timeout': 10,
    }

DEFAULT_FROM_EMAIL = env('DEFAULT_FROM_EMAIL', default='RestaurantFlow <noreply@localhost>')


# Background tasks (Celery with Redis as the broker)
# https://docs.celeryq.dev/en/stable/django/first-steps-with-django.html

CELERY_BROKER_URL = env('REDIS_URL', default='redis://localhost:6379/0')
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_TIMEZONE = TIME_ZONE

CELERY_BEAT_SCHEDULE = {
    'complete-past-reservations': {
        'task': 'project_apps.reservations.tasks.complete_past_reservations',
        'schedule': 15 * 60,  # seconds
    },
}


# Security
# https://docs.djangoproject.com/en/6.1/ref/settings/#security

SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'same-origin'
X_FRAME_OPTIONS = 'DENY'

if not DEBUG:
    # In production HTTPS is terminated by a reverse proxy, which reports the
    # original scheme in X-Forwarded-Proto.
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_SSL_REDIRECT = env.bool('SECURE_SSL_REDIRECT', default=True)
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = env.int('SECURE_HSTS_SECONDS', default=3600)


# Logging
# Django's default configuration prints to the console only when DEBUG is
# True; this keeps production errors visible in the server logs.

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'simple': {
            'format': '[{asctime}] {levelname} {name}: {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'simple',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': 'INFO',
    },
}
