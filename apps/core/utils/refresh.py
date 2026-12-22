import logging

from django.core.files.base import ContentFile

logger = logging.getLogger('apps.core')


def refresh_documents(shipment):
    """Rebuild the receipt PDFs and manifest PDFs that show this shipment."""
    from apps.core.utils.receipt import generate_receipt_pdf, generate_receipts_combined_pdf
    from apps.shipments.models import Receipt, ReceiptManifest

    for receipt in Receipt.objects.select_related('shipment').filter(shipment_id=shipment.pk, status='approved'):
        try:
            generate_receipt_pdf(receipt)
        except Exception:
            logger.exception('Could not rebuild receipt %s', receipt.pk)

    for m in ReceiptManifest.objects.filter(receipts__shipment_id=shipment.pk).distinct():
        try:
            buf = generate_receipts_combined_pdf(list(m.receipts.select_related('shipment').order_by('pk')))
            if m.pdf_file:
                m.pdf_file.delete(save=False)
            buf.seek(0)
            m.pdf_file.save('manifest_%04d.pdf' % m.pk, ContentFile(buf.read()), save=True)
        except Exception:
            logger.exception('Could not rebuild manifest %s', m.pk)
