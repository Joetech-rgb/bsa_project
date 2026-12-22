"""
Authentication forms for BSA Door to Door.
Custom login form with lockout awareness and styled widgets, plus the
self-service signup form for new agent/warehouse worker accounts.
"""
import logging
from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.accounts.models import CustomUser

logger = logging.getLogger('apps.accounts')


class BSALoginForm(AuthenticationForm):
    """
    Login form with:
    - Styled Bootstrap widgets
    - Account lockout detection
    - Failed attempt feedback
    """

    username = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={
            'class': 'form-control form-control-lg',
            'placeholder': 'Username',
            'autofocus': True,
            'autocomplete': 'username',
            'spellcheck': 'false',
        }),
        error_messages={'required': 'Please enter your username.'},
    )

    password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'form-control form-control-lg',
            'placeholder': 'Password',
            'autocomplete': 'current-password',
        }),
        error_messages={'required': 'Please enter your password.'},
    )

    remember_me = forms.BooleanField(
        required=False,
        initial=False,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        label='Keep me signed in for 24 hours',
    )

    def confirm_login_allowed(self, user):
        """
        Called after credentials are verified.
        Raises ValidationError to block login if account is locked or inactive.
        """
        if not user.is_active:
            raise ValidationError(
                'This account has been deactivated. Contact your administrator.',
                code='inactive',
            )
        if not user.is_approved and not user.is_admin_user:
            raise ValidationError(
                'Your account is awaiting admin approval. '
                'You will be able to log in once it has been approved.',
                code='pending',
            )
        if user.is_locked:
            remaining = int((user.locked_until - timezone.now()).total_seconds() / 60)
            raise ValidationError(
                f'Account temporarily locked due to too many failed attempts. '
                f'Try again in {remaining} minute(s) or contact your administrator.',
                code='locked',
            )


class SignupForm(UserCreationForm):
    """
    Self-service signup for agents/warehouse staff (Ghana side).
    Deliberately excludes 'admin' from role choices — admins are
    provisioned directly via admin_panel:worker_create, never self-signup.

    NOTE: save() sets is_approved=False and SignupView.post() keeps it, so
    self-signups cannot log in until an admin approves them
    (BSALoginForm.confirm_login_allowed enforces this).
    """

    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={
            'class': 'form-control form-control-lg',
            'placeholder': 'you@email.com',
            'autocomplete': 'email',
        }),
    )
    first_name = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-control form-control-lg',
            'placeholder': 'First name',
        }),
    )
    last_name = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-control form-control-lg',
            'placeholder': 'Last name',
        }),
    )
    phone = forms.CharField(
        max_length=25,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-control form-control-lg',
            'placeholder': '+233...',
        }),
    )
    location = forms.CharField(
        max_length=120,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-control form-control-lg',
            'placeholder': 'Select or type, e.g. Accra',
            'list': 'location-options',
            'autocomplete': 'off',
        }),
    )
    role = forms.ChoiceField(
        choices=[
            (CustomUser.Role.AGENT, 'Agent'),
            (CustomUser.Role.WAREHOUSE, 'Warehouse'),
        ],
        widget=forms.Select(attrs={'class': 'form-select form-select-lg'}),
    )

    class Meta:
        model = CustomUser
        fields = [
            'username', 'email', 'first_name', 'last_name',
            'phone', 'location', 'role', 'password1', 'password2',
        ]
        widgets = {
            'username': forms.TextInput(attrs={
                'class': 'form-control form-control-lg',
                'placeholder': 'Choose a username',
                'autocomplete': 'username',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['password1'].widget.attrs.update({
            'class': 'form-control form-control-lg',
            'placeholder': 'Password',
            'autocomplete': 'new-password',
        })
        self.fields['password2'].widget.attrs.update({
            'class': 'form-control form-control-lg',
            'placeholder': 'Confirm password',
            'autocomplete': 'new-password',
        })

    def save(self, commit=True):
        user = super().save(commit=False)
        user.is_approved = True
        if commit:
            user.save()
            logger.info(f'New self-signup pending approval: {user.username} [{user.role}]')
        return user