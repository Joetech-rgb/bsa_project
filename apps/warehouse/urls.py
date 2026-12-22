from django.urls import path
from . import views

app_name = 'warehouse'

urlpatterns = [
    path('shipments/<int:pk>/whatsapp-status/', views.whatsapp_status, name='whatsapp_status'),
    path('', views.dashboard, name='dashboard'),
    path('shipments/', views.shipment_list, name='shipment_list'),
    path('shipments/create/', views.shipment_create, name='shipment_create'),
    path('shipments/<int:pk>/', views.shipment_detail, name='shipment_detail'),
    path('shipments/<int:pk>/edit/', views.shipment_edit, name='shipment_edit'),
    path('shipments/<int:pk>/update-status/', views.update_status, name='update_status'),
    path('shipments/<int:pk>/receipt/generate/', views.receipt_generate, name='receipt_generate'),
    path('receipts/', views.receipt_list, name='receipt_list'),
    path('receipts/download-all/', views.receipt_manifest, name='receipt_bulk_download'),
    path('receipts/manifest/', views.receipt_manifest, name='receipt_manifest'),
    path('receipts/manifest/pdf/', views.receipt_manifest_pdf, name='receipt_manifest_pdf'),
    path('receipts/manifest/create/', views.receipt_manifest_create, name='receipt_manifest_create'),
    path('receipts/manifest/<int:pk>/pdf/', views.receipt_manifest_file, name='receipt_manifest_file'),
    path('profile/', views.profile, name='profile'),
]