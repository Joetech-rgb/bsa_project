"""
Root URL configuration for BSA Door to Door.
Each app owns its own urls.py — this file only wires them together.
"""
from django.contrib import admin
from django.urls import path, re_path, include
from django.views.generic.base import RedirectView, TemplateView
from django.conf import settings
from django.conf.urls.static import static
from apps.core import views as core_views
from apps.core import receipt_views

# ─── Admin site customisation ─────────────────────────────────────────────────
admin.site.site_header = 'BSA Door to Door — Admin'
admin.site.site_title = 'BSA Admin'
admin.site.index_title = 'System Administration'

from apps.core import pwa as _bsa_pwa

urlpatterns = [
    path('manifest.webmanifest', _bsa_pwa.manifest_view, name='pwa_manifest'),
    path('sw.js', _bsa_pwa.sw_view, name='pwa_sw'),
    path('favicon.ico', RedirectView.as_view(url='/static/img/favicon.png', permanent=True)),
    # Root — redirect bare domain visits straight to login
    path('', RedirectView.as_view(url='/accounts/login/', permanent=False)),

    # Receipt PDFs contain customer data: never served from /media/.
    # They are only delivered through the authorised views below.
    re_path(r'^%sreceipts/' % settings.MEDIA_URL.lstrip('/'), receipt_views.receipts_blocked),
    path('receipts/<int:pk>/pdf/', receipt_views.receipt_pdf, name='receipt_pdf'),
    path('m/<str:token>/', receipt_views.manifest_shared, name='manifest_shared'),
    path('view/', TemplateView.as_view(template_name='pdf_viewer.html'), name='pdf_viewer'),
    path('manifests/', receipt_views.manifest_list, name='manifest_list'),
    path('manifests/<int:pk>/', receipt_views.manifest_detail, name='manifest_detail'),
    path('manifests/<int:pk>/tick/', receipt_views.manifest_tick, name='manifest_tick'),
    path('manifests/<int:pk>/pdf/', receipt_views.manifest_staff_pdf, name='manifest_staff_pdf'),
    path('receipts/<int:pk>/info/', receipt_views.receipt_info, name='receipt_info'),
    path('r/<str:token>/', receipt_views.receipt_shared, name='receipt_shared'),

    # Django built-in admin (superuser only)
    path('django-admin/', admin.site.urls),

    # Authentication (login, logout)
    path('accounts/', include('apps.accounts.urls', namespace='accounts')),

    # Shipment tracking (public) + shipment API endpoints
    path('', include('apps.shipments.urls', namespace='shipments')),

    # UK Admin panel (role: admin)
    path('admin-panel/', include('apps.admin_panel.urls', namespace='admin_panel')),

    # Ghana Agent portal (role: agent / warehouse)
    path('agent/', include('apps.agents.urls', namespace='agents')),

    # UK Warehouse portal (role: warehouse)
    path('warehouse/', include('apps.warehouse.urls', namespace='warehouse')),

    # System error pages
    path('403/', core_views.error_403, name='error_403'),
    path('404/', core_views.error_404, name='error_404'),
    path('500/', core_views.error_500, name='error_500'),
]

# ─── Custom error handlers ────────────────────────────────────────────────────
handler403 = 'apps.core.views.error_403'
handler404 = 'apps.core.views.error_404'
handler500 = 'apps.core.views.error_500'

# ─── Dev: serve media + static via Django ────────────────────────────────────
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)