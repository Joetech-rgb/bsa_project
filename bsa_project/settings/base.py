"""
Base settings shared across all environments.
All environment-specific values are injected via django-environ / .env file.
Never put secrets here.
"""
import environ
from pathlib import Path

# --- Environment ---
env = environ.Env(
    DEBUG=(bool, False),
    ALLOWED_HOSTS=(list, []),
    SECURE_SSL_REDIRECT=(bool, False),
)

BASE_DIR = Path(__file__).resolve().parent.parent.parent
environ.Env.read_env(BASE_DIR / '.env')

# --- Security ---
SECRET_KEY = env('SECRET_KEY')
DEBUG = env('DEBUG')
ALLOWED_HOSTS = env('ALLOWED_HOSTS')

# --- Application ---
DJANGO_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.humanize',
]

THIRD_PARTY_APPS = [
    'whitenoise.runserver_nostatic',
]

BSA_APPS = [
    'apps.core',
    'apps.accounts',
    'apps.shipments',
    'apps.admin_panel',
    'apps.agents',
    'apps.warehouse',
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + BSA_APPS

# --- Middleware ---
MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'apps.core.middleware.RequestTimingMiddleware',
    'apps.core.middleware.RoleAccessMiddleware',
]

# --- URL / WSGI / ASGI ---
ROOT_URLCONF = 'bsa_project.urls'
WSGI_APPLICATION = 'bsa_project.wsgi.application'
ASGI_APPLICATION = 'bsa_project.asgi.application'

# --- Templates ---
TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'apps.agents.context_processors.agent_pending_receipts',
                'apps.core.context_processors.bsa_settings',
                'apps.core.context_processors.manifest_badge',
                'apps.core.context_processors.notifications',
                'apps.core.context_processors.active_nav',
            ],
        },
    },
]

# --- Database ---
DATABASES = {
    'default': env.db('DATABASE_URL', default='sqlite:///db.sqlite3')
}
DATABASES['default']['ATOMIC_REQUESTS'] = True
DATABASES['default']['CONN_MAX_AGE'] = env.int('DB_CONN_MAX_AGE', default=60)

# --- Auth ---
AUTH_USER_MODEL = 'accounts.CustomUser'

# Custom backend so confirm_login_allowed() can show a specific
# "account deactivated" message instead of Django's generic
# invalid-credentials error for is_active=False users. See
# apps/accounts/backends.py for details.
AUTHENTICATION_BACKENDS = ['apps.accounts.backends.AllowInactiveModelBackend']
LOGIN_URL = '/accounts/login/'
LOGIN_REDIRECT_URL = '/'
LOGOUT_REDIRECT_URL = '/accounts/login/'

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
        'OPTIONS': {'max_similarity': 0.7},
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
        'OPTIONS': {'min_length': 10},
    },
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

PASSWORD_HASHERS = [
    'django.contrib.auth.hashers.Argon2PasswordHasher',
    'django.contrib.auth.hashers.BCryptSHA256PasswordHasher',
    'django.contrib.auth.hashers.PBKDF2PasswordHasher',
    'django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher',
]

# --- Internationalisation ---
LANGUAGE_CODE = 'en-gb'
TIME_ZONE = 'Europe/London'
USE_I18N = True
USE_TZ = True

# --- Static Files ---
STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_DIRS = [BASE_DIR / 'static']
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}
STATICFILES_FINDERS = [
    'django.contrib.staticfiles.finders.FileSystemFinder',
    'django.contrib.staticfiles.finders.AppDirectoriesFinder',
]

# --- Media Files ---
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

# --- Default Primary Key ---
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# --- Session ---
SESSION_ENGINE = 'django.contrib.sessions.backends.db'
SESSION_COOKIE_AGE = 86400
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
SESSION_SAVE_EVERY_REQUEST = True
SESSION_EXPIRE_AT_BROWSER_CLOSE = False

# --- CSRF ---
CSRF_COOKIE_HTTPONLY = False
CSRF_COOKIE_SAMESITE = 'Lax'
CSRF_FAILURE_VIEW = 'apps.core.views.csrf_failure'

# --- Email ---
DEFAULT_FROM_EMAIL = env('BSA_EMAIL', default='info@bsadoortodoor.com')
SERVER_EMAIL = env('BSA_EMAIL', default='info@bsadoortodoor.com')

# Who gets emailed when a 500 error happens in production (DEBUG=False).
# Without this, SERVER_EMAIL has no recipient and errors go unnoticed.
ADMINS = [('Joseph', env('BSA_EMAIL', default='info@bsadoortodoor.com'))]

# --- File Upload ---
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
DATA_UPLOAD_MAX_NUMBER_FIELDS = 1000

# --- Cache ---
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'bsa-default',
    }
}

# --- BSA Business Config ---
BSA_WHATSAPP_NUMBER = env('BSA_WHATSAPP_NUMBER', default='447000000000')
BSA_EMAIL = env('BSA_EMAIL', default='info@bsadoortodoor.com')
BSA_UK_ADDRESS = env('BSA_UK_ADDRESS', default='BSA Door to Door, London, UK')
BSA_GHANA_PHONE = env('BSA_GHANA_PHONE', default='+233 24 017 8863')
BSA_GHANA_ADDRESS = env('BSA_GHANA_ADDRESS', default='Offankor Barrier, Accra, Ghana')
BSA_COMPANY_NAME = env('BSA_COMPANY_NAME', default='BSA Door to Door')
BSA_TRACKING_PREFIX = 'BSA'

# --- Shipment Status Pipeline ---
SHIPMENT_STATUSES = [
    ('received',         'Received in UK'),
    ('packed',           'Packed & Ready'),
    ('dispatched',       'Dispatched from UK'),
    ('in_transit',       'In Transit'),
    ('arrived',          'Arrived in Ghana'),
    ('out_for_delivery', 'Out for Delivery'),
    ('delivered',        'Delivered'),
    ('held',             'On Hold'),
    ('returned',         'Returned'),
]

# --- Receipt Settings ---
RECEIPT_PDF_DIR = 'receipts'
RECEIPT_LOGO_PATH = 'static/img/bsa_logo.png'
RECEIPT_STAMP_PATH = 'static/img/stamp.png'
RECEIPT_SIGNATURE_PATH = 'static/img/signature.png'

# --- Rate Limiting ---
RATELIMIT_ENABLE = True
RATELIMIT_USE_CACHE = 'default'

# --- Logging ---
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '[{asctime}] {levelname} {name} {process:d} {thread:d} - {message}',
            'style': '{',
            'datefmt': '%Y-%m-%d %H:%M:%S',
        },
        'simple': {
            'format': '[{asctime}] {levelname} - {message}',
            'style': '{',
            'datefmt': '%Y-%m-%d %H:%M:%S',
        },
    },
    'filters': {
        'require_debug_false': {
            '()': 'django.utils.log.RequireDebugFalse',
        },
        'require_debug_true': {
            '()': 'django.utils.log.RequireDebugTrue',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'simple',
            'filters': ['require_debug_true'],
        },
        'null': {
            'class': 'logging.NullHandler',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': 'INFO',
    },
    'loggers': {
        'django': {
            'handlers': ['console'],
            'level': 'INFO',
            'propagate': False,
        },
        'django.db.backends': {
            'handlers': ['console'],
            'level': 'WARNING',
            'propagate': False,
        },
        'apps': {
            'handlers': ['console'],
            'level': 'DEBUG',
            'propagate': False,
        },
    },
}


# --- Throttling (login / signup / password reset) ---------------------------------
# How many reverse proxies in front of Django you trust to add X-Forwarded-For.
# 0 = trust nothing and use the socket address (safe default).
TRUSTED_PROXY_COUNT = env.int('TRUSTED_PROXY_COUNT', default=0)
THROTTLE_ENABLED = 'test' not in __import__('sys').argv
