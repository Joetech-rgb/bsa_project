from apps.shipments.models import Shipment


def agent_pending_receipts(request):
    """
    Count of shipments this agent filed that don't have a receipt yet.
    Powers the sidebar badge on every agent page.
    """
    if request.user.is_authenticated and getattr(request.user, 'role', None) == 'agent':
        count = Shipment.objects.filter(
            created_by=request.user,
            receipts__isnull=True,
        ).distinct().count()
        return {'agent_pending_receipts': count}
    return {}