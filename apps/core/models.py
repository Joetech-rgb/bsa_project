"""
Core models — site-wide singleton for notification counters.
"""
from django.db import models


class SiteNotification(models.Model):
    """
    Singleton model. Always pk=1.
    Stores unread counts for admin badge display.
    """
    pending_receipts_count = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Site Notification'
        verbose_name_plural = 'Site Notifications'

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return f'Notifications — {self.pending_receipts_count} receipts'