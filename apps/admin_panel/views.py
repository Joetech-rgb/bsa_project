from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q, Prefetch
from django.utils import timezone
from django.http import HttpResponse

from apps.accounts.decorators import receipt_permission_required
from apps.accounts.decorators import admin_required
from apps.accounts.models import CustomUser
from apps.shipments.models import Shipment, ShipmentStatusUpdate, ShipmentItem, Receipt, ReceiptManifest
from apps.shipments.utils_items import save_shipment_items

from apps.shipments.forms import ReceiptGenerateForm
from .forms import ShipmentForm, WorkerCreateForm, WorkerEditForm
import logging

logger = logging.getLogger('apps.admin_panel')


# --- DASHBOARD -----------------------------------------------

@receipt_permission_required
def dashboard(request):
    total_shipments  = Shipment.objects.count()
    in_transit       = Shipment.objects.filter(status='in_transit').count()
    delivered        = Shipment.objects.filter(status='delivered').count()
    pending_receipts = Receipt.objects.filter(status='pending').count()
    recent_shipments = Shipment.objects.select_related('created_by').order_by('-created_at')[:8]
    recent_receipts  = Receipt.objects.select_related('shipment', 'generated_by').order_by('-created_at')[:8]

    status_summary = [
        ('Received',         Shipment.objects.filter(status='received').count(),         '#92400e'),
        ('Packed',           Shipment.objects.filter(status='packed').count(),           '#1e40af'),
        ('Dispatched',       Shipment.objects.filter(status='dispatched').count(),       '#0369a1'),
        ('In Transit',       Shipment.objects.filter(status='in_transit').count(),       '#5b21b6'),
        ('Arrived',          Shipment.objects.filter(status='arrived').count(),          '#065f46'),
        ('Picked Up at Port', Shipment.objects.filter(status='picked_up_port').count(),  '#0e7490'),
        ('At Warehouse',     Shipment.objects.filter(status='at_warehouse').count(),      '#7c2d12'),
        ('Out for Delivery', Shipment.objects.filter(status='out_for_delivery').count(), '#9d174d'),
        ('Delivered',        Shipment.objects.filter(status='delivered').count(),        '#14532d'),
        ('On Hold',          Shipment.objects.filter(status='held').count(),             '#991b1b'),
    ]

    context = {
        'total_shipments':  total_shipments,
        'in_transit':       in_transit,
        'delivered':        delivered,
        'pending_receipts': pending_receipts,
        'recent_shipments': recent_shipments,
        'recent_receipts':  recent_receipts,
        'status_summary':   status_summary,
    }
    return render(request, 'admin_panel/dashboard.html', context)


# --- SHIPMENTS -----------------------------------------------

@receipt_permission_required
def shipment_list(request):
    qs = Shipment.objects.select_related('created_by').order_by('-created_at')
    q      = request.GET.get('q', '').strip()
    status = request.GET.get('status', '')

    if q:
        qs = qs.filter(
            Q(tracking_number__icontains=q) |
            Q(recipient_name__icontains=q)  |
            Q(sender_name__icontains=q)
        )
    if status:
        qs = qs.filter(status=status)

    paginator = Paginator(qs, 20)
    shipments = paginator.get_page(request.GET.get('page', 1))

    return render(request, 'admin_panel/shipment_list.html', {
        'shipments':       shipments,
        'status_choices':  Shipment.Status.choices,
        'q':               q,
        'selected_status': status,
    })


@receipt_permission_required
def shipment_create(request):
    if request.method == 'POST':
        form = ShipmentForm(request.POST)
        if form.is_valid():
            shipment = form.save(commit=False)
            shipment.created_by = request.user
            shipment.save()
            save_shipment_items(request, shipment)

            # Auto-generate a placeholder (0.00) receipt so the post-create
            # popup's Download/Send actions work immediately. Admin can set
            # real amounts afterward via Edit Receipt.
            from apps.core.utils.receipt import generate_receipt_pdf
            receipt = Receipt.objects.create(
                shipment=shipment,
                currency=shipment.declared_value_currency,
                total_amount=form.cleaned_data.get('total_amount') or 0,
                amount_paid=form.cleaned_data.get('amount_paid') or 0,
                generated_by=request.user,
            )
            receipt.approve(request.user)
            try:
                generate_receipt_pdf(receipt)
            except Exception:
                logger.exception('Failed to generate receipt PDF for shipment %s', shipment.tracking_number)

            messages.success(request, f'Shipment {shipment.tracking_number} created.')
            from django.urls import reverse
            return redirect(reverse('admin_panel:shipment_detail', kwargs={'pk': shipment.pk}) + '?created=1')
    else:
        form = ShipmentForm()
    return render(request, 'admin_panel/shipment_create.html', {'form': form})


@receipt_permission_required
def shipment_edit(request, pk):
    shipment   = get_object_or_404(Shipment, pk=pk)
    old_status = shipment.status

    if request.method == 'POST':
        form = ShipmentForm(request.POST, instance=shipment)
        if form.is_valid():
            updated = form.save()
            save_shipment_items(request, updated)
            if updated.status != old_status:
                ShipmentStatusUpdate.objects.create(
                    shipment=updated,
                    status=updated.status,
                    updated_by=request.user,
                    note=f'Status updated by admin from {old_status} to {updated.status}.',
                )
            latest = updated.receipts.order_by('-created_at').first()
            if latest:
                for field in ('total_amount', 'amount_paid'):
                    if request.POST.get(field) and form.cleaned_data.get(field) is not None:
                        setattr(latest, field, form.cleaned_data[field])
                if 'declared_value_currency' in form.changed_data:
                    latest.currency = updated.declared_value_currency
                latest.save()
            from apps.core.utils.refresh import refresh_documents
            refresh_documents(updated)
            messages.success(request, 'Shipment updated.')
            if latest:
                return redirect('/view/?f=/receipts/%d/pdf/' % latest.pk)
            return redirect('admin_panel:shipment_detail', pk=shipment.pk)
    else:
        latest = shipment.receipts.order_by('-created_at').first()
        money = {'total_amount': latest.total_amount, 'amount_paid': latest.amount_paid} if latest else None
        form = ShipmentForm(instance=shipment, initial=money)

    return render(request, 'admin_panel/shipment_create.html', {
        'form': form, 'shipment': shipment, 'items': shipment.items.all(),
    })


@receipt_permission_required
def shipment_detail(request, pk):
    shipment = get_object_or_404(Shipment, pk=pk)
    updates  = shipment.status_updates.select_related('updated_by').order_by('-created_at')
    receipts = shipment.receipts.order_by('-created_at')
    if request.method == 'GET' and not any(k in request.GET for k in ('details', 'created', 'share')):
        from apps.core.receipt_views import user_can_view_receipt
        latest = receipts.first()
        if latest and latest.status == 'approved' and user_can_view_receipt(request.user, latest):
            return redirect('/view/?f=/receipts/%d/pdf/' % latest.pk)
    return render(request, 'admin_panel/shipment_detail.html', {
        'shipment': shipment,
        'updates':  updates,
        'receipts': receipts,
        'statuses': Shipment.Status.choices,
    })


# --- WORKERS -------------------------------------------------

@admin_required
def worker_list(request):
    workers = CustomUser.objects.filter(
        role__in=['agent', 'warehouse']
    ).order_by('first_name')
    return render(request, 'admin_panel/worker_list.html', {'workers': workers})


@admin_required
def worker_approve(request, pk):
    worker = get_object_or_404(CustomUser, pk=pk, role__in=['agent', 'warehouse'])
    if request.method == 'POST':
        worker.approve()
        messages.success(request, f'{worker.get_full_name_or_username()} approved.')
    return redirect(reverse('admin_panel:worker_list') + '?status=pending')


@admin_required
def worker_reject(request, pk):
    """
    Rejection keeps the record for audit purposes (see CustomUser.reject) —
    it deactivates and un-approves rather than deleting the account.
    """
    worker = get_object_or_404(CustomUser, pk=pk, role__in=['agent', 'warehouse'])
    if request.method == 'POST':
        name = worker.get_full_name_or_username()
        worker.reject()
        messages.success(request, f'{name} rejected.')
    return redirect(reverse('admin_panel:worker_list') + '?status=pending')


@admin_required
def worker_create(request):
    if request.method == 'POST':
        form = WorkerCreateForm(request.POST)
        if form.is_valid():
            worker = form.save()
            messages.success(request, f'Account for {worker.get_full_name()} created.')
            return redirect('admin_panel:worker_list')
    else:
        form = WorkerCreateForm()
    return render(request, 'admin_panel/worker_create.html', {'form': form})


@admin_required
def worker_edit(request, pk):
    worker = get_object_or_404(CustomUser, pk=pk, role__in=['agent', 'warehouse'])
    if request.method == 'POST':
        form = WorkerEditForm(request.POST, instance=worker)
        if form.is_valid():
            form.save()
            messages.success(request, 'Worker updated.')
            return redirect('admin_panel:worker_list')
    else:
        form = WorkerEditForm(instance=worker)
    return render(request, 'admin_panel/worker_create.html', {'form': form, 'worker': worker})


@admin_required
def worker_detail(request, pk):
    """
    NOTE: previously showed shipments *assigned to* this worker by an admin
    (worker.assigned_shipments). That field no longer exists — agents are
    no longer admin-assigned. This now shows shipments the worker filed
    themselves (worker.created_shipments). If that's not the right meaning
    for a worker's profile page anymore, this view needs a different design,
    not just a field swap.
    """
    worker = get_object_or_404(CustomUser, pk=pk, role__in=['agent', 'warehouse'])

    created_shipments = worker.created_shipments.order_by('-created_at')
    total_assigned    = created_shipments.count()
    total_delivered   = created_shipments.filter(status='delivered').count()
    total_in_transit  = created_shipments.filter(status='in_transit').count()
    total_received    = created_shipments.filter(status='received').count()

    receipts_generated = worker.generated_receipts.select_related('shipment').order_by('-created_at')
    total_receipts     = receipts_generated.count()

    status_updates     = ShipmentStatusUpdate.objects.filter(
        updated_by=worker
    ).select_related('shipment').order_by('-created_at')[:30]

    recent_shipments   = created_shipments.select_related('created_by')[:10]

    return render(request, 'admin_panel/worker_detail.html', {
        'worker':             worker,
        'total_assigned':     total_assigned,
        'total_delivered':    total_delivered,
        'total_in_transit':   total_in_transit,
        'total_received':     total_received,
        'total_receipts':     total_receipts,
        'receipts_generated': receipts_generated[:10],
        'status_updates':     status_updates,
        'recent_shipments':   recent_shipments,
    })


@admin_required
def worker_toggle_active(request, pk):
    """
    Activate/deactivate a worker account. Replaces the old dead-end
    inline form on the worker profile page (it had no submit control
    and posted to worker_edit, which requires the full edit form to
    validate). This is a dedicated, always-safe toggle.
    """
    worker = get_object_or_404(CustomUser, pk=pk, role__in=['agent', 'warehouse'])

    if request.method == 'POST':
        worker.is_active = not worker.is_active
        worker.save(update_fields=['is_active'])
        state = 'activated' if worker.is_active else 'deactivated'
        messages.success(
            request,
            f'{worker.get_full_name() or worker.username} has been {state}.'
        )
    return redirect('admin_panel:worker_detail', pk=worker.pk)


# --- RECEIPTS ------------------------------------------------

@receipt_permission_required
def receipt_list(request):
    from apps.core.utils.receipt import backfill_receipt_pdfs
    from django.db.models import Q

    q = request.GET.get('q', '').strip()
    status = request.GET.get('status', '').strip()

    receipts = Receipt.objects.select_related(
        'shipment', 'generated_by', 'approved_by'
    ).prefetch_related(
        # Powers the row-click modal's "Activity Trail" section — every
        # status update on this receipt's shipment, most recent first.
        Prefetch(
            'shipment__status_updates',
            queryset=ShipmentStatusUpdate.objects.select_related('updated_by').order_by('-created_at'),
        ),
        # Powers the modal's "Receipts Issued" section — every receipt
        # generated for this shipment, not just the one clicked.
        Prefetch(
            'shipment__receipts',
            queryset=Receipt.objects.select_related('generated_by').order_by('-created_at'),
        ),
    ).order_by('-created_at')

    if status:
        receipts = receipts.filter(status=status)
    if q:
        id_match = Q(pk=int(q)) if q.lstrip('0').isdigit() else Q()
        receipts = receipts.filter(
            id_match |
            Q(shipment__tracking_number__icontains=q) |
            Q(shipment__recipient_name__icontains=q)
        )

    paginator = Paginator(receipts, 20)
    receipts  = paginator.get_page(request.GET.get('page', 1))

    # Same backfill as agents.receipt_list: any receipt on this page that
    # predates pdf_file support (or whose PDF failed to generate at
    # creation time) gets generated lazily here instead of staying
    # "Not available" forever. Scoped to the current page only.
    # See apps/core/utils/receipt.py::backfill_receipt_pdfs for details.
    backfill_receipt_pdfs(receipts)

    return render(request, 'admin_panel/receipt_list.html', {
        'receipts': receipts,
        'q': q,
        'selected_status': status,
        'status_choices': Receipt.ReceiptStatus.choices,
        'last_manifest': ReceiptManifest.objects.select_related('created_by').first(),
        'unmanifested_count': Receipt.objects.filter(status='approved', manifests__isnull=True).count(),
    })


@receipt_permission_required
def receipt_bulk_download(request):
    """
    'Download All' on the receipts page. Bundles every receipt into a ZIP:
      - manifest_summary.pdf: a one-glance table of every receipt (tracking #,
        recipient, agent, paid/owed/total, status, date)
      - receipts/*.pdf: every individual receipt PDF, generated on the fly
        for any receipt that doesn't already have one saved.

    Ignores pagination deliberately — this exports everything, not just the
    current page, since a partial "download all" would defeat the purpose.
    """
    from apps.core.utils.receipt import build_receipts_zip

    receipts = Receipt.objects.select_related('shipment', 'generated_by').order_by('-created_at')

    if not receipts.exists():
        messages.warning(request, 'No receipts to export yet.')
        return redirect('admin_panel:receipt_list')

    zip_buffer = build_receipts_zip(list(receipts))
    filename = f'bsa_receipts_manifest_{timezone.now():%Y%m%d_%H%M}.zip'

    response = HttpResponse(zip_buffer.read(), content_type='application/zip')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


@receipt_permission_required
def receipt_generate(request, pk):
    """
    Admin can generate receipts directly too. Auto-finalized, same as agents —
    no separate approval step needed.

    Now captures currency/total_amount/amount_paid via ReceiptGenerateForm —
    previously receipts were created with no money data recorded at all.
    """
    shipment         = get_object_or_404(Shipment, pk=pk)
    existing_receipt = shipment.receipts.order_by('-created_at').first()
    if existing_receipt and request.method == 'GET':
        return redirect('admin_panel:shipment_edit', pk=shipment.pk)

    if request.method == 'POST':
        from apps.core.utils.receipt import generate_receipt_pdf
        form = ReceiptGenerateForm(request.POST, instance=existing_receipt)
        if form.is_valid():
            receipt = form.save(commit=False)
            receipt.shipment = shipment
            receipt.generated_by = request.user
            receipt.save()
            receipt.approve(request.user)
            try:
                generate_receipt_pdf(receipt)
                messages.success(request, f'Receipt generated for {shipment.tracking_number}.')
            except Exception as e:
                logger.exception('Failed to generate receipt PDF for shipment %s', shipment.tracking_number)
                messages.warning(request, f'Receipt saved but PDF failed: {e}')
            return redirect('admin_panel:receipt_list')
    else:
        form = ReceiptGenerateForm(instance=existing_receipt)

    return render(request, 'admin_panel/receipt_generate.html', {
        'shipment':         shipment,
        'existing_receipt': existing_receipt,
        'form':             form,
        'today':            timezone.now(),
    })


@receipt_permission_required
def receipt_approve(request, pk):
    """
    Kept as a manual override tool only — e.g. to fix a legacy pending
    receipt from before this change. Not part of the normal flow anymore.
    """
    if request.method == 'POST':
        receipt = get_object_or_404(Receipt, pk=pk)
        receipt.approve(request.user)
        from apps.core.utils.notifications import refresh_notification_counts
        refresh_notification_counts()
        messages.success(request, f'Receipt #{receipt.pk} approved.')
    return redirect('admin_panel:receipt_list')

@admin_required
def worker_reset_password(request, pk):
    """Admin sets a new password for an agent/warehouse worker (no email needed)."""
    import secrets, string
    from django.contrib.auth.password_validation import validate_password
    from django.core.exceptions import ValidationError
    worker = get_object_or_404(CustomUser, pk=pk, role__in=['agent', 'warehouse'])
    suggested = ''.join(secrets.choice(string.ascii_letters + string.digits) for _ in range(10)) + '#7'
    if request.method == 'POST':
        pwd = request.POST.get('new_password', '').strip()
        try:
            validate_password(pwd, worker)
        except ValidationError as e:
            messages.error(request, ' '.join(e.messages))
            return render(request, 'admin_panel/worker_reset_password.html', {'worker': worker, 'suggested': pwd})
        worker.set_password(pwd)
        worker.failed_login_attempts = 0
        worker.locked_until = None
        worker.save()
        logger.info('Password reset for %s by admin %s', worker.username, request.user.username)
        return render(request, 'admin_panel/worker_reset_password.html', {'worker': worker, 'done': True, 'new_password': pwd})
    return render(request, 'admin_panel/worker_reset_password.html', {'worker': worker, 'suggested': suggested})


# --- REPORTS -------------------------------------------------

@admin_required
def reports(request):
    """
    Shipments received + receipts generated for any period, grouped by day or
    month, with money totals per currency and a CSV download.
    """
    import csv
    from datetime import date, timedelta
    from decimal import Decimal

    def local_date(dt):
        return (timezone.localtime(dt) if timezone.is_aware(dt) else dt).date()

    def parse_d(value):
        try:
            return date.fromisoformat((value or '').strip())
        except ValueError:
            return None

    SYMBOLS = {'GBP': '\u00a3', 'GHS': '\u20b5'}
    today = local_date(timezone.now())

    preset = request.GET.get('preset', '')
    d_from = parse_d(request.GET.get('from'))
    d_to = parse_d(request.GET.get('to'))
    if preset == 'today':
        d_from = d_to = today
    elif preset == 'yesterday':
        d_from = d_to = today - timedelta(days=1)
    elif preset == 'week':
        d_from, d_to = today - timedelta(days=today.weekday()), today
    elif preset == 'month':
        d_from, d_to = today.replace(day=1), today
    elif preset == 'last_month':
        d_to = today.replace(day=1) - timedelta(days=1)
        d_from = d_to.replace(day=1)
    elif preset == 'year':
        d_from, d_to = today.replace(month=1, day=1), today
    elif preset == 'all':
        first = Shipment.objects.order_by('created_at').values_list('created_at', flat=True).first()
        d_from, d_to = (local_date(first) if first else today), today
    if not d_from and not d_to:
        d_from, d_to, preset = today.replace(day=1), today, 'month'
    d_from = d_from or d_to
    d_to = d_to or d_from
    if d_from > d_to:
        d_from, d_to = d_to, d_from

    group = request.GET.get('group')
    if group not in ('day', 'month'):
        group = 'month' if (d_to - d_from).days > 62 else 'day'

    status = request.GET.get('status', '')
    if status not in dict(Shipment.Status.choices):
        status = ''
    try:
        worker = int(request.GET.get('worker') or 0)
    except ValueError:
        worker = 0

    shipments_qs = Shipment.objects.filter(
        created_at__date__gte=d_from, created_at__date__lte=d_to,
    )
    receipts_qs = Receipt.objects.filter(
        created_at__date__gte=d_from, created_at__date__lte=d_to,
    )
    if status:
        shipments_qs = shipments_qs.filter(status=status)
        receipts_qs = receipts_qs.filter(shipment__status=status)
    if worker:
        shipments_qs = shipments_qs.filter(created_by_id=worker)
        receipts_qs = receipts_qs.filter(generated_by_id=worker)

    shipments = list(
        shipments_qs.select_related('created_by')
        .prefetch_related(Prefetch('receipts', queryset=Receipt.objects.select_related('generated_by').order_by('-created_at')))
        .order_by('-created_at')
    )
    receipts_all = list(receipts_qs.select_related('shipment'))
    receipts = [r for r in receipts_all if r.status == Receipt.ReceiptStatus.APPROVED]
    status_counts = {
        'pending': sum(1 for r in receipts_all if r.status == Receipt.ReceiptStatus.PENDING),
        'approved': len(receipts),
        'rejected': sum(1 for r in receipts_all if r.status == Receipt.ReceiptStatus.REJECTED),
    }

    def person(u):
        if not u:
            return ''
        return (u.get_full_name() or u.username or '').strip()

    # ---- CSV download -------------------------------------------------
    if request.GET.get('export') == 'csv':
        response = HttpResponse(content_type='text/csv; charset=utf-8')
        response['Content-Disposition'] = (
            f'attachment; filename="BSA_report_{d_from.isoformat()}_to_{d_to.isoformat()}.csv"'
        )
        response.write('\ufeff')  # so Excel reads UTF-8 properly
        w = csv.writer(response)
        w.writerow(['Date received', 'Tracking No', 'Receipt No', 'Sender', 'Sender phone',
                    'Recipient', 'Recipient phone', 'City', 'Items', 'Total quantity',
                    'Status', 'Registered by', 'Currency', 'Total', 'Paid', 'Owed', 'Receipt status', 'Receipt generated by', 'Remarks'])
        for s in shipments:
            for r in (list(s.receipts.all()) or [None]):
                w.writerow([
                    local_date(s.created_at).isoformat(), s.tracking_number,
                    r.receipt_number if r else '',
                    s.sender_name, s.sender_phone, s.recipient_name, s.recipient_phone,
                    s.recipient_city, s.description, s.quantity, s.get_status_display(),
                    person(s.created_by),
                    r.currency if r else '',
                    f'{r.total_amount:.2f}' if r else '',
                    f'{r.amount_paid:.2f}' if r else '',
                    f'{r.amount_owed:.2f}' if r else '',
                    r.get_status_display() if r else '',
                    person(r.generated_by) if r else '',
                    (s.remarks or '').replace('\n', ' | '),
                ])
        return response

    # ---- summary + breakdown -----------------------------------------
    cur_codes = sorted({r.currency for r in receipts}) or ['GBP']

    def key_for(dt):
        d = local_date(dt)
        return d.strftime('%Y-%m') if group == 'month' else d.isoformat()

    def label_for(key):
        if group == 'month':
            y, m = key.split('-')
            return date(int(y), int(m), 1).strftime('%B %Y')
        return date.fromisoformat(key).strftime('%a %d %b %Y')

    periods = {}

    def bucket(dt):
        k = key_for(dt)
        if k not in periods:
            periods[k] = {
                'key': k, 'label': label_for(k), 'shipments': 0, 'qty': 0, 'receipts': 0,
                'money': {c: {'total': Decimal('0'), 'paid': Decimal('0')} for c in cur_codes},
            }
        return periods[k]

    for s in shipments:
        b = bucket(s.created_at)
        b['shipments'] += 1
        b['qty'] += s.quantity or 0
    for r in receipts:
        b = bucket(r.created_at)
        b['receipts'] += 1
        b['money'][r.currency]['total'] += r.total_amount
        b['money'][r.currency]['paid'] += r.amount_paid

    period_rows = []
    for k in sorted(periods):
        b = periods[k]
        b['money'] = [
            {'code': c, 'sym': SYMBOLS.get(c, c), 'total': b['money'][c]['total'], 'paid': b['money'][c]['paid']}
            for c in cur_codes
        ]
        period_rows.append(b)

    money = []
    for c in cur_codes:
        total = sum((r.total_amount for r in receipts if r.currency == c), Decimal('0'))
        paid = sum((r.amount_paid for r in receipts if r.currency == c), Decimal('0'))
        money.append({'code': c, 'sym': SYMBOLS.get(c, c), 'total': total, 'paid': paid, 'owed': total - paid})

    summary = {
        'shipments': len(shipments),
        'qty': sum(s.quantity or 0 for s in shipments),
        'receipts': len(receipts),
        'delivered': sum(1 for s in shipments if s.status == Shipment.Status.DELIVERED),
    }

    DETAIL_LIMIT = 500
    detail = []
    for s in shipments[:DETAIL_LIMIT]:
        r = next(iter(s.receipts.all()), None)
        detail.append({
            's': s, 'r': r, 'by': person(s.created_by),
            'sym': SYMBOLS.get(r.currency, r.currency) if r else '',
        })

    workers = CustomUser.objects.filter(Q(created_shipments__isnull=False) | Q(generated_receipts__isnull=False)).distinct().order_by('username')

    from apps.shipments.models import ReceiptManifest
    manifests = list(
        ReceiptManifest.objects.select_related('created_by')
        .filter(created_at__date__gte=d_from, created_at__date__lte=d_to).order_by('created_at')
    )
    from apps.core.receipt_views import _manifest_rows
    for _m in manifests:
        _rows = _manifest_rows(_m)
        _m.total = len(_rows)
        _m.done = sum(1 for _r, _s in _rows if _s.status == 'delivered')
        _m.pending = _m.total - _m.done
    unmanifested = Receipt.objects.filter(status='approved', manifests__isnull=True).count()

    return render(request, 'admin_panel/reports.html', {
        'manifests': manifests, 'unmanifested': unmanifested,
        'd_from': d_from, 'd_to': d_to, 'preset': preset, 'group': group,
        'status': status, 'worker': worker,
        'statuses': Shipment.Status.choices, 'workers': workers,
        'status_counts': status_counts, 'summary': summary, 'money': money, 'cur_codes': cur_codes,
        'periods': period_rows, 'detail': detail,
        'detail_truncated': len(shipments) > DETAIL_LIMIT, 'detail_total': len(shipments),
    })


# --- RECEIPT MANIFEST ------------------------------------------
# A manifest is a SAVED BATCH of receipts (Manifest 1, Manifest 2, ...). Creating one
# takes every receipt that is not in an earlier manifest, so no batch is ever missed.

def _local_date(dt):
    return (timezone.localtime(dt) if timezone.is_aware(dt) else dt).date()


@receipt_permission_required
def receipt_manifest(request):
    from decimal import Decimal
    from apps.core.utils.receipt import backfill_receipt_pdfs
    from apps.shipments.models import ReceiptManifest

    manifests = list(ReceiptManifest.objects.select_related('created_by')[:60])
    pending = list(
        Receipt.objects.filter(status='approved', manifests__isnull=True).select_related('shipment').order_by('pk')[:300]
    )
    pending_total = Receipt.objects.filter(status='approved', manifests__isnull=True).count()
    backfill_receipt_pdfs([r for r in pending if not r.pdf_file])

    SYMBOLS = {'GBP': '\u00a3', 'GHS': '\u20b5'}
    money = []
    for code in sorted({r.currency for r in pending}):
        rows = [r for r in pending if r.currency == code]
        billed = sum((r.total_amount for r in rows), Decimal('0'))
        paid = sum((r.amount_paid for r in rows), Decimal('0'))
        money.append({'code': code, 'sym': SYMBOLS.get(code, code), 'billed': billed,
                      'paid': paid, 'owed': billed - paid})

    created = None
    if request.GET.get('created', '').isdigit():
        created = next((m for m in manifests if m.pk == int(request.GET['created'])), None)

    return render(request, 'admin_panel/receipt_manifest.html', {
        'manifests': manifests, 'pending': pending, 'pending_total': pending_total,
        'money': money, 'created': created, 'awaiting': Receipt.objects.filter(status='pending').count(), 'today': _local_date(timezone.now()),
    })


@receipt_permission_required
def receipt_manifest_create(request):
    from datetime import date
    from django.core.files.base import ContentFile
    from apps.core.utils.receipt import generate_receipts_combined_pdf
    from apps.shipments.models import ReceiptManifest

    if request.method != 'POST':
        return redirect('admin_panel:receipt_manifest')

    def parse_d(value):
        try:
            return date.fromisoformat((value or '').strip())
        except ValueError:
            return None

    qs = (Receipt.objects.select_related('shipment')
          .filter(status=Receipt.ReceiptStatus.APPROVED, manifests__isnull=True)
          .order_by('pk'))
    d_from = d_to = None
    if request.POST.get('mode') == 'period':
        d_from, d_to = parse_d(request.POST.get('from')), parse_d(request.POST.get('to'))
        if not d_from and not d_to:
            messages.error(request, 'Choose at least one date for the period.')
            return redirect('admin_panel:receipt_manifest')
        if d_from:
            qs = qs.filter(created_at__date__gte=d_from)
        if d_to:
            qs = qs.filter(created_at__date__lte=d_to)

    receipts = list(qs)
    if not receipts:
        messages.warning(request, 'There are no new receipts to put in a manifest yet.')
        return redirect('admin_panel:receipt_manifest')

    manifest = ReceiptManifest.objects.create(
        created_by=request.user, receipt_count=len(receipts), period_start=d_from, period_end=d_to,
    )
    manifest.receipts.set(receipts)
    try:
        buf = generate_receipts_combined_pdf(receipts)
        manifest.pdf_file.save(f'manifest_{manifest.pk:04d}.pdf', ContentFile(buf.read()), save=True)
    except Exception:
        logger.exception('Could not store the PDF for manifest %s', manifest.pk)

    messages.success(request, f'Manifest {manifest.pk} created with {len(receipts)} receipts.')
    return redirect(reverse('admin_panel:receipt_manifest') + f'?created={manifest.pk}')


@receipt_permission_required
def receipt_manifest_file(request, pk):
    from apps.core.utils.receipt import generate_receipts_combined_pdf
    from apps.shipments.models import ReceiptManifest

    manifest = get_object_or_404(ReceiptManifest, pk=pk)
    data = None
    if manifest.pdf_file:
        try:
            manifest.pdf_file.open('rb')
            data = manifest.pdf_file.read()
            manifest.pdf_file.close()
        except Exception:
            data = None
    if data is None:
        buf = generate_receipts_combined_pdf(list(manifest.receipts.select_related('shipment').order_by('pk')))
        data = buf.read()
    disposition = 'attachment' if request.GET.get('download') == '1' else 'inline'
    response = HttpResponse(data, content_type='application/pdf')
    response['Content-Disposition'] = f'{disposition}; filename="BSA_Manifest_{manifest.pk:04d}.pdf"'
    response['Cache-Control'] = 'no-store'
    return response


@receipt_permission_required
def receipt_manifest_pdf(request):
    """Every receipt in one PDF (kept for old links)."""
    from apps.core.utils.receipt import generate_receipts_combined_pdf

    receipts = list(Receipt.objects.select_related('shipment').order_by('pk'))
    if not receipts:
        messages.warning(request, 'No receipts to show yet.')
        return redirect('admin_panel:receipt_manifest')
    buf = generate_receipts_combined_pdf(receipts)
    disposition = 'attachment' if request.GET.get('download') == '1' else 'inline'
    response = HttpResponse(buf.read(), content_type='application/pdf')
    response['Content-Disposition'] = f'{disposition}; filename="bsa_all_receipts_{timezone.now():%Y%m%d_%H%M}.pdf"'
    response['Cache-Control'] = 'no-store'
    return response


# --- WHATSAPP STATUS ---------------------------------------------

@receipt_permission_required
def whatsapp_status(request, pk):
    """Remember whether the sender / receiver is on WhatsApp (POST who=sender|receiver value=yes|no)."""
    from django.http import JsonResponse

    if request.method != 'POST':
        return JsonResponse({'ok': False}, status=405)
    shipment = get_object_or_404(Shipment, pk=pk)
    who, value = request.POST.get('who'), request.POST.get('value')
    if who not in ('sender', 'receiver') or value not in ('yes', 'no'):
        return JsonResponse({'ok': False}, status=400)
    field = 'sender_whatsapp' if who == 'sender' else 'recipient_whatsapp'
    setattr(shipment, field, value == 'yes')
    shipment.save(update_fields=[field])
    return JsonResponse({'ok': True, 'who': who, 'value': value})


@receipt_permission_required
def shipment_set_status(request, pk):
    shipment = get_object_or_404(Shipment, pk=pk)
    new_status = request.POST.get('status')
    if request.method == 'POST' and new_status in dict(Shipment.Status.choices) and new_status != shipment.status:
        shipment.status = new_status
        shipment.save(update_fields=['status', 'updated_at'])
        ShipmentStatusUpdate.objects.create(shipment=shipment, status=new_status, updated_by=request.user)
        from apps.core.utils.refresh import refresh_documents
        refresh_documents(shipment)
        messages.success(request, f'Status updated to {shipment.get_status_display()}.')
    return redirect(reverse('admin_panel:shipment_detail', args=[pk]) + '?details=1')


@receipt_permission_required
def manifest_share_info(request):
    from django.core import signing
    from django.http import JsonResponse
    from django.urls import reverse
    if request.method != 'POST':
        return JsonResponse({'ok': False}, status=405)
    pick = request.POST.get('manifest', '')
    if not pick and Receipt.objects.filter(status='approved', manifests__isnull=True).exists():
        receipt_manifest_create(request)
    qs = ReceiptManifest.objects.filter(pk=pick) if pick.isdigit() else ReceiptManifest.objects.order_by('-pk')
    m = qs.first()
    if not m:
        return JsonResponse({'ok': False, 'message': 'No receipts yet.'})
    token = signing.dumps({'m': m.pk}, salt='bsa.manifest.share.v1')
    people = CustomUser.objects.filter(role__in=['agent', 'warehouse'], is_active=True).exclude(phone='')
    return JsonResponse({
        'ok': True, 'number': m.pk,
        'all': [{'id': x.pk, 'label': 'Manifest %d - %s' % (x.pk, timezone.localtime(x.created_at).strftime('%d %b'))} for x in ReceiptManifest.objects.order_by('-pk')], 'count': m.receipt_count,
        'print_url': reverse('admin_panel:receipt_manifest_file', args=[m.pk]),
        'share_url': request.build_absolute_uri(reverse('manifest_shared', args=[token])),
        'people': [{'name': u.get_full_name() or u.username, 'phone': str(u.phone), 'role': u.get_role_display()} for u in people if u.phone],
    })
