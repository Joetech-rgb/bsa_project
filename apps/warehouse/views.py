from django.utils import timezone
from django.http import HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from apps.accounts.decorators import warehouse_required
from apps.shipments.models import Shipment, ShipmentStatusUpdate, ShipmentItem, Receipt
import logging

logger = logging.getLogger('apps.warehouse')


@warehouse_required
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
    return render(request, 'warehouse/dashboard.html', context)


@warehouse_required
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

    return render(request, 'warehouse/shipment_list.html', {
        'shipments':       shipments,
        'status_choices':  Shipment.Status.choices,
        'q':               q,
        'selected_status': status,
    })


@warehouse_required
def shipment_create(request):
    """
    Full parity with admin_panel.shipment_create: sets created_by to the
    logged-in warehouse worker, saves item lines via save_shipment_items,
    and auto-generates + auto-approves a receipt using the real
    total_amount/amount_paid entered on the form (not zero defaults).
    """
    from .forms import WarehouseShipmentForm
    from apps.core.utils.receipt import generate_receipt_pdf
    from apps.shipments.utils_items import save_shipment_items

    if request.method == 'POST':
        form = WarehouseShipmentForm(request.POST)
        if form.is_valid():
            shipment = form.save(commit=False)
            shipment.created_by = request.user
            shipment.save()
            save_shipment_items(request, shipment)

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
            return redirect(reverse('warehouse:shipment_detail', kwargs={'pk': shipment.pk}) + '?created=1')
    else:
        form = WarehouseShipmentForm()

    return render(request, 'warehouse/shipment_create.html', {'form': form})


@warehouse_required
def shipment_detail(request, pk):
    shipment = get_object_or_404(Shipment, pk=pk)
    updates  = shipment.status_updates.select_related('updated_by').order_by('-created_at')
    receipts = shipment.receipts.order_by('-created_at')
    return render(request, 'warehouse/shipment_detail.html', {
        'shipment': shipment,
        'updates':  updates,
        'receipts': receipts,
    })


@warehouse_required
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
    return redirect('warehouse:shipment_detail', pk=pk)


@warehouse_required
def shipment_edit(request, pk):
    from .forms import WarehouseShipmentForm
    from apps.shipments.utils_items import save_shipment_items
    shipment = get_object_or_404(Shipment, pk=pk)
    old_status = shipment.status

    if request.method == 'POST':
        form = WarehouseShipmentForm(request.POST, instance=shipment)
        if form.is_valid():
            updated = form.save()
            save_shipment_items(request, updated)
            if updated.status != old_status:
                ShipmentStatusUpdate.objects.create(
                    shipment=updated,
                    status=updated.status,
                    updated_by=request.user,
                    note=f'Status updated by warehouse from {old_status} to {updated.status}.',
                )
            messages.success(request, 'Shipment updated.')
            return redirect('warehouse:shipment_detail', pk=shipment.pk)
    else:
        form = WarehouseShipmentForm(instance=shipment)

    return render(request, 'warehouse/shipment_create.html', {
        'form': form, 'shipment': shipment, 'items': shipment.items.all(),
    })


@warehouse_required
def receipt_generate(request, pk):
    """
    Mirrors admin_panel.receipt_generate: captures currency/total_amount/
    amount_paid via ReceiptGenerateForm, auto-finalizes (no separate
    approval step), and (re)generates the PDF. Used from Quick Actions
    and from the post-create popup's "Edit Receipt" button.
    """
    from apps.shipments.forms import ReceiptGenerateForm
    from apps.core.utils.receipt import generate_receipt_pdf

    shipment = get_object_or_404(Shipment, pk=pk)
    existing_receipt = shipment.receipts.order_by('-created_at').first()

    if request.method == 'POST':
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
            return redirect('warehouse:shipment_detail', pk=shipment.pk)
    else:
        form = ReceiptGenerateForm(instance=existing_receipt)

    return render(request, 'warehouse/receipt_generate.html', {
        'shipment':         shipment,
        'existing_receipt': existing_receipt,
        'form':             form,
    })


@warehouse_required
def profile(request):
    worker = request.user
    if request.method == 'POST':
        worker.phone    = request.POST.get('phone', worker.phone)
        worker.location = request.POST.get('location', worker.location)
        worker.save(update_fields=['phone', 'location'])
        messages.success(request, 'Profile updated.')
        return redirect('warehouse:profile')
    return render(request, 'warehouse/profile.html', {'worker': worker})


@warehouse_required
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
            Q(shipment__tracking_number__icontains=q) |
            Q(shipment__recipient_name__icontains=q)
        )

    paginator = Paginator(receipts, 20)
    receipts = paginator.get_page(request.GET.get('page', 1))

    for receipt in receipts:
        if not receipt.pdf_file:
            try:
                generate_receipt_pdf(receipt)
            except Exception:
                logger.exception('Failed to generate receipt PDF for receipt #%s', receipt.pk)

    return render(request, 'warehouse/receipt_list.html', {
        'receipts': receipts,
        'q': q,
        'selected_status': status,
        'status_choices': Receipt.ReceiptStatus.choices,
    })


@warehouse_required
def receipt_bulk_download(request):
    """
    'Download All' manifest export for warehouse — mirrors admin_panel's
    receipt_bulk_download exactly, reusing the same build_receipts_zip
    util (manifest_summary.pdf + every individual receipt PDF).
    """
    from apps.core.utils.receipt import build_receipts_zip
    from django.http import HttpResponse
    from django.utils import timezone

    receipts = Receipt.objects.select_related('shipment', 'generated_by').order_by('-created_at')

    if not receipts.exists():
        messages.warning(request, 'No receipts to export yet.')
        return redirect('warehouse:receipt_list')

    zip_buffer = build_receipts_zip(list(receipts))
    filename = f'bsa_warehouse_receipts_manifest_{timezone.now():%Y%m%d_%H%M}.zip'

    response = HttpResponse(zip_buffer.read(), content_type='application/zip')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


# --- WHATSAPP STATUS ---------------------------------------------

@warehouse_required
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


# --- RECEIPT MANIFEST (copied from admin panel) ---
@warehouse_required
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

    return render(request, 'warehouse/receipt_manifest.html', {
        'manifests': manifests, 'pending': pending, 'pending_total': pending_total,
        'money': money, 'created': created, 'awaiting': Receipt.objects.filter(status='pending').count(), 'today': _local_date(timezone.now()),
    })


@warehouse_required
def receipt_manifest_create(request):
    from datetime import date
    from django.core.files.base import ContentFile
    from apps.core.utils.receipt import generate_receipts_combined_pdf
    from apps.shipments.models import ReceiptManifest

    if request.method != 'POST':
        return redirect('warehouse:receipt_manifest')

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
            return redirect('warehouse:receipt_manifest')
        if d_from:
            qs = qs.filter(created_at__date__gte=d_from)
        if d_to:
            qs = qs.filter(created_at__date__lte=d_to)

    receipts = list(qs)
    if not receipts:
        messages.warning(request, 'There are no new receipts to put in a manifest yet.')
        return redirect('warehouse:receipt_manifest')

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
    return redirect(reverse('warehouse:receipt_manifest') + f'?created={manifest.pk}')


@warehouse_required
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


@warehouse_required
def receipt_manifest_pdf(request):
    """Every receipt in one PDF (kept for old links)."""
    from apps.core.utils.receipt import generate_receipts_combined_pdf

    receipts = list(Receipt.objects.select_related('shipment').order_by('pk'))
    if not receipts:
        messages.warning(request, 'No receipts to show yet.')
        return redirect('warehouse:receipt_manifest')
    buf = generate_receipts_combined_pdf(receipts)
    disposition = 'attachment' if request.GET.get('download') == '1' else 'inline'
    response = HttpResponse(buf.read(), content_type='application/pdf')
    response['Content-Disposition'] = f'{disposition}; filename="bsa_all_receipts_{timezone.now():%Y%m%d_%H%M}.pdf"'
    response['Cache-Control'] = 'no-store'
    return response


def _local_date(dt):
    return (timezone.localtime(dt) if timezone.is_aware(dt) else dt).date()
