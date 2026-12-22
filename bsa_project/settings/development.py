"""
Development settings.
Never use these in production.
"""
from .base import *  # noqa: F401, F403

DEBUG = True

ALLOWED_HOSTS = ['localhost', '127.0.0.1', '0.0.0.0', '172.20.10.4']

# ─── Database — SQLite for speed in dev ───────────────────────────────────────
DATABASES = {
    'default': {
        **env.db('DATABASE_URL', default=f'sqlite:///{BASE_DIR}/db.sqlite3'),
        'ATOMIC_REQUESTS': True,
        'CONN_MAX_AGE': 0,        # No persistent connections in dev
    }
}

# ─── Email — real Gmail SMTP delivery ─────────────────────────────────────────
# Requires a Gmail App Password (NOT your normal Gmail password) since Google
# blocks plain password auth for SMTP. Generate one at:
#   Google Account → Security → 2-Step Verification → App Passwords
# Then add these two lines to your .env file (never commit them):
#   EMAIL_HOST_USER=j8001462@gmail.com
#   EMAIL_HOST_PASSWORD=<the 16-character app password, no spaces>
EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
EMAIL_HOST = 'smtp.gmail.com'
EMAIL_PORT = 587
EMAIL_USE_TLS = True
EMAIL_HOST_USER = env('EMAIL_HOST_USER', default='j8001462@gmail.com')
EMAIL_HOST_PASSWORD = env('EMAIL_HOST_PASSWORD', default='')
DEFAULT_FROM_EMAIL = env('EMAIL_HOST_USER', default='j8001462@gmail.com')

# ─── Cache — dummy (no caching in dev, every request is fresh) ────────────────
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.dummy.DummyCache',
    }
}

# ─── Static — served directly by Django runserver ────────────────────────────
STATICFILES_STORAGE = 'django.contrib.staticfiles.storage.StaticFilesStorage'

# ─── Security — relaxed for local development ────────────────────────────────
SECURE_SSL_REDIRECT = False
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False

# ─── Django Debug Toolbar ─────────────────────────────────────────────────────
# pip install django-debug-toolbar  →  then uncomment:
# INSTALLED_APPS += ['debug_toolbar']
# MIDDLEWARE.insert(0, 'debug_toolbar.middleware.DebugToolbarMiddleware')
# INTERNAL_IPS = ['127.0.0.1']
# DEBUG_TOOLBAR_CONFIG = {'SHOW_TOOLBAR_CALLBACK': lambda r: True}

# ─── Dev-only logging — show all SQL + app logs ───────────────────────────────
LOGGING['loggers']['django.db.backends']['level'] = 'WARNING'  # noqa: F405
LOGGING['root']['level'] = 'DEBUG'  # noqa: F405
# --- Fix Windows registry missing font MIME types (causes icon "boxes") ---
import mimetypes
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("font/woff", ".woff")
mimetypes.add_type("font/ttf", ".ttf")
mimetypes.add_type("text/css", ".css")
