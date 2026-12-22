"""
ASGI config for BSA Door to Door.
Enables async support and WebSockets if added later.
"""
import os
from django.core.asgi import get_asgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'bsa_project.settings.production')
application = get_asgi_application()