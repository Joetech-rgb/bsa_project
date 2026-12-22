"""
Notification counter sync utility.
Call refresh_notification_counts() whenever a receipt is approved/created
to keep badges accurate.
"""
import logging

logger = logging.getLogger('apps.core')


def refresh_notification_counts():
    """
    Recalculates live counts from the DB and saves to SiteNotification singleton.
    Safe to call from views, signals, or anywhere.
    """
    try:
        from apps.core.models import SiteNotification
        from apps.shipments.models import Receipt

        notif = SiteNotification.get_solo()
        notif.pending_receipts_count = Receipt.objects.filter(status='pending').count()
        notif.save(update_fields=['pending_receipts_count'])
    except Exception as e:
        logger.warning(f'refresh_notification_counts failed: {e}')