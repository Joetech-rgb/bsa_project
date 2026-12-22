from django import forms
from apps.accounts.models import CustomUser
from apps.shipments.models import Shipment


class ShipmentForm(forms.ModelForm):
    total_amount = forms.DecimalField(
        label='Service Charge (Total)',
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
            'description':          forms.Textarea(attrs={'rows': 2, 'placeholder': 'e.g. Clothing, electronics...'}),
            'weight_kg':            forms.NumberInput(attrs={'placeholder': 'kg', 'step': '0.1'}),
            'remarks':              forms.Textarea(attrs={'rows': 2, 'placeholder': 'Notes for the receipt and the agents, e.g. Handle with care'}),
            'estimated_delivery':   forms.DateInput(attrs={'type': 'date'}),
        }


class WorkerCreateForm(forms.ModelForm):
    password1 = forms.CharField(
        label='Password',
        widget=forms.PasswordInput(attrs={'placeholder': 'Minimum 8 characters'}),
        min_length=8,
    )
    password2 = forms.CharField(
        label='Confirm Password',
        widget=forms.PasswordInput(attrs={'placeholder': 'Repeat password'}),
    )

    class Meta:
        model = CustomUser
        fields = ['first_name', 'last_name', 'username', 'phone', 'location', 'role']
        widgets = {
            'first_name': forms.TextInput(attrs={'placeholder': 'First name'}),
            'last_name':  forms.TextInput(attrs={'placeholder': 'Last name'}),
            'username':   forms.TextInput(attrs={'placeholder': 'Login username'}),
            'phone':      forms.TextInput(attrs={'placeholder': '+233...'}),
            'location':   forms.TextInput(attrs={'placeholder': 'e.g. Accra, Ghana'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Exclude admin role from worker creation
        self.fields['role'].choices = [
            c for c in self.fields['role'].choices
            if c[0] in ('agent', 'warehouse')
        ]

    def clean(self):
        cleaned = super().clean()
        p1 = cleaned.get('password1')
        p2 = cleaned.get('password2')
        if p1 and p2 and p1 != p2:
            raise forms.ValidationError('Passwords do not match.')
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data['password1'])
        user.is_approved = True
        user.is_active = True
        if commit:
            user.save()
        return user


class WorkerEditForm(forms.ModelForm):
    password1 = forms.CharField(
        label='New Password',
        widget=forms.PasswordInput(attrs={'placeholder': 'Leave blank to keep current'}),
        required=False,
    )
    password2 = forms.CharField(
        label='Confirm New Password',
        widget=forms.PasswordInput(attrs={'placeholder': 'Repeat new password'}),
        required=False,
    )

    class Meta:
        model = CustomUser
        fields = ['first_name', 'last_name', 'username', 'phone', 'location', 'role', 'is_active']
        widgets = {
            'first_name': forms.TextInput(),
            'last_name':  forms.TextInput(),
            'username':   forms.TextInput(),
            'phone':      forms.TextInput(),
            'location':   forms.TextInput(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['role'].choices = [
            c for c in self.fields['role'].choices
            if c[0] in ('agent', 'warehouse')
        ]

    def clean(self):
        cleaned = super().clean()
        p1 = cleaned.get('password1')
        p2 = cleaned.get('password2')
        if p1 and p1 != p2:
            raise forms.ValidationError('Passwords do not match.')
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        new_pass = self.cleaned_data.get('password1')
        if new_pass:
            user.set_password(new_pass)
        if commit:
            user.save()
        return user