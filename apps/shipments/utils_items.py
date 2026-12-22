"""
Shared by apps/admin_panel/views.py and apps/warehouse/views.py so both
"create/edit shipment" flows save item lines identically.

Two ways to enter items (QUICK_FIRST):
  * the quick-entry box  quick_items  ->  "mattress 5, bags 6, drum 2"
    If this box has text, it is used and the rows below are ignored.
  * the item rows  item_description[] / item_quantity[]

The quantity can be typed in any of these ways (parse_piece):
  mattress 2 | mattress2 | mattress x2 | mattress (2) | mattress qty 2 | mattress - 2
  2 mattress | 2mattress | 2x mattress | 2 x mattress | 2 pcs mattress
"""
import re

from apps.shipments.models import ShipmentItem

_UNITS = {
    'kg', 'kgs', 'g', 'lb', 'lbs', 'l', 'ltr', 'ltrs', 'litre', 'litres', 'liter', 'liters',
    'ml', 'cm', 'mm', 'm', 'inch', 'inches', 'ft', 'oz', 'gb', 'tb', 'mb', 'w', 'v',
}
_WORDS = r'(?:qty|quantity|pcs|pc|pieces|piece)'

_PAREN_QTY = re.compile(r'^(?P<name>.+?)\s*[\(\[]\s*[xX\u00d7]?\s*(?P<qty>\d+)\s*[\)\]]$')
_TRAILING_QTY = re.compile(
    r'^(?P<name>.+?)(?:\s*[:\u00d7*=-]\s*|\s+[xX]\s*|\s+' + _WORDS + r'\.?:?\s*|\s+|\s*)(?P<qty>\d+)$', re.I)
_TRAILING_STRICT = re.compile(
    r'^(?P<name>.+?)(?:\s*[:\u00d7*=-]\s*|\s+[xX]\s*|\s+' + _WORDS + r'\.?:?\s*|\s+)(?P<qty>\d+)$', re.I)
_LEADING_QTY = re.compile(
    r'^(?P<qty>\d+)\s*(?:(?:[xX\u00d7]\s+|[xX\u00d7](?=[A-Za-z]{3}))|(?:pcs|pc|pieces|piece)\.?\s+|\s+)(?P<name>.+)$', re.I)
_GLUED_LEADING = re.compile(r'^(?P<qty>\d+)(?P<name>[A-Za-z]{3,}.*)$')


def _clean(name):
    return name.strip(' \t:*=-')


def parse_piece(piece, strict=False):
    """
    One item as typed -> (name, quantity, matched).
    matched is False when no quantity was found (quantity 1 is then just the default).
    strict=True (used for the item-name boxes) does not accept a number stuck to the END of the name.
    """
    piece = (piece or '').strip()
    if not piece:
        return None
    m = _PAREN_QTY.match(piece) or (_TRAILING_STRICT if strict else _TRAILING_QTY).match(piece)
    if m:
        name = _clean(m.group('name'))
        if name:
            return name[:255], max(int(m.group('qty')), 1), True
    m = _LEADING_QTY.match(piece)
    if m:
        name = _clean(m.group('name'))
        if name:
            return name[:255], max(int(m.group('qty')), 1), True
    m = _GLUED_LEADING.match(piece)
    if m:
        run = re.match(r'[A-Za-z]+', m.group('name')).group(0).lower()
        if run not in _UNITS:
            return _clean(m.group('name'))[:255], max(int(m.group('qty')), 1), True
    return piece[:255], 1, False


def parse_quick_items(text):
    """'mattress 5, bags 6' -> [('mattress', 5), ('bags', 6)]. No number = 1."""
    rows = []
    for piece in re.split(r'[,;\n]+', text or ''):
        parsed = parse_piece(piece)
        if parsed:
            rows.append((parsed[0], parsed[1]))
    return rows


def save_shipment_items(request, shipment):
    # 1) quick-entry box wins when it has text
    rows = parse_quick_items(request.POST.get('quick_items', ''))

    # 2) otherwise the item rows
    if not rows:
        descriptions = request.POST.getlist('item_description[]') or request.POST.getlist('item_description')
        quantities = request.POST.getlist('item_quantity[]') or request.POST.getlist('item_quantity')
        for desc, qty in zip(descriptions, quantities):
            desc = (desc or '').strip()
            if not desc:
                continue
            try:
                qty_int = max(int(qty), 1)
            except (TypeError, ValueError):
                qty_int = 1
            # "mattress 2" typed into the name box while the quantity box still says 1
            if qty_int == 1:
                parsed = parse_piece(desc, strict=True)
                if parsed and parsed[2] and parsed[1] > 1:
                    desc, qty_int = parsed[0], parsed[1]
            rows.append((desc, qty_int))

    # Nothing valid was posted: keep whatever is already saved instead of wiping it.
    if not rows:
        return

    shipment.items.all().delete()
    for desc, qty_int in rows:
        ShipmentItem.objects.create(shipment=shipment, description=desc, quantity=qty_int)

    shipment.description = ', '.join(f'{d} (x{q})' for d, q in rows)
    shipment.quantity = sum(q for _, q in rows) or 1
    shipment.save(update_fields=['description', 'quantity'])
