from django.urls import path
from . import views

app_name = 'admin_panel'

urlpatterns = [
    path('', views.dashboard, name='dashboard'),

    path('shipments/', views.shipment_list, name='shipment_list'),
    path('shipments/create/', views.shipment_create, name='shipment_create'),
    path('shipments/<int:pk>/', views.shipment_detail, name='shipment_detail'),
    path('shipments/<int:pk>/edit/', views.shipment_edit, name='shipment_edit'),

    path('workers/', views.worker_list, name='worker_list'),
    path('workers/create/', views.worker_create, name='worker_create'),
    path('workers/<int:pk>/', views.worker_detail, name='worker_detail'),
    path('workers/<int:pk>/edit/', views.worker_edit, name='worker_edit'),
    path('workers/<int:pk>/reset-password/', views.worker_reset_password, name='worker_reset_password'),
    path('workers/<int:pk>/toggle-active/', views.worker_toggle_active, name='worker_toggle_active'),
    path('workers/<int:pk>/approve/', views.worker_approve, name='worker_approve'),
    path('workers/<int:pk>/reject/', views.worker_reject, name='worker_reject'),

    path('receipts/', views.receipt_list, name='receipt_list'),
    # 'Download All' now opens the manifest page (a ZIP is unreadable on a phone)
    path('receipts/download-all/', views.receipt_manifest, name='receipt_bulk_download'),
    path('receipts/manifest/', views.receipt_manifest, name='receipt_manifest'),
    path('receipts/manifest/pdf/', views.receipt_manifest_pdf, name='receipt_manifest_pdf'),
    path('receipts/manifest/create/', views.receipt_manifest_create, name='receipt_manifest_create'),
    path('receipts/manifest/<int:pk>/pdf/', views.receipt_manifest_file, name='receipt_manifest_file'),
    path('shipments/manifest-share/', views.manifest_share_info, name='manifest_share_info'),
    path('shipments/<int:pk>/set-status/', views.shipment_set_status, name='shipment_set_status'),
    path('shipments/<int:pk>/whatsapp-status/', views.whatsapp_status, name='whatsapp_status'),
    path('receipts/download-zip/', views.receipt_bulk_download, name='receipt_zip_download'),
    path('receipts/generate/<int:pk>/', views.receipt_generate, name='receipt_generate'),
    path('receipts/<int:pk>/approve/', views.receipt_approve, name='receipt_approve'),

    path('reports/', views.reports, name='reports'),
]