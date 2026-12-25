from django.urls import path
from . import views

app_name = 'agents'

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('shipments/', views.shipment_list, name='shipment_list'),
    path('shipments/<int:pk>/', views.shipment_detail, name='shipment_detail'),
    path('shipments/<int:pk>/edit/', views.shipment_edit, name='shipment_edit'),
    path('shipments/<int:pk>/update-status/', views.update_status, name='update_status'),
    path('receipts/', views.receipt_list, name='receipt_list'),
    path('manifests/', views.manifest_list, name='manifest_list'),
    path('manifests/<int:pk>/pdf/', views.manifest_file, name='manifest_file'),
    path('profile/', views.profile, name='profile'),
]
