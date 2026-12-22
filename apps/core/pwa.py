"""Install-on-phone support: web app manifest + service worker (served from the site root)."""
import json

from django.conf import settings
from django.http import HttpResponse


def _static(path):
    return settings.STATIC_URL.rstrip('/') + '/' + path


def manifest_view(request):
    data = {
        'name': 'BSA Door to Door',
        'short_name': 'BSA',
        'description': 'BSA Shipping & Air Freight Services - shipment management',
        'start_url': '/',
        'scope': '/',
        'display': 'standalone',
        'orientation': 'portrait',
        'background_color': '#ffffff',
        'theme_color': '#0b1f4d',
        'icons': [
            {'src': _static('img/icon-192.png'), 'sizes': '192x192', 'type': 'image/png', 'purpose': 'any'},
            {'src': _static('img/icon-512.png'), 'sizes': '512x512', 'type': 'image/png', 'purpose': 'any'},
            {'src': _static('img/icon-maskable-512.png'), 'sizes': '512x512', 'type': 'image/png', 'purpose': 'maskable'},
        ],
    }
    response = HttpResponse(json.dumps(data), content_type='application/manifest+json')
    response['Cache-Control'] = 'public, max-age=3600'
    return response


SW_JS = """
self.addEventListener('install', function () { self.skipWaiting(); });
self.addEventListener('activate', function (event) { event.waitUntil(self.clients.claim()); });
self.addEventListener('fetch', function (event) {
  if (event.request.mode === 'navigate') {
    event.respondWith(fetch(event.request).catch(function () {
      return new Response(
        '<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><title>Offline</title>' +
        '<body style="font-family:sans-serif;text-align:center;padding:48px 20px;color:#0b1f4d">' +
        '<h2>You are offline</h2><p>Reconnect to the internet and try again.</p></body>',
        { headers: { 'Content-Type': 'text/html; charset=utf-8' } });
    }));
  }
});
"""


def sw_view(request):
    response = HttpResponse(SW_JS, content_type='application/javascript')
    response['Service-Worker-Allowed'] = '/'
    response['Cache-Control'] = 'no-cache'
    return response
