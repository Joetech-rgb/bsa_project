"""
WSGI config for BSA Door to Door.
Used by Gunicorn in production.
"""
import os
from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'bsa_project.settings.production')
application = get_wsgi_application()