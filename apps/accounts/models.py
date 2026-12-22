"""
Custom user model for BSA Door to Door.
Extends AbstractUser with role-based access control.
Roles: admin (UK), agent (Ghana), warehouse (UK).
"""
import logging
from datetime import timedelta
from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone

logger = logging.getLogger('apps.accounts')


class CustomUserManager(UserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault('role', 'admin')
        return super().create_superuser(username, email, password, **extra_fields)


class CustomUser(AbstractUser):

    class Role(models.TextChoices):
        ADMIN     = 'admin',     'Admin'
        AGENT     = 'agent',     'Agent'
        WAREHOUSE = 'warehouse', 'Warehouse'

    objects = CustomUserManager()

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.AGENT,
        db_index=True,
    )
    phone = models.CharField(max_length=25, blank=True)
    location = models.CharField(max_length=120, blank=True)
    avatar = models.ImageField(upload_to='avatars/', blank=True, null=True)

    can_generate_receipts = models.BooleanField(
        default=False,
        help_text='If enabled, this agent can generate shipment receipts.'
    )

    # Separate from is_active on purpose: is_active is the admin's
    # "deactivate this worker" toggle (built earlier for worker_detail).
    # is_approved is "this self-signup hasn't been vetted yet." Admin-created
    # accounts (worker_create) default to is_approved=True since the admin
    # is already vouching for them by creating the account directly.
    # Self-signups (new SignupView) explicitly set this False.
    is_approved = models.BooleanField(
        default=True,
        help_text='False for self-registered accounts awaiting admin approval.'
    )

    last_login_ip = models.GenericIPAddressField(null=True, blank=True)
    failed_login_attempts = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'User'
        verbose_name_plural = 'Users'
        ordering = ['-date_joined']
        indexes = [
            models.Index(fields=['role', 'is_active']),
            models.Index(fields=['is_approved']),
        ]
        constraints = [
            models.UniqueConstraint(
                Lower('email'),
                condition=~models.Q(email=''),
                name='uniq_user_email_ci',
                violation_error_message='An account with this email already exists.',
            ),
            models.UniqueConstraint(
                fields=['phone'],
                condition=~models.Q(phone=''),
                name='uniq_user_phone',
                violation_error_message='An account with this phone number already exists.',
            ),
        ]

    def clean(self):
        super().clean()
        from apps.core.phone import normalize_phone
        self.phone = normalize_phone(self.phone)

    def save(self, *args, **kwargs):
        from apps.core.phone import normalize_phone
        self.phone = normalize_phone(self.phone)
        super().save(*args, **kwargs)

    @property
    def is_admin_user(self):
        return self.role == self.Role.ADMIN

    @property
    def is_agent_user(self):
        return self.role == self.Role.AGENT

    @property
    def is_warehouse_user(self):
        return self.role == self.Role.WAREHOUSE

    @property
    def is_locked(self):
        if self.locked_until and self.locked_until > timezone.now():
            return True
        return False

    @property
    def dashboard_url(self):
        """Returns correct dashboard URL based on role."""
        if self.role == self.Role.ADMIN:
            return '/admin-panel/'
        if self.role == self.Role.WAREHOUSE:
            return '/warehouse/'
        return '/agent/'

    def record_login(self, ip_address=None):
        self.failed_login_attempts = 0
        self.locked_until = None
        if ip_address:
            self.last_login_ip = ip_address
        self.save(update_fields=['failed_login_attempts', 'locked_until', 'last_login_ip'])
        logger.info(f'User {self.username} logged in from {ip_address}')

    def record_failed_login(self):
        self.failed_login_attempts += 1
        if self.failed_login_attempts >= 5:
            self.locked_until = timezone.now() + timedelta(minutes=30)
            logger.warning(
                f'User {self.username} locked after {self.failed_login_attempts} failed attempts'
            )
        self.save(update_fields=['failed_login_attempts', 'locked_until'])

    def unlock(self):
        self.failed_login_attempts = 0
        self.locked_until = None
        self.save(update_fields=['failed_login_attempts', 'locked_until'])

    def approve(self):
        self.is_approved = True
        self.save(update_fields=['is_approved'])
        logger.info(f'User {self.username} approved')

    def reject(self):
        """
        Rejecting a pending signup: keep the record (for audit) but lock it
        out permanently by deactivating rather than deleting.
        """
        self.is_approved = False
        self.is_active = False
        self.save(update_fields=['is_approved', 'is_active'])
        logger.info(f'User {self.username} rejected')

    def get_full_name_or_username(self):
        return self.get_full_name() or self.username

    def __str__(self):
        return f'{self.get_full_name_or_username()} [{self.role}]'
