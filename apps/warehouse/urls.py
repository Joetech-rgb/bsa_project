from django.views.generic.base import RedirectView
from django.urls import path
from . import views

app_name = 'warehouse'

urlpatterns = [
    path('shipments/<int:pk>/whatsapp-status/', views.whatsapp_status, name='whatsapp_status'),
    path('', RedirectView.as_view(pattern_name='admin_panel:dashboard', query_string=True), name='dashboard'),
    path('shipments/', RedirectView.as_view(pattern_name='admin_panel:shipment_list', query_string=True), name='shipment_list'),
    path('shipments/create/', RedirectView.as_view(pattern_name='admin_panel:shipment_create', query_string=True), name='shipment_create'),
    path('shipments/<int:pk>/', RedirectView.as_view(pattern_name='admin_panel:shipment_detail', query_string=True), name='shipment_detail'),
    path('shipments/<int:pk>/edit/', RedirectView.as_view(pattern_name='admin_panel:shipment_edit', query_string=True), name='shipment_edit'),
    path('shipments/<int:pk>/update-status/', views.update_status, name='update_status'),
    path('shipments/<int:pk>/receipt/generate/', views.receipt_generate, name='receipt_generate'),
    path('receipts/', RedirectView.as_view(pattern_name='admin_panel:receipt_list', query_string=True), name='receipt_list'),
    path('receipts/download-all/', RedirectView.as_view(pattern_name='admin_panel:receipt_manifest', query_string=True), name='receipt_bulk_download'),
    path('receipts/manifest/', RedirectView.as_view(pattern_name='admin_panel:receipt_manifest', query_string=True), name='receipt_manifest'),
    path('receipts/manifest/pdf/', views.receipt_manifest_pdf, name='receipt_manifest_pdf'),
    path('receipts/manifest/create/', views.receipt_manifest_create, name='receipt_manifest_create'),
    path('receipts/manifest/<int:pk>/pdf/', views.receipt_manifest_file, name='receipt_manifest_file'),
    path('profile/', views.profile, name='profile'),
]