from django import forms
from .models import Receipt

# Matches the inline-style convention used across admin_panel/agents templates
# (this project doesn't use Bootstrap classes — form-control/form-select would
# render unstyled — so the widget appearance is set directly here instead).
FIELD_STYLE = (
    'width:100%; padding:10px 12px; border:1px solid var(--border-color); '
    'border-radius:var(--radius-md); font-size:0.88rem; color:var(--text-main); '
    'background:#ffffff; box-sizing:border-box;'
)


class ReceiptGenerateForm(forms.ModelForm):
    """
    Used by both admin and agent receipt_generate views.
    Captures the money fields the paper slip has (Amount Paid /
    Amount Owed / Total) that the system previously never recorded.
    amount_owed is derived on the model — not collected here.
    """

    class Meta:
        model = Receipt
        fields = ['currency', 'total_amount', 'amount_paid', 'notes']
        widgets = {
            'currency': forms.Select(attrs={'style': FIELD_STYLE}),
            'total_amount': forms.NumberInput(attrs={
                'style': FIELD_STYLE, 'step': '0.01', 'min': '0',
                'placeholder': '0.00',
            }),
            'amount_paid': forms.NumberInput(attrs={
                'style': FIELD_STYLE, 'step': '0.01', 'min': '0',
                'placeholder': '0.00',
            }),
            'notes': forms.Textarea(attrs={'style': FIELD_STYLE, 'rows': 2}),
        }

    def clean(self):
        cleaned = super().clean()
        total = cleaned.get('total_amount')
        paid = cleaned.get('amount_paid')
        if total is not None and paid is not None and paid > total:
            self.add_error('amount_paid', 'Amount paid cannot exceed the total amount.')
        return cleaned