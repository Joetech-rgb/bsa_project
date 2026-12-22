from django.contrib import admin
from django.utils.html import format_html
from .models import Shipment, ShipmentStatusUpdate, Receipt


class ShipmentStatusUpdateInline(admin.TabularInline):
    model = ShipmentStatusUpdate
    extra = 0
    readonly_fields = ('status', 'note', 'location', 'updated_by', 'created_at')
    can_delete = False


class ReceiptInline(admin.TabularInline):
    model = Receipt
    extra = 0
    readonly_fields = ('status', 'generated_by', 'approved_by', 'created_at', 'approved_at')
    can_delete = False


@admin.register(Shipment)
class ShipmentAdmin(admin.ModelAdmin):
    list_display = (
        'tracking_number', 'sender_name', 'recipient_name',
        'recipient_city', 'status_badge',
        'created_at', 'updated_at',
    )
    list_filter = ('status', 'recipient_city', 'is_fragile', 'created_at')
    search_fields = (
        'tracking_number', 'sender_name', 'sender_phone',
        'recipient_name', 'recipient_phone', 'description',
    )
    readonly_fields = ('tracking_number', 'created_at', 'updated_at', 'delivered_at')
    ordering = ('-created_at',)
    inlines = [ShipmentStatusUpdateInline, ReceiptInline]

    fieldsets = (
        ('Tracking', {
            'fields': ('tracking_number', 'status', 'estimated_delivery', 'delivered_at'),
        }),
        ('Sender (UK)', {
            'fields': ('sender_name', 'sender_phone', 'sender_email', 'sender_address'),
        }),
        ('Recipient (Ghana)', {
            'fields': ('recipient_name', 'recipient_phone', 'recipient_email', 'recipient_address', 'recipient_city'),
        }),
        ('Package', {
            'fields': ('description', 'weight_kg', 'quantity', 'declared_value', 'is_fragile', 'special_instructions'),
        }),
        ('Assignment', {
            'fields': ('created_by',),
        }),
        ('Internal Notes', {
            'fields': ('admin_notes',),
            'classes': ('collapse',),
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',),
        }),
    )

    @admin.display(description='Status')
    def status_badge(self, obj):
        colours = {
            'received':         '#3b82f6',
            'packed':           '#8b5cf6',
            'dispatched':       '#f59e0b',
            'in_transit':       '#f97316',
            'arrived':          '#06b6d4',
            'out_for_delivery': '#10b981',
            'delivered':        '#22c55e',
            'held':             '#ef4444',
            'returned':         '#6b7280',
        }
        colour = colours.get(obj.status, '#6b7280')
        return format_html(
            '<span style="background:{};color:#fff;padding:2px 10px;border-radius:12px;font-size:0.8rem;">{}</span>',
            colour, obj.get_status_display()
        )


@admin.register(ShipmentStatusUpdate)
class ShipmentStatusUpdateAdmin(admin.ModelAdmin):
    list_display = ('shipment', 'status', 'location', 'updated_by', 'created_at')
    list_filter = ('status', 'created_at')
    search_fields = ('shipment__tracking_number', 'note', 'location')
    readonly_fields = ('created_at',)


@admin.register(Receipt)
class ReceiptAdmin(admin.ModelAdmin):
    list_display = ('shipment', 'status', 'generated_by', 'approved_by', 'created_at')
    list_filter = ('status', 'created_at')
    search_fields = ('shipment__tracking_number',)
    readonly_fields = ('created_at', 'approved_at')