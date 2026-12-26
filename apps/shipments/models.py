"""
Shipment models for BSA Door to Door.
Core business logic lives here — tracking numbers, status pipeline,
per-shipment status history, and receipt records.
"""
import logging
import random
import string
from decimal import Decimal
from django.conf import settings
from django.db import models
from django.utils import timezone

logger = logging.getLogger('apps.shipments')


# --- Tracking Number Generator -----------------------------------------------
def generate_tracking_number():
    """
    Generates a unique tracking number in the format BSA-XXXXXX.
    Characters: uppercase letters + digits, excluding 0, O, I, 1 for clarity.
    Retries up to 10 times to guarantee uniqueness.
    """
    characters = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
    prefix = getattr(settings, 'BSA_TRACKING_PREFIX', 'BSA')
    for _ in range(10):
        suffix = ''.join(random.choices(characters, k=6))
        number = f'{prefix}-{suffix}'
        if not Shipment.objects.filter(tracking_number=number).exists():
            return number
    raise RuntimeError('Failed to generate a unique tracking number after 10 attempts.')


# --- Shipment -----------------------------------------------------------------
class Shipment(models.Model):

    class Status(models.TextChoices):
        RECEIVED          = 'received',          'Received in UK'
        PACKED            = 'packed',            'Packed & Ready'
        DISPATCHED        = 'dispatched',        'Dispatched from UK'
        IN_TRANSIT        = 'in_transit',        'In Transit'
        ARRIVED           = 'arrived',           'Arrived in Ghana'
        PICKED_UP_PORT    = 'picked_up_port',    'Picked Up at Port'
        AT_WAREHOUSE      = 'at_warehouse',       'At Warehouse'
        OUT_FOR_DELIVERY  = 'out_for_delivery',  'Out for Delivery'
        DELIVERED         = 'delivered',         'Delivered'
        HELD              = 'held',              'On Hold'
        RETURNED          = 'returned',          'Returned'

    # Status ordering for timeline display.
    # AT_WAREHOUSE is optional in practice — a shipment can go straight from
    # PICKED_UP_PORT to OUT_FOR_DELIVERY if it bypasses the warehouse and
    # heads directly to the customer. progress_percent below handles that
    # fine either way since it just looks up wherever the current status
    # sits in this list.
    STATUS_ORDER = [
        'received', 'packed', 'dispatched', 'in_transit', 'arrived',
        'picked_up_port', 'at_warehouse', 'out_for_delivery', 'delivered',
    ]

    # --- Identifiers ----------------------------------------------------------
    tracking_number = models.CharField(
        max_length=20,
        unique=True,
        editable=False,
        db_index=True,
    )

    # --- Sender (UK) ----------------------------------------------------------
    sender_name = models.CharField(max_length=150)
    sender_phone = models.CharField(max_length=25)
    sender_email = models.EmailField(blank=True)
    sender_address = models.TextField(blank=True)

    # --- Recipient (Ghana) ----------------------------------------------------
    recipient_name = models.CharField(max_length=150)
    recipient_phone = models.CharField(max_length=25)
    recipient_email = models.EmailField(blank=True)
    recipient_address = models.TextField()
    recipient_city = models.CharField(max_length=100, default='Accra')

    # --- Package Details ------------------------------------------------------
    description = models.TextField(help_text='Brief description of contents')
    weight_kg = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    quantity = models.PositiveIntegerField(default=1)
    declared_value = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True,
        help_text='Declared value in GBP'
    )
    is_fragile = models.BooleanField(default=False)
    special_instructions = models.TextField(blank=True)
    remarks = models.TextField(
        blank=True,
        help_text='Printed in the REMARKS column of the receipt.',
    )

    # WhatsApp status per contact: None = not checked, True = on WhatsApp, False = not on WhatsApp
    sender_whatsapp = models.BooleanField(null=True, blank=True)
    recipient_whatsapp = models.BooleanField(null=True, blank=True)

    @staticmethod
    def _wa_digits(phone, country_code):
        """Phone number as digits only, with country code, ready for wa.me links."""
        raw = (phone or '').strip()
        digits = ''.join(ch for ch in raw if ch.isdigit())
        if not digits:
            return ''
        if raw.startswith('+'):
            return digits
        if digits.startswith('00'):
            return digits[2:]
        if digits.startswith('0'):
            return country_code + digits[1:]
        return digits

    @property
    def sender_wa_number(self):
        return self._wa_digits(self.sender_phone, '44')

    @property
    def recipient_wa_number(self):
        return self._wa_digits(self.recipient_phone, '233')

    class DeclaredValueCurrency(models.TextChoices):
        GBP = 'GBP', 'GBP (£)'
        GHS = 'GHS', 'GHS (₵)'

    declared_value_currency = models.CharField(
        max_length=3,
        choices=DeclaredValueCurrency.choices,
        default=DeclaredValueCurrency.GBP,
    )

    # --- Status ---------------------------------------------------------------
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.RECEIVED,
        db_index=True,
    )

    # --- Who filed it ---------------------------------------------------------
    # NOTE: assigned_agent (a separate, admin-settable "who handles this"
    # field) was removed — shipments are no longer manually assigned by
    # admin to a specific agent. created_by is the single source of truth
    # for which worker a shipment is tied to, and it's set automatically
    # (never chosen from a dropdown) at creation time in both the admin
    # and agent shipment_create views.
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='created_shipments',
    )

    # --- Timestamps -----------------------------------------------------------
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    estimated_delivery = models.DateField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)

    # --- Notes ----------------------------------------------------------------
    admin_notes = models.TextField(blank=True, help_text='Internal notes — not visible to public')

    class Meta:
        verbose_name = 'Shipment'
        verbose_name_plural = 'Shipments'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', 'created_at']),
            models.Index(fields=['created_by', 'status']),
            models.Index(fields=['tracking_number']),
        ]

    def save(self, *args, **kwargs):
        if not self.tracking_number:
            self.tracking_number = generate_tracking_number()
        if self.status == self.Status.DELIVERED and not self.delivered_at:
            self.delivered_at = timezone.now()
        elif self.status != self.Status.DELIVERED and self.delivered_at:
            self.delivered_at = None
        super().save(*args, **kwargs)

    @property
    def is_delivered(self):
        return self.status == self.Status.DELIVERED

    @property
    def is_active(self):
        return self.status not in (self.Status.DELIVERED, self.Status.RETURNED)

    @property
    def status_display(self):
        return self.get_status_display()

    @property
    def status_color(self):
        """Hex color for status badges — used across admin & agent dashboards."""
        colors = {
            'received': '#92400e',
            'packed': '#1e40af',
            'dispatched': '#0369a1',
            'in_transit': '#5b21b6',
            'arrived': '#065f46',
            'picked_up_port': '#0e7490',
            'at_warehouse': '#7c2d12',
            'out_for_delivery': '#9d174d',
            'delivered': '#14532d',
            'held': '#991b1b',
            'returned': '#6b7280',
        }
        return colors.get(self.status, '#334155')

    @property
    def timeline(self):
        """Returns ordered list of status updates for the tracking timeline."""
        return self.status_updates.select_related('updated_by').order_by('created_at')

    @property
    def latest_update(self):
        return self.status_updates.order_by('-created_at').first()

    @property
    def progress_percent(self):
        """Returns 0-100 progress. Held/Returned keep the last real stage reached."""
        status = self.status
        if status not in self.STATUS_ORDER:
            prev = self.status_updates.filter(status__in=self.STATUS_ORDER).order_by('-created_at').first()
            status = prev.status if prev else None
        try:
            idx = self.STATUS_ORDER.index(status)
            return int((idx / (len(self.STATUS_ORDER) - 1)) * 100)
        except ValueError:
            return 0

    def __str__(self):
        return f'{self.tracking_number} — {self.recipient_name} [{self.get_status_display()}]'


# --- Shipment Item ------------------------------------------------------------
class ShipmentItem(models.Model):
    shipment = models.ForeignKey(
        Shipment,
        on_delete=models.CASCADE,
        related_name='items',
    )
    description = models.CharField(max_length=255)
    quantity = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ['pk']
        verbose_name = 'Shipment Item'
        verbose_name_plural = 'Shipment Items'

    def __str__(self):
        return f'{self.description} (x{self.quantity})'


class ShipmentStatusUpdate(models.Model):
    """
    Immutable log of every status change on a shipment.
    Never deleted — forms the public tracking timeline.
    """
    shipment = models.ForeignKey(
        Shipment,
        on_delete=models.CASCADE,
        related_name='status_updates',
    )
    status = models.CharField(max_length=20, choices=Shipment.Status.choices)
    note = models.TextField(blank=True, help_text='Optional public-facing note shown on tracking page')
    location = models.CharField(max_length=120, blank=True, help_text='e.g. Heathrow Airport, London')
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Status Update'
        verbose_name_plural = 'Status Updates'
        ordering = ['created_at']

    def __str__(self):
        return f'{self.shipment.tracking_number} ? {self.get_status_display()} at {self.created_at:%Y-%m-%d %H:%M}'


# --- Receipt ------------------------------------------------------------------
class Receipt(models.Model):

    class ReceiptStatus(models.TextChoices):
        PENDING  = 'pending',  'Pending Approval'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'

    class Currency(models.TextChoices):
        GBP = 'GBP', '£ (GBP)'
        GHS = 'GHS', '₵ (GHS)'

    shipment = models.ForeignKey(
        Shipment,
        on_delete=models.CASCADE,
        related_name='receipts',
    )
    status = models.CharField(
        max_length=20,
        choices=ReceiptStatus.choices,
        default=ReceiptStatus.PENDING,
        db_index=True,
    )

    # --- Money — this is what was missing entirely before --------------------
    currency = models.CharField(
        max_length=3,
        choices=Currency.choices,
        default=Currency.GBP,
    )
    total_amount = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal('0.00'),
        help_text='Total amount due for this shipment.'
    )
    amount_paid = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal('0.00'),
        help_text='Amount actually paid by the sender at time of receipt.'
    )

    pdf_file = models.FileField(upload_to='receipts/', blank=True, null=True)
    generated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='generated_receipts',
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='approved_receipts',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        verbose_name = 'Receipt'
        verbose_name_plural = 'Receipts'
        ordering = ['-created_at']

    @property
    def amount_owed(self):
        """Derived, not stored — always consistent with total_amount and amount_paid."""
        return self.total_amount - self.amount_paid

    @property
    def is_fully_paid(self):
        return self.amount_owed <= 0

    @property
    def pdf_path(self):
        """Login-protected URL for this receipt's PDF. Use this, never pdf_file.url."""
        from django.urls import reverse
        return reverse('receipt_pdf', args=[self.pk]) if self.pdf_file else ''

    @property
    def share_path(self):
        """Signed, expiring URL path for sending the receipt to a customer."""
        from django.urls import reverse
        from apps.core.receipt_views import make_share_token
        return reverse('receipt_shared', args=[make_share_token(self)]) if self.pdf_file else ''

    @property
    def receipt_number(self):
        """Formatted like the paper slips: 0000574."""
        return f'{self.pk:07d}' if self.pk else '—'

    @property
    def currency_symbol(self):
        return {'GBP': '£', 'GHS': '₵'}.get(self.currency, self.currency)

    def approve(self, user):
        self.status = self.ReceiptStatus.APPROVED
        self.approved_by = user
        self.approved_at = timezone.now()
        self.save(update_fields=['status', 'approved_by', 'approved_at'])
        logger.info(f'Receipt {self.pk} for {self.shipment.tracking_number} approved by {user.username}')
        try:
            from apps.shipments.manifests import add_to_daily_manifest
            add_to_daily_manifest(self)
        except Exception:
            logger.exception('Could not add receipt %s to the daily manifest', self.pk)

    @property
    def status_color(self):
        """Hex color for status badges - matches Shipment.status_color pattern."""
        colors = {
            'pending': '#b87f10',
            'approved': '#16a34a',
            'rejected': '#dc2626',
        }
        return colors.get(self.status, '#334155')

    def __str__(self):
        return f'Receipt #{self.receipt_number} — {self.shipment.tracking_number} [{self.status}]'
    


class ReceiptManifest(models.Model):
    """A saved batch of receipts: Manifest 1, Manifest 2, ..."""
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='receipt_manifests',
    )
    receipts = models.ManyToManyField('Receipt', related_name='manifests', blank=True)
    receipt_count = models.PositiveIntegerField(default=0)
    period_start = models.DateField(null=True, blank=True)
    period_end = models.DateField(null=True, blank=True)
    pdf_file = models.FileField(upload_to='manifests/', blank=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Receipt Manifest'
        verbose_name_plural = 'Receipt Manifests'

    @property
    def label(self):
        return f'Manifest {self.pk}'

    def __str__(self):
        return self.label
