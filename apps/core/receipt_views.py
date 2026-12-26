"""
Authorised delivery of receipt PDFs.

Receipt PDFs contain customer details and must never be served from /media/.
- receipt_pdf:    logged-in staff only, and only for receipts they may see.
- receipt_shared: signed, expiring link used to send one receipt to a customer
                  (for example over WhatsApp). Anyone holding the link can open
                  that one receipt until it expires.
"""
import logging

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse_lazy
from django.views.decorators.cache import never_cache

from apps.shipments.models import Receipt

logger = logging.getLogger('apps.core')

SHARE_SALT = 'bsa.receipt.share.v1'


def share_max_age():
    return int(getattr(settings, 'RECEIPT_SHARE_DAYS', 30)) * 86400


def make_share_token(receipt):
    return signing.dumps({'r': receipt.pk}, salt=SHARE_SALT, compress=True)


def user_can_view_receipt(user, receipt):
    """Admin: all. Warehouse (UK team): all. Agent: only their own."""
    if not (user.is_authenticated and user.is_active):
        return False
    if user.is_admin_user:
        return True
    if not user.is_approved:
        return False
    if user.is_warehouse_user:
        return True
    if user.is_agent_user:
        if receipt.generated_by_id == user.pk:
            return True
        if receipt.shipment.created_by_id == user.pk:
            return True
    return False


def _pdf_response(receipt, as_attachment=False):
    if not receipt.pdf_file:
        raise Http404('No PDF for this receipt.')
    try:
        handle = receipt.pdf_file.open('rb')
    except (FileNotFoundError, OSError, ValueError):
        logger.error('Receipt %s: PDF missing on disk (%s)', receipt.pk, receipt.pdf_file.name)
        raise Http404('PDF file not found.')
    response = FileResponse(
        handle,
        content_type='application/pdf',
        as_attachment=as_attachment,
        filename='receipt_%s.pdf' % receipt.receipt_number,
    )
    response['Cache-Control'] = 'private, no-store'
    response['X-Content-Type-Options'] = 'nosniff'
    return response


@never_cache
@login_required(login_url=reverse_lazy('accounts:login'))
def receipt_pdf(request, pk):
    receipt = get_object_or_404(Receipt.objects.select_related('shipment'), pk=pk)
    if not user_can_view_receipt(request.user, receipt):
        logger.warning(
            'Receipt access denied: user=%s role=%s receipt=%s',
            request.user.username, request.user.role, receipt.pk,
        )
        raise PermissionDenied
    return _pdf_response(receipt, as_attachment=request.GET.get('download') == '1')


@never_cache
def receipt_shared(request, token):
    try:
        data = signing.loads(token, salt=SHARE_SALT, max_age=share_max_age())
    except signing.SignatureExpired:
        return HttpResponse(
            'This receipt link has expired. Please contact BSA Door to Door for a new copy.',
            status=410, content_type='text/plain; charset=utf-8',
        )
    except signing.BadSignature:
        raise Http404
    receipt = get_object_or_404(Receipt, pk=data.get('r'))
    if receipt.status != Receipt.ReceiptStatus.APPROVED:
        raise Http404
    return _pdf_response(receipt)


def receipts_blocked(request, *args, **kwargs):
    """Direct /media/receipts/... access is never allowed."""
    raise Http404

def _manifest_pdf_handle(m):
    """Stored PDF if it exists, otherwise build it now from the receipts in the manifest."""
    if m.pdf_file:
        try:
            return m.pdf_file.open('rb')
        except (OSError, ValueError):
            pass
    from io import BytesIO
    from apps.core.utils.receipt import generate_receipts_combined_pdf
    receipts = list(m.receipts.select_related('shipment').order_by('pk'))
    if not receipts:
        raise Http404
    return BytesIO(generate_receipts_combined_pdf(receipts).read())


@never_cache
def manifest_shared(request, token):
    from apps.shipments.models import ReceiptManifest
    try:
        data = signing.loads(token, salt='bsa.manifest.share.v1', max_age=7 * 86400)
    except signing.BadSignature:
        return HttpResponse('This manifest link is invalid or has expired.', status=410, content_type='text/plain')
    m = get_object_or_404(ReceiptManifest, pk=data.get('m'))
    handle = _manifest_pdf_handle(m)
    response = FileResponse(handle, content_type='application/pdf', filename='BSA_Manifest_%04d.pdf' % m.pk)
    response['Cache-Control'] = 'private, no-store'
    return response


def _is_staff_member(user):
    return user.is_active and (user.is_admin_user or (user.is_approved and (user.is_agent_user or user.is_warehouse_user)))


def _manifest_rows(m):
    rows = {}
    for rec in m.receipts.select_related('shipment').order_by('pk'):
        rows[rec.shipment_id] = (rec, rec.shipment)
    return list(rows.values())


def _base_for(user):
    return 'agents/base_agent.html' if user.is_agent_user else 'admin_panel/base_admin.html'


@never_cache
@login_required(login_url=reverse_lazy('accounts:login'))
def manifest_list(request):
    from django.shortcuts import render
    from apps.shipments.models import ReceiptManifest
    if not _is_staff_member(request.user):
        raise PermissionDenied
    manifests = list(ReceiptManifest.objects.order_by('-pk'))
    for m in manifests:
        rows = _manifest_rows(m)
        m.total = len(rows)
        m.done = sum(1 for _, s in rows if s.status == 'delivered')
    return render(request, 'manifests.html', {'manifests': manifests, 'base': _base_for(request.user)})


@never_cache
@login_required(login_url=reverse_lazy('accounts:login'))
def manifest_detail(request, pk):
    from django.shortcuts import render
    from apps.shipments.models import ReceiptManifest
    if not _is_staff_member(request.user):
        raise PermissionDenied
    m = get_object_or_404(ReceiptManifest, pk=pk)
    rows = _manifest_rows(m)
    done = sum(1 for _, s in rows if s.status == 'delivered')
    for _, s in rows:
        s.collected_update = None
        if s.status == 'delivered':
            s.collected_update = (s.status_updates.filter(status='delivered')
                                  .select_related('updated_by').order_by('-created_at').first())
    return render(request, 'manifest_detail.html', {'m': m, 'rows': rows, 'done': done, 'total': len(rows), 'base': _base_for(request.user)})


@login_required(login_url=reverse_lazy('accounts:login'))
def manifest_tick(request, pk):
    from django.shortcuts import redirect
    from django.urls import reverse
    from apps.shipments.models import ReceiptManifest, ShipmentStatusUpdate
    if not _is_staff_member(request.user):
        raise PermissionDenied
    m = get_object_or_404(ReceiptManifest, pk=pk)
    sid = request.POST.get('shipment', '')
    if request.method == 'POST':
        for _, s in _manifest_rows(m):
            if str(s.pk) != sid:
                continue
            if request.POST.get('collected'):
                new, note = 'delivered', 'Collected by customer'
            else:
                last = s.status_updates.exclude(status='delivered').order_by('-created_at').first()
                new, note = (last.status if last else 'arrived'), 'Collection tick removed'
            if s.status != new:
                s.status = new
                s.save(update_fields=['status', 'updated_at'])
                ShipmentStatusUpdate.objects.create(shipment=s, status=new, note=note, updated_by=request.user)
                from apps.core.utils.refresh import refresh_documents
                refresh_documents(s)
    return redirect(reverse('manifest_detail', args=[m.pk]) + '#s' + sid)


@never_cache
@login_required(login_url=reverse_lazy('accounts:login'))
def manifest_staff_pdf(request, pk):
    from apps.shipments.models import ReceiptManifest
    if not _is_staff_member(request.user):
        raise PermissionDenied
    m = get_object_or_404(ReceiptManifest, pk=pk)
    handle = _manifest_pdf_handle(m)
    return FileResponse(handle, content_type='application/pdf', filename='BSA_Manifest_%04d.pdf' % m.pk)


@never_cache
@login_required(login_url=reverse_lazy('accounts:login'))
def receipt_info(request, pk):
    from django.http import JsonResponse
    from django.urls import reverse
    receipt = get_object_or_404(Receipt.objects.select_related('shipment'), pk=pk)
    if not user_can_view_receipt(request.user, receipt):
        raise PermissionDenied
    can_edit = request.user.is_admin_user or request.user.is_warehouse_user
    portal = 'admin_panel' if can_edit else 'agents'
    detail = reverse(portal + ':shipment_detail', args=[receipt.shipment_id])
    return JsonResponse({
        'details': detail + '?details=1',
        'send': detail + '?share=1' if can_edit else '',
        'list': reverse(portal + ':shipment_list'),
        'number': receipt.receipt_number,
        'phone': str(receipt.shipment.recipient_phone or ''),
        'share': request.build_absolute_uri(reverse('receipt_shared', args=[make_share_token(receipt)])),
        'edit': reverse('admin_panel:shipment_edit', args=[receipt.shipment_id]) if can_edit else '',
    })
