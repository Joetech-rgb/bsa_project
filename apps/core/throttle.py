"""
Small, dependency-free throttling for the public forms
(login, signup, password reset).

- client_ip(): the real client address. X-Forwarded-For is only believed for
  the number of proxies in settings.TRUSTED_PROXY_COUNT (default 0 = trust
  nothing, use the socket address), so a visitor cannot fake their IP.
- too_many(): counts one attempt against each rule and says if any is over.
- throttled_response(): the plain 429 page.

Counters live in the default cache. If that cache stores nothing (Django's
DummyCache), an in-process cache is used instead so throttling can never
silently turn itself off. With several server processes each one counts
separately; use a shared cache (Redis) in production.
"""
import hashlib

from django.conf import settings
from django.core.cache import caches
from django.core.cache.backends.dummy import DummyCache
from django.core.cache.backends.locmem import LocMemCache
from django.http import HttpResponse
from django.urls import reverse

_fallback = LocMemCache('bsa-throttle', {})


def store():
    c = caches['default']
    return _fallback if isinstance(c, DummyCache) else c


def reset():
    """Forget all counters (used by tests)."""
    store().clear()


def client_ip(request):
    n = int(getattr(settings, 'TRUSTED_PROXY_COUNT', 0) or 0)
    if n > 0:
        parts = [p.strip() for p in request.META.get('HTTP_X_FORWARDED_FOR', '').split(',') if p.strip()]
        if len(parts) >= n:
            return parts[-n]
    return request.META.get('REMOTE_ADDR', '') or 'unknown'


def _over_limit(request, scope, limit, window, extra=''):
    ident = '%s|%s' % (client_ip(request), (extra or '').strip().lower())
    key = 'throttle:%s:%s' % (scope, hashlib.sha256(ident.encode('utf-8')).hexdigest()[:32])
    s = store()
    s.add(key, 0, window)
    try:
        count = s.incr(key)
    except ValueError:
        s.set(key, 1, window)
        count = 1
    return count > limit


def too_many(request, scope, rules):
    """rules: list of (limit, window_seconds, extra_text_to_key_on)."""
    if not getattr(settings, 'THROTTLE_ENABLED', True):
        return False
    results = [
        _over_limit(request, '%s%d' % (scope, i), limit, window, extra)
        for i, (limit, window, extra) in enumerate(rules)
    ]
    return any(results)


def throttled_response():
    html = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<title>Please wait - BSA Door to Door</title></head>'
        '<body style="font-family:\'Times New Roman\',serif;max-width:480px;margin:15vh auto;'
        'padding:0 20px;text-align:center;color:#0b1f4d">'
        '<h1>Too many attempts</h1>'
        '<p>For security, please wait a few minutes and try again.</p>'
        '<p><a href="%s" style="color:#0b1f4d">Back to sign in</a></p>'
        '</body></html>' % reverse('accounts:login')
    )
    response = HttpResponse(html, status=429)
    response['Retry-After'] = '600'
    return response