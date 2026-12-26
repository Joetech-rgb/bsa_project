"""
Automatic daily manifests.

Every approved receipt is filed into that day's manifest the moment it is
approved. The first receipt of a day opens the manifest; later receipts join
it. A day with no receipts creates no manifest, so numbers never skip.
Sharing a receipt on WhatsApp has no effect on the manifest.
"""
import logging
from datetime import date

from django.db import transaction
from django.utils import timezone

logger = logging.getLogger('apps.shipments')


def _today():
    try:
        return timezone.localdate()
    except ValueError:
        return date.today()


def _day_of(dt):
    if dt is None:
        return _today()
    try:
        return timezone.localtime(dt).date()
    except ValueError:
        return dt.date()


def add_to_daily_manifest(receipt, day=None):
    """File `receipt` into the manifest of `day` (default: today). Safe to call twice."""
    from .models import ReceiptManifest, Receipt

    if receipt.status != Receipt.ReceiptStatus.APPROVED:
        return None
    if receipt.manifests.exists():
        return None
    day = day or _today()
    with transaction.atomic():
        manifest = (
            ReceiptManifest.objects.select_for_update()
            .filter(created_by__isnull=True, period_start=day, period_end=day)
            .order_by('pk').first()
        )
        if manifest is None:
            manifest = ReceiptManifest.objects.create(
                created_by=None, period_start=day, period_end=day,
            )
        manifest.receipts.add(receipt)
        manifest.receipt_count = manifest.receipts.count()
        if manifest.pdf_file:
            # The PDF is rebuilt on demand so it always lists every receipt.
            manifest.pdf_file.delete(save=False)
        manifest.save(update_fields=['receipt_count', 'pdf_file'])
    logger.info('Receipt %s filed in manifest %s', receipt.pk, manifest.pk)
    return manifest


def backfill_daily_manifests():
    """One-off: file every approved receipt that is in no manifest into its own day's manifest."""
    from .models import Receipt

    done = 0
    qs = (Receipt.objects.filter(status=Receipt.ReceiptStatus.APPROVED, manifests__isnull=True)
          .order_by('pk'))
    for receipt in qs:
        if add_to_daily_manifest(receipt, day=_day_of(receipt.created_at)):
            done += 1
    return done
