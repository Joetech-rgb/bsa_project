from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.utils import timezone
from apps.accounts.decorators import agent_required
from apps.shipments.models import Shipment, ShipmentStatusUpdate, Receipt
from apps.shipments.forms import ReceiptGenerateForm
import logging

logger = logging.getLogger('apps.agents')


@agent_required
def dashboard(request):
    worker = request.user
    all_shipments = Shipment.objects.all().order_by('-created_at')

    context = {
        'worker':                  worker,
        'agent_total':             all_shipments.count(),
        'agent_delivered':         all_shipments.filter(status='delivered').count(),
        'agent_transit':           all_shipments.filter(status='in_transit').count(),
        'total_pending':           all_shipments.filter(status='received').count(),
        'recent_agent_shipments':  all_shipments[:8],
        'agent_pending_receipts':  Shipment.objects.filter(receipts__isnull=True).distinct().count(),
        'status_summary': [
            ('Received',         all_shipments.filter(status='received').count()),
            ('Packed',           all_shipments.filter(status='packed').count()),
            ('Dispatched',       all_shipments.filter(status='dispatched').count()),
            ('In Transit',       all_shipments.filter(status='in_transit').count()),
            ('Arrived',          all_shipments.filter(status='arrived').count()),
            ('Picked Up at Port', all_shipments.filter(status='picked_up_port').count()),
            ('At Warehouse',     all_shipments.filter(status='at_warehouse').count()),
            ('Out for Delivery', all_shipments.filter(status='out_for_delivery').count()),
            ('Delivered',        all_shipments.filter(status='delivered').count()),
            ('On Hold',          all_shipments.filter(status='held').count()),
        ],
    }
    return render(request, 'agents/dashboard.html', context)


@agent_required
def shipment_list(request):
    qs     = Shipment.objects.all().order_by('-created_at')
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

    return render(request, 'agents/shipment_list.html', {
        'shipments':       shipments,
        'status_choices':  Shipment.Status.choices,
        'q':               q,
        'selected_status': status,
    })


@agent_required
def shipment_detail(request, pk):
    shipment = get_object_or_404(Shipment, pk=pk)
    updates  = shipment.status_updates.select_related('updated_by').order_by('-created_at')
    receipts = shipment.receipts.order_by('-created_at')
    if request.method == 'GET' and not any(k in request.GET for k in ('details', 'created', 'share')):
        from apps.core.receipt_views import user_can_view_receipt
        latest = receipts.first()
        if latest and latest.status == 'approved' and user_can_view_receipt(request.user, latest):
            return redirect('/view/?f=/receipts/%d/pdf/' % latest.pk)
    return render(request, 'agents/shipment_detail.html', {
        'shipment': shipment,
        'updates':  updates,
        'receipts': receipts,
    })


@agent_required
def update_status(request, pk):
    shipment = get_object_or_404(Shipment, pk=pk)
    if request.method == 'POST':
        new_status = request.POST.get('status')
        note       = request.POST.get('note', '')
        location   = request.POST.get('location', '')
        if new_status in dict(Shipment.Status.choices):
            shipment.status = new_status
            shipment.save(update_fields=['status', 'updated_at'])
            ShipmentStatusUpdate.objects.create(
                shipment=shipment,
                status=new_status,
                note=note,
                location=location,
                updated_by=request.user,
            )
            messages.success(request, f'Status updated to {shipment.get_status_display()}.')
        else:
            messages.error(request, 'Invalid status.')
    from django.urls import reverse
    return redirect(reverse('agents:shipment_detail', args=[pk]) + '?details=1')


@agent_required
def profile(request):
    worker = request.user
    if request.method == 'POST':
        worker.phone    = request.POST.get('phone', worker.phone)
        worker.location = request.POST.get('location', worker.location)
        worker.save(update_fields=['phone', 'location'])
        messages.success(request, 'Profile updated.')
        return redirect('agents:profile')
    return render(request, 'agents/profile.html', {'worker': worker})


@agent_required
def shipment_edit(request, pk):
    """
    Full shipment edit for agents — sender/receiver/description/etc, not
    just the status-only update_status view above. Mirrors admin_panel's
    shipment_edit: logs a ShipmentStatusUpdate if status changed here too,
    so the admin's activity feed (worker_detail) still picks it up even
    though the edit happened through this form rather than update_status.
    """
    from .forms import AgentShipmentForm
    shipment = get_object_or_404(Shipment, pk=pk)
    old_status = shipment.status

    if request.method == 'POST':
        form = AgentShipmentForm(request.POST, instance=shipment)
        if form.is_valid():
            updated = form.save()
            if updated.status != old_status:
                ShipmentStatusUpdate.objects.create(
                    shipment=updated,
                    status=updated.status,
                    updated_by=request.user,
                    note=f'Status updated by agent from {old_status} to {updated.status}.',
                )
            messages.success(request, 'Shipment updated.')
            return redirect('agents:shipment_detail', pk=shipment.pk)
    else:
        form = AgentShipmentForm(instance=shipment)

    return render(request, 'agents/shipment_create.html', {'form': form, 'shipment': shipment})


@agent_required
def receipt_list(request):
    from apps.core.utils.receipt import generate_receipt_pdf
    from django.db.models import Q

    q = request.GET.get('q', '').strip()
    status = request.GET.get('status', '').strip()

    receipts = Receipt.objects.all().select_related(
        'shipment', 'generated_by', 'approved_by'
    ).order_by('-created_at')

    if status:
        receipts = receipts.filter(status=status)
    if q:
        receipts = receipts.filter(
            Q(receipt_number__icontains=q) |
            Q(shipment__tracking_number__icontains=q) |
            Q(shipment__recipient_name__icontains=q)
        )

    paginator = Paginator(receipts, 20)
    receipts = paginator.get_page(request.GET.get('page', 1))

    # Backfill: receipts created before pdf_file support existed (or whose
    # PDF failed to generate at creation time) have no file on disk. Rather
    # than showing "Not available" forever, generate it lazily here — but
    # only for the current page, not the whole table, to keep this cheap.
    for receipt in receipts:
        if not receipt.pdf_file:
            try:
                generate_receipt_pdf(receipt)
            except Exception:
                # Template already handles missing pdf_file by showing "Not available",
                # but we still log so a persistent PDF failure doesn't go unnoticed.
                logger.exception('Failed to generate receipt PDF for receipt #%s', receipt.pk)

    return render(request, 'agents/receipt_list.html', {
        'receipts': receipts,
        'q': q,
        'selected_status': status,
        'status_choices': Receipt.ReceiptStatus.choices,
    })


# --- MANIFESTS (view only) ---
from django.shortcuts import render as _render, get_object_or_404 as _get404
from django.http import HttpResponse as _HttpResponse
from apps.accounts.decorators import agent_required as _agent_required


@_agent_required
def manifest_list(request):
    from apps.shipments.models import ReceiptManifest
    manifests = list(ReceiptManifest.objects.select_related('created_by')[:100])
    return _render(request, 'agents/manifest_list.html', {
        'manifests': manifests, 'manifest_total': ReceiptManifest.objects.count(),
    })


@_agent_required
def manifest_file(request, pk):
    from apps.shipments.models import ReceiptManifest
    from apps.core.utils.receipt import generate_receipts_combined_pdf
    manifest = _get404(ReceiptManifest, pk=pk)
    data = None
    if manifest.pdf_file:
        try:
            manifest.pdf_file.open('rb')
            data = manifest.pdf_file.read()
            manifest.pdf_file.close()
        except Exception:
            data = None
    if data is None:
        data = generate_receipts_combined_pdf(
            list(manifest.receipts.select_related('shipment').order_by('pk'))).read()
    response = _HttpResponse(data, content_type='application/pdf')
    kind = 'attachment' if request.GET.get('download') == '1' else 'inline'
    response['Content-Disposition'] = f'{kind}; filename="BSA_Manifest_{manifest.pk:04d}.pdf"'
    response['Cache-Control'] = 'private, no-store'
    return response
