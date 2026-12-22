from django import forms
from apps.shipments.models import Shipment


class WarehouseShipmentForm(forms.ModelForm):
    """
    Warehouse's create/edit form. Field list and widgets mirror
    admin_panel.forms.ShipmentForm exactly, since warehouse/shipment_create.html
    was built as a parity copy of the admin template.
    """
    total_amount = forms.DecimalField(
        label='Total Amount',
        max_digits=10, decimal_places=2,
        required=False, initial=0,
        widget=forms.NumberInput(attrs={'placeholder': 'e.g. 150.00', 'step': '0.01'}),
    )
    amount_paid = forms.DecimalField(
        label='Amount Paid',
        max_digits=10, decimal_places=2,
        required=False, initial=0,
        widget=forms.NumberInput(attrs={'placeholder': 'e.g. 100.00', 'step': '0.01'}),
    )

    class Meta:
        model = Shipment
        fields = [
            'sender_name', 'sender_phone', 'sender_email', 'sender_address',
            'recipient_name', 'recipient_phone', 'recipient_email',
            'recipient_address', 'recipient_city',
            'weight_kg', 'declared_value', 'declared_value_currency',
            'is_fragile', 'remarks',
            'status',
            'estimated_delivery',
        ]
        widgets = {
            'sender_name':          forms.TextInput(attrs={'placeholder': 'Sender full name'}),
            'sender_phone':         forms.TextInput(attrs={'placeholder': '+44...'}),
            'sender_email':         forms.EmailInput(attrs={'placeholder': 'sender@email.com'}),
            'sender_address':       forms.Textarea(attrs={'rows': 2, 'placeholder': 'UK collection address'}),
            'recipient_name':       forms.TextInput(attrs={'placeholder': 'Recipient full name'}),
            'recipient_phone':      forms.TextInput(attrs={'placeholder': '+233...'}),
            'recipient_email':      forms.EmailInput(attrs={'placeholder': 'recipient@email.com'}),
            'recipient_address':    forms.Textarea(attrs={'rows': 2, 'placeholder': 'Delivery address in Ghana'}),
            'recipient_city':       forms.TextInput(attrs={'placeholder': 'e.g. Accra'}),
            'weight_kg':            forms.NumberInput(attrs={'placeholder': 'kg', 'step': '0.1'}),
            'remarks':              forms.Textarea(attrs={'rows': 2, 'placeholder': 'Notes for the receipt and the agents, e.g. Handle with care'}),
            'estimated_delivery':   forms.DateInput(attrs={'type': 'date'}),
        }