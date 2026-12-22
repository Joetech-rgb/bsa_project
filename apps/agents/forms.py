from django import forms
from apps.shipments.models import Shipment


class AgentShipmentForm(forms.ModelForm):
    """Trimmed shipment form for agents — no status/assignment/admin fields."""

    class Meta:
        model = Shipment
        fields = [
            'sender_name', 'sender_phone', 'sender_email', 'sender_address',
            'recipient_name', 'recipient_phone', 'recipient_email',
            'recipient_address', 'recipient_city',
            'description', 'weight_kg', 'quantity', 'declared_value',
            'is_fragile', 'special_instructions',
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
            'description':          forms.Textarea(attrs={'rows': 2, 'placeholder': 'e.g. Clothing, electronics...'}),
            'weight_kg':            forms.NumberInput(attrs={'placeholder': 'kg', 'step': '0.1'}),
            'special_instructions': forms.Textarea(attrs={'rows': 2, 'placeholder': 'Special handling notes'}),
            'estimated_delivery':   forms.DateInput(attrs={'type': 'date'}),
        }
