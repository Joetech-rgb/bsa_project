from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.utils.html import format_html
from django.utils import timezone
from .models import CustomUser


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    list_display = (
        'username', 'full_name', 'role', 'phone', 'location',
        'is_active', 'lock_status', 'last_login', 'date_joined',
    )
    list_filter = ('role', 'is_active', 'is_staff')
    search_fields = ('username', 'email', 'first_name', 'last_name', 'phone')
    ordering = ('-date_joined',)
    readonly_fields = ('last_login', 'date_joined', 'last_login_ip', 'failed_login_attempts', 'locked_until', 'created_at', 'updated_at')

    fieldsets = UserAdmin.fieldsets + (
        ('BSA Profile', {
            'fields': ('role', 'phone', 'location', 'avatar'),
        }),
        ('Security Audit', {
            'fields': ('last_login_ip', 'failed_login_attempts', 'locked_until'),
            'classes': ('collapse',),
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',),
        }),
    )

    add_fieldsets = UserAdmin.add_fieldsets + (
        ('BSA Profile', {
            'fields': ('role', 'phone', 'location', 'first_name', 'last_name', 'email'),
        }),
    )

    @admin.display(description='Full Name')
    def full_name(self, obj):
        return obj.get_full_name() or '—'

    @admin.display(description='Lock Status')
    def lock_status(self, obj):
        if obj.is_locked:
            until = obj.locked_until.strftime('%H:%M')
            return format_html('<span style="color:red;">Locked until {}</span>', until)
        if obj.failed_login_attempts > 0:
            return format_html('<span style="color:orange;">{} failures</span>', obj.failed_login_attempts)
        return format_html('<span style="color:green;">OK</span>')

    actions = ['unlock_selected_users']

    @admin.action(description='Unlock selected users')
    def unlock_selected_users(self, request, queryset):
        for user in queryset:
            user.unlock()
        self.message_user(request, f'{queryset.count()} user(s) unlocked.')