"""Template tag: absolute public URL for links sent to customers."""
import os

from django import template
from django.conf import settings

register = template.Library()


def _site_url():
    """SITE_URL from Django settings, the environment, or the project's .env file."""
    value = getattr(settings, 'SITE_URL', '') or os.environ.get('SITE_URL', '')
    if value:
        return value.strip().rstrip('/')
    base_dir = str(getattr(settings, 'BASE_DIR', '') or os.getcwd())
    for folder in (base_dir, os.getcwd()):
        env_path = os.path.join(folder, '.env')
        if os.path.exists(env_path):
            try:
                with open(env_path, encoding='utf-8-sig') as fh:
                    for line in fh:
                        line = line.strip()
                        if line.startswith('SITE_URL='):
                            return line.split('=', 1)[1].strip().strip('"\'').rstrip('/')
            except OSError:
                pass
    return ''


@register.simple_tag(takes_context=True)
def public_url(context, path):
    """SITE_URL + path when SITE_URL is set; otherwise the address this page was opened on."""
    if not path:
        return ''
    base = _site_url()
    if base:
        return base + path
    request = context.get('request')
    return request.build_absolute_uri(path) if request else path
