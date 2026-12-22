"""
Shipment signals.
- Auto-creates first ShipmentStatusUpdate when a shipment is created.
- Keeps SiteNotification receipt badge in sync.
"""
import logging
from django.db.models.signals import post_save
from django.dispatch import receiver
from .models import Shipment, ShipmentStatusUpdate, Receipt

logger = logging.getLogger('apps.shipments')


@receiver(post_save, sender=Shipment)
def create_initial_status_update(sender, instance, created, **kwargs):
    if created:
        # Signal already creates one via view, skip if one exists
        if not instance.status_updates.exists():
            ShipmentStatusUpdate.objects.create(
                shipment=instance,
                status=instance.status,
                note='Shipment received and registered in the system.',
                updated_by=instance.created_by,
            )
        logger.info(f'New shipment: {instance.tracking_number}')


@receiver(post_save, sender=Receipt)
def update_receipt_notification(sender, instance, **kwargs):
    try:
        from apps.core.utils.notifications import refresh_notification_counts
        refresh_notification_counts()
    except Exception as e:
        logger.warning(f'Could not update notification count: {e}')
