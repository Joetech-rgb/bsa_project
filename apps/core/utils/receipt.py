"""
PDF receipt generation for BSA Door to Door.

Builds a digital replica of the paper "BSA Door to Door Shipment" invoice:
logo + business header, invoice no. + date, sender/receiver blocks,
a description/quantity/remarks table, and an amount paid/owed/total footer.

Uses reportlab (pure Python — no GTK/Cairo system dependency, unlike
WeasyPrint, which is painful to install on Windows).
"""
import logging
import os
from xml.sax.saxutils import escape
from io import BytesIO

from django.conf import settings
from django.core.files.base import ContentFile

from reportlab.lib import colors
from reportlab.lib.pagesizes import A5
from reportlab.lib.units import mm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_RIGHT, TA_CENTER
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image, HRFlowable,
)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

logger = logging.getLogger(__name__)

NAVY = colors.HexColor('#0b1f4d')
GOLD = colors.HexColor('#d99a1b')
LIGHT_GREY = colors.HexColor('#f4f4f4')
BORDER = colors.HexColor('#9aa5b1')

LOGO_FILENAME = 'bsa_logo.png'

# ─── Unicode font registration ─────────────────────────────────────────────
# ReportLab's built-in "Helvetica" only supports WinAnsi (roughly CP1252),
# which does NOT include the Ghana cedi sign (GHS_CEDI, U+20B5). Without a
# proper Unicode font, that glyph renders as a solid "missing character" box
# in the amount columns. Segoe UI ships with every modern Windows install
# and covers this range, so we register it here and fall back gracefully
# if it's ever unavailable (e.g. non-Windows deployment).
FONT_REGULAR = 'Helvetica'
FONT_BOLD = 'Helvetica-Bold'

_UNICODE_FONT_CANDIDATES = [
    (r'C:\Windows\Fonts\segoeui.ttf', r'C:\Windows\Fonts\segoeuib.ttf', 'SegoeUI'),
    (r'C:\Windows\Fonts\arial.ttf', r'C:\Windows\Fonts\arialbd.ttf', 'Arial'),
    ('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
     '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 'DejaVuSans'),
]


def _register_unicode_font():
    global FONT_REGULAR, FONT_BOLD
    for regular_path, bold_path, name in _UNICODE_FONT_CANDIDATES:
        if os.path.exists(regular_path) and os.path.exists(bold_path):
            try:
                pdfmetrics.registerFont(TTFont(name, regular_path))
                pdfmetrics.registerFont(TTFont(f'{name}-Bold', bold_path))
                FONT_REGULAR = name
                FONT_BOLD = f'{name}-Bold'
                logger.info('Registered Unicode font for receipts: %s', name)
                return
            except Exception:
                logger.exception('Failed to register font %s', name)
    logger.warning(
        'No Unicode-capable TTF font found (checked Segoe UI, Arial, DejaVu '
        'Sans) - falling back to Helvetica. Currency symbols such as the '
        'GHS cedi sign may render as boxes in generated PDFs.'
    )


_register_unicode_font()


def _logo_path():
    """
    Resolves the BSA logo from MEDIA_ROOT/bsa_logo.png.
    On this project that's C:\\Users\\Joseph\\Desktop\\bsa_project\\media\\bsa_logo.png
    — using settings.MEDIA_ROOT instead of hardcoding the Windows path so this
    still works if the project is deployed to Linux later.
    """
    path = os.path.join(settings.BASE_DIR, 'static', 'img', LOGO_FILENAME)
    return path if os.path.exists(path) else None


def _styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name='BSATitle', fontName=FONT_BOLD, fontSize=22,
        textColor=NAVY, leading=24,
    ))
    styles.add(ParagraphStyle(
        name='BSASub', fontName=FONT_BOLD, fontSize=9,
        textColor=NAVY, leading=12,
    ))
    styles.add(ParagraphStyle(
        name='BSABody', fontName=FONT_REGULAR, fontSize=9,
        textColor=colors.black, leading=12,
    ))
    styles.add(ParagraphStyle(
        name='BSABodyRight', parent=styles['BSABody'], alignment=TA_RIGHT,
    ))
    styles.add(ParagraphStyle(
        name='BSALabel', fontName=FONT_BOLD, fontSize=8,
        textColor=NAVY,
    ))
    styles.add(ParagraphStyle(
        name='BSAInvoice', fontName=FONT_BOLD, fontSize=16,
        textColor=NAVY, alignment=TA_CENTER,
    ))
    return styles


def _header(styles):
    """Logo left, business name/address centre, Ghana contact block right."""
    logo_path = _logo_path()
    if logo_path:
        # NOTE: was 26mm x 26mm, which is LARGER than this column's 21mm
        # width - ReportLab draws the image at its explicit size regardless
        # of column width, so it bled into the "SERVICES" / address text
        # next to it. Shrunk to fit safely within the column plus padding.
        logo = Image(logo_path, width=19 * mm, height=18.2 * mm)
    else:
        logo = Paragraph('BSA', styles['BSATitle'])

    business = [
        Paragraph('SHIPPING & AIR FREIGHT SERVICES', styles['BSASub']),
        Paragraph('99 Dorrington Close, Luton-LU3 1XP, UK', styles['BSABody']),
        Paragraph('Tel: 07427029116 / 07472766627', styles['BSABody']),
    ]

    ghana = [
        Paragraph('GHANA TEL:', styles['BSALabel']),
        Paragraph('+233 24 017 8863', styles['BSABody']),
        Paragraph('+233242928912', styles['BSABody']),
        Paragraph('+233240712503', styles['BSABody']),
        Paragraph('Offankor Barrier, Accra, Ghana', styles['BSABody']),
        Paragraph('Offankor Barrier, Accra, Ghana', styles['BSABody']),
    ]

    header_table = Table(
        [[logo, business, ghana]],
        colWidths=[21 * mm, 58 * mm, 39 * mm],
    )
    header_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('ALIGN', (2, 0), (2, 0), 'RIGHT'),
    ]))
    return header_table


def _invoice_meta(receipt, styles):
    """Invoice No. and Date row."""
    data = [[
        Paragraph(f'<b>No.</b> {receipt.receipt_number}', styles['BSASub']),
        Paragraph('INVOICE', styles['BSAInvoice']),
        Paragraph(f'<b>Date:</b> {receipt.created_at:%d/%m/%y}', styles['BSABodyRight']),
    ]]
    t = Table(data, colWidths=[36 * mm, 43 * mm, 39 * mm])
    t.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    return t


def _sender_receiver(shipment, styles):
    def cell(label, value):
        return Paragraph(f'<b>{label}:</b> {escape(str(value)) if value else ""}', styles['BSABody'])

    recv_addr = ', '.join(filter(None, [shipment.recipient_address, shipment.recipient_city]))

    data = [
        [Paragraph('<b>SENDER DETAILS</b>', styles['BSALabel']), '',
         Paragraph('<b>RECEIVER DETAILS</b>', styles['BSALabel'])],
        [cell('Name', shipment.sender_name), '', cell('Name', shipment.recipient_name)],
        [cell('Address', shipment.sender_address), '', cell('Address', recv_addr)],
        [cell('Tel', shipment.sender_phone), '', cell('Tel', shipment.recipient_phone)],
    ]
    t = Table(data, colWidths=[57 * mm, 4 * mm, 57 * mm])
    t.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('BOX', (0, 0), (0, -1), 0.75, BORDER),
        ('BOX', (2, 0), (2, -1), 0.75, BORDER),
        ('BACKGROUND', (0, 0), (0, 0), LIGHT_GREY),
        ('BACKGROUND', (2, 0), (2, 0), LIGHT_GREY),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
    ]))
    return t


def _items_table(shipment, styles):
    cell = ParagraphStyle('BSACell', parent=styles['BSABody'], fontSize=8.5, leading=10.5)
    cell_c = ParagraphStyle('BSACellC', parent=cell, alignment=TA_CENTER)
    head = ParagraphStyle('BSAHead', parent=cell, fontName=FONT_BOLD, textColor=colors.white)
    head_c = ParagraphStyle('BSAHeadC', parent=head, alignment=TA_CENTER)

    def p(text, style=cell):
        return Paragraph(escape(str(text)) if text not in (None, '') else '&nbsp;', style)

    data = [[p('DESCRIPTION', head), p('QUANTITY', head_c), p('REMARKS', head)]]
    items = list(shipment.items.all())
    if items:
        for it in items:
            data.append([p(it.description), p(it.quantity, cell_c), p('')])
    else:
        data.append([p(shipment.description or ''), p(shipment.quantity, cell_c), p('')])

    while len(data) - 1 < 4:
        data.append([p(''), p('', cell_c), p('')])

    remarks_text = (getattr(shipment, 'remarks', '') or '').strip()
    data[1][2] = Paragraph('<br/>'.join(escape(ln) for ln in remarks_text.splitlines()) or '&nbsp;', cell)

    # Total of all items
    total_qty = sum(it.quantity for it in items) if items else (shipment.quantity or 0)
    tot = ParagraphStyle('BSATot', parent=cell, fontName=FONT_BOLD, fontSize=10, textColor=colors.white)
    tot_c = ParagraphStyle('BSATotC', parent=tot, alignment=TA_CENTER)
    data.append([p('TOTAL ITEMS', tot), p(total_qty, tot_c), p('')])

    t = Table(data, colWidths=[60 * mm, 24 * mm, 34 * mm])
    t.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 0.75, BORDER),
        ('INNERGRID', (0, 0), (-1, -1), 0.5, BORDER),
        ('BACKGROUND', (0, 0), (-1, 0), NAVY),
        ('BACKGROUND', (0, -1), (-1, -1), NAVY),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('SPAN', (2, 1), (2, -2)),
        ('VALIGN', (2, 1), (2, -2), 'TOP'),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    return t


def _amount_footer(receipt, styles):
    sym = receipt.currency_symbol
    data = [
        ['AMOUNT PAID', 'AMOUNT OWED', 'TOTAL'],
        [f'{sym}{receipt.amount_paid:.2f}', f'{sym}{receipt.amount_owed:.2f}', f'{sym}{receipt.total_amount:.2f}'],
    ]
    t = Table(data, colWidths=[40 * mm, 39 * mm, 39 * mm])
    t.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 0.75, BORDER),
        ('INNERGRID', (0, 0), (-1, -1), 0.5, BORDER),
        ('BACKGROUND', (0, 0), (-1, 0), LIGHT_GREY),
        ('FONTNAME', (0, 0), (-1, 0), FONT_BOLD),
        ('FONTNAME', (0, 1), (-1, 1), FONT_BOLD),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('TEXTCOLOR', (1, 1), (1, 1), colors.HexColor('#991b1b') if receipt.amount_owed > 0 else colors.HexColor('#14532d')),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]))
    return t


def _receipt_story(receipt, styles):
    """The platypus story for ONE receipt - shared by the single PDF and the manifest."""
    shipment = receipt.shipment
    story = [
        _header(styles),
        Spacer(1, 8),
        HRFlowable(width='100%', thickness=1.5, color=GOLD),
        Spacer(1, 8),
        _invoice_meta(receipt, styles),
        Spacer(1, 10),
        _sender_receiver(shipment, styles),
        Spacer(1, 12),
        _items_table(shipment, styles),
        Spacer(1, 14),
        _amount_footer(receipt, styles),
        Spacer(1, 16),
        Paragraph(
            f'Status: <b>{shipment.get_status_display()}</b> &nbsp;|&nbsp; '
            f'Generated by: <b>{(receipt.generated_by.get_full_name() or receipt.generated_by.username) if receipt.generated_by else "—"}</b>',
            styles['BSABody'],
        ),
        Spacer(1, 10),
        Paragraph(
            'The company does not take liability of goods not declared &amp; poorly packaged. '
            'Refunds will base on the production of genuine receipt. In case of enquiries in Ghana.',
            ParagraphStyle(name='Fine', parent=styles['BSABody'], fontSize=7, textColor=colors.HexColor('#555555')),
        ),
        Spacer(1, 6),
        Paragraph(
            'Registered in England &amp; Wales No: 15030214',
            ParagraphStyle(name='Fine2', parent=styles['BSABody'], fontSize=7, textColor=colors.HexColor('#555555')),
        ),
        Spacer(1, 10),
        Paragraph('THANK YOU VERY MUCH FOR WORKING WITH US.', styles['BSASub']),
    ]
    return story


def generate_receipt_pdf(receipt):
    """
    Renders `receipt` (with its related `shipment`) into a PDF matching the
    paper BSA invoice, and saves it onto receipt.pdf_file.

    Call signature is unchanged from before: generate_receipt_pdf(receipt)
    so existing admin_panel and agents views don't need to change how they
    call this — only what they pass in (a receipt now carrying amounts).
    """
    shipment = receipt.shipment
    styles = _styles()
    buffer = BytesIO()

    doc = SimpleDocTemplate(
        buffer, pagesize=A5,
        leftMargin=10 * mm, rightMargin=10 * mm,
        topMargin=10 * mm, bottomMargin=10 * mm,
        title=f'Receipt {receipt.receipt_number} - {shipment.tracking_number}',
    )

    story = _receipt_story(receipt, styles)

    doc.build(story)

    buffer.seek(0)
    filename = f'receipt_{receipt.receipt_number}_{shipment.tracking_number}.pdf'
    if receipt.pdf_file:
        receipt.pdf_file.delete(save=False)  # overwrite, no random-suffix copies
    receipt.pdf_file.save(filename, ContentFile(buffer.read()), save=True)
    buffer.close()
    return receipt.pdf_file


def backfill_receipt_pdfs(receipts):
    """
    For each receipt in `receipts` that has no pdf_file, attempt to generate
    one via generate_receipt_pdf(). Used by receipt_list views (agent + admin)
    to fix receipts created before pdf_file support existed, or ones whose
    PDF generation failed at creation time — without requiring the "Not
    available" state to persist forever.

    Confirmed safe to call repeatedly: generate_receipt_pdf() saves the PDF
    onto receipt.pdf_file with save=True, so once a receipt is backfilled
    once, future calls see pdf_file already set and skip it.

    Intentionally NOT called on full querysets — pass only the current page
    (e.g. a Paginator page object), since this does real work (PDF rendering
    + a save) per missing receipt and shouldn't run against the whole table
    on every request. build_receipts_zip() already covers the "regenerate
    everything" case for bulk export.

    Failures are logged, not raised: a broken PDF for one receipt shouldn't
    break the whole list page. Templates already handle a missing pdf_file
    by showing "Not available".
    """
    for receipt in receipts:
        if receipt.pdf_file:
            continue
        try:
            generate_receipt_pdf(receipt)
        except Exception:
            logger.exception('Failed to backfill PDF for receipt #%s', receipt.pk)


# ─── Bulk manifest export ─────────────────────────────────────────────────────

def generate_manifest_summary_pdf(receipts):
    """
    Builds a single PDF listing every receipt in `receipts` as a table —
    tracking #, recipient, agent, amounts, status, date. This is the
    "overview" half of the admin's bulk export: not the individual receipt
    copies, but a one-page-per-N-rows summary an admin can scan or forward
    to someone without opening every PDF.
    """
    styles = _styles()
    buffer = BytesIO()

    doc = SimpleDocTemplate(
        buffer, pagesize=A5,
        leftMargin=12 * mm, rightMargin=12 * mm,
        topMargin=15 * mm, bottomMargin=15 * mm,
        title='BSA Receipts Manifest',
    )

    header_row = ['No.', 'Tracking #', 'Recipient', 'Agent', 'Paid', 'Owed', 'Total', 'Status', 'Date']
    data = [header_row]

    for r in receipts:
        sym = r.currency_symbol
        agent_name = r.generated_by.get_full_name() if r.generated_by else '—'
        data.append([
            r.receipt_number,
            r.shipment.tracking_number,
            r.shipment.recipient_name,
            agent_name,
            f'{sym}{r.amount_paid:.2f}',
            f'{sym}{r.amount_owed:.2f}',
            f'{sym}{r.total_amount:.2f}',
            r.get_status_display(),
            r.created_at.strftime('%d/%m/%y'),
        ])

    col_widths = [14 * mm, 24 * mm, 30 * mm, 30 * mm, 18 * mm, 18 * mm, 18 * mm, 22 * mm, 18 * mm]

    story = [
        Paragraph('BSA Door to Door — Receipts Manifest', styles['BSATitle']),
        Spacer(1, 4),
        Paragraph(f'Generated: {_now_str()} &nbsp;|&nbsp; Total receipts: {len(receipts)}', styles['BSABody']),
        Spacer(1, 12),
    ]

    table = Table(data, colWidths=col_widths, repeatRows=1)
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), NAVY),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), FONT_BOLD),
        ('FONTSIZE', (0, 0), (-1, -1), 7.5),
        ('FONTNAME', (0, 1), (-1, -1), FONT_REGULAR),
        ('INNERGRID', (0, 0), (-1, -1), 0.4, BORDER),
        ('BOX', (0, 0), (-1, -1), 0.6, BORDER),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('ALIGN', (4, 1), (6, -1), 'RIGHT'),
        ('ALIGN', (0, 1), (0, -1), 'CENTER'),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, LIGHT_GREY]),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    story.append(table)

    doc.build(story)
    buffer.seek(0)
    return buffer


def _now_str():
    from django.utils import timezone
    return timezone.now().strftime('%d %b %Y, %H:%M')


def build_receipts_zip(receipts):
    """
    Builds an in-memory ZIP containing:
      - manifest_summary.pdf   (overview table of all receipts passed in)
      - each receipt's individual PDF, generating it on the fly if missing

    Returns a BytesIO positioned at 0, ready to serve as an HttpResponse.
    """
    import zipfile

    zip_buffer = BytesIO()
    with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zf:

        # 1. Summary manifest
        manifest_buffer = generate_manifest_summary_pdf(receipts)
        zf.writestr('manifest_summary.pdf', manifest_buffer.read())
        manifest_buffer.close()

        # 2. Individual receipts
        for r in receipts:
            if not r.pdf_file:
                # Generate on the fly for any receipt that was approved
                # before a PDF existed, or if the file went missing.
                generate_receipt_pdf(r)

            if r.pdf_file:
                r.pdf_file.open('rb')
                content = r.pdf_file.read()
                r.pdf_file.close()
                archive_name = f'receipts/receipt_{r.receipt_number}_{r.shipment.tracking_number}.pdf'
                zf.writestr(archive_name, content)

    zip_buffer.seek(0)
    return zip_buffer


def generate_receipts_combined_pdf(receipts):
    """
    One PDF containing every receipt in `receipts`, one per page, built with the
    exact same layout as the individual receipt PDF. Returns a BytesIO at 0.
    """
    from reportlab.platypus import PageBreak

    styles = _styles()
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A5,
        leftMargin=10 * mm, rightMargin=10 * mm,
        topMargin=10 * mm, bottomMargin=10 * mm,
        title='BSA Receipts Manifest',
    )
    story = []
    for n, receipt in enumerate(receipts):
        if n:
            story.append(PageBreak())
        story.extend(_receipt_story(receipt, styles))
    if not story:
        story.append(Paragraph('No receipts.', styles['BSABody']))
    doc.build(story)
    buffer.seek(0)
    return buffer
