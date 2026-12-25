from django.conf import settings
import logging

logger = logging.getLogger('apps.core')


def bsa_settings(request):
    """Injects BSA business config into every template."""
    return {
        'BSA_COMPANY_NAME':   getattr(settings, 'BSA_COMPANY_NAME', 'BSA Door to Door'),
        'BSA_WHATSAPP_NUMBER': getattr(settings, 'BSA_WHATSAPP_NUMBER', ''),
        'BSA_EMAIL':          getattr(settings, 'BSA_EMAIL', ''),
        'BSA_UK_ADDRESS':     getattr(settings, 'BSA_UK_ADDRESS', ''),
        'BSA_GHANA_PHONE':    getattr(settings, 'BSA_GHANA_PHONE', ''),
    }


def notifications(request):
    """
    Injects unread notification counts for admin badge display.
    Returns zeros for unauthenticated users.
    """
    if not request.user.is_authenticated:
        return {
            'pending_receipts_count': 0,
        }
    try:
        from apps.core.models import SiteNotification
        notif = SiteNotification.get_solo()
        return {
            'pending_receipts_count': notif.pending_receipts_count,
        }
    except Exception:
        logger.exception('Failed to load notification counts for context processor')
        return {
            'pending_receipts_count': 0,
        }


def active_nav(request):
    """Tells templates which nav item to highlight."""
    return {'current_path': request.path}


def manifest_badge(request):
    u = getattr(request, 'user', None)
    if not (u and u.is_authenticated):
        return {}
    from apps.shipments.models import Receipt, ReceiptManifest
    out = {'manifest_total': ReceiptManifest.objects.count()}
    if getattr(u, 'role', '') in ('admin', 'warehouse'):
        out['manifest_ready'] = Receipt.objects.filter(status='approved', manifests__isnull=True).count()
    return out
